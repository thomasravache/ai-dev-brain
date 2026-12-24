#!/usr/bin/env python3
"""Cuida da máquina durante um mandato (SPEC-0137): `keep-awake`, `check` e `supervise`. Só biblioteca padrão e o spec_graph.py desta pasta.

É o adaptador do ADR-0029: só aqui se conhece o sistema operacional. O spec_graph.py não sabe que este arquivo existe e segue
funcionando sem ele. Os comandos, os limites e o que cada sistema mede estão em references/machine.md.
"""
from __future__ import annotations

import argparse
import contextlib
import hashlib
import json
import os
import platform
import re
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path

import spec_graph as sg

ROOT = Path("/")  # a raiz dos arquivos do sistema; só os testes a trocam
MIB = 1024 ** 2
NOT_MEASURED = "não medido"
PROGRAM_SECONDS = 0.8  # prazo de todos os programas do sistema juntos, para o `check` caber em 2 s
STEP_SECONDS = 60  # de quanto em quanto tempo o mandato e o inibidor são conferidos, também com o agente rodando
SETTLE_SECONDS = 1  # o sistema que recusa o inibidor faz isso logo
CALL_LIMIT = 5  # chamadas seguidas sem commit novo
CALL_WAITS = (60, 60, 300, 900, 900)  # segundos até a próxima chamada, pelo número de chamadas seguidas sem commit novo
EXIT_USAGE, EXIT_NO_INHIBITOR, EXIT_NO_PROGRESS = 2, 4, 5
ES_CONTINUOUS, ES_SYSTEM_REQUIRED = 0x80000000, 0x00000001


def system() -> str:
    return platform.system()


def wait(seconds: float):
    time.sleep(seconds)


def say(text: str, stream=None):
    """Uma linha na tela, na hora. Tela fechada (`| head`) não para o trabalho."""
    with contextlib.suppress(OSError, ValueError):
        print(text, file=stream or sys.stdout, flush=True)


def warn(text: str):
    say(f"aviso: {text}", sys.stderr)


# ---------------------------------------------------------------- sinais e processos

class Signals:
    """SIGINT, SIGTERM e SIGHUP viram SystemExit (130, 143 e 129), e os `finally` encerram o que o script iniciou."""

    def __init__(self):
        self.held, self.pending, self.previous = 0, 0, {}

    def leave(self, number, _frame=None):
        if self.held:
            self.pending = number
            return
        for sig in self.previous:
            signal.signal(sig, signal.SIG_IGN)  # um segundo sinal não interrompe a limpeza
        raise SystemExit(128 + number)

    @contextlib.contextmanager
    def handled(self):
        self.held, self.pending, self.previous = 0, 0, {}
        try:
            for sig in (getattr(signal, name, None) for name in ("SIGINT", "SIGTERM", "SIGHUP")):
                if sig is None or signal.getsignal(sig) in (signal.SIG_IGN, None):  # quem mandou ignorar (nohup) é obedecido
                    continue
                with contextlib.suppress(ValueError):  # fora da thread principal não há como tratar sinais
                    self.previous[sig] = signal.signal(sig, self.leave)
            yield
        finally:
            for sig, handler in self.previous.items():
                signal.signal(sig, handler)

    @contextlib.contextmanager
    def hold(self):
        """Dentro do bloco o sinal espera: nenhum processo começa sem dono nem é encerrado pela metade."""
        self.held += 1
        try:
            yield
        finally:
            self.held -= 1
        if self.pending and not self.held:
            number, self.pending = self.pending, 0
            self.leave(number)


SIGNALS = Signals()


def start(command, **options):
    """Um processo no grupo dele: assim dá para encerrar os filhos junto, e só eles."""
    return subprocess.Popen(command, start_new_session=True, **options)


def stop(process, grace=sg.STOP_GRACE_SECONDS):
    """Encerra o processo e os filhos. Vale também para o que já terminou e deixou filhos."""
    with SIGNALS.hold():
        sg.stop_process(process, own_group=True, grace=grace)


# Lê números de grupo até a entrada fechar, o que acontece também quando o machine.py morre à força. O último número é o grupo que
# ainda roda; linha vazia: nenhum. Enquanto este shell vive, as travas também vivem: ele só sai quando o grupo acabou. O limite depois
# do SIGKILL é para um processo já morto que ninguém recolhe (contêiner) não prender a trava.
GUARD_SCRIPT = """\
group=
while read -r line; do group=$line; done
[ -n "$group" ] || exit 0
kill -TERM "-$group" 2>/dev/null
for n in 1 2 3 4 5; do sleep 1; kill -0 "-$group" 2>/dev/null || exit 0; done
kill -KILL "-$group" 2>/dev/null
n=0
while [ $n -lt 60 ] && kill -0 "-$group" 2>/dev/null; do sleep 1; n=$((n+1)); done
"""


class Guard:
    """Um shell parado que encerra o agente, ou o `health_command`, se o `supervise` morrer sem poder fazer isso, e segura as travas até
    lá. Não existe em sistema sem grupo de processos."""

    def __init__(self, locks):
        self.process, self.locks = None, [file.fileno() for file in locks]

    def __enter__(self):
        try:
            self.ready()
        except OSError as error:
            sg.die(f"sem o vigia do agente, o `supervise` não começa: {error.strerror or error}")
        return self

    def ready(self):
        """Começa o vigia, ou outro no lugar do que alguém encerrou. OSError se não der."""
        if hasattr(os, "killpg") and (self.process is None or self.process.poll() is not None):
            with SIGNALS.hold():
                self.process = start(GUARD_SCRIPT, shell=True, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL,
                                     stderr=subprocess.DEVNULL, bufsize=0, pass_fds=self.locks)

    def start(self, command: str, **options):
        """O comando, com o grupo dele já anotado antes de ele começar: nem um SIGKILL aqui neste instante o deixa sem dono."""
        self.ready()
        if self.process:
            pipe = self.process.stdin.fileno()
            options["preexec_fn"] = lambda: os.write(pipe, f"{os.getpid()}\n".encode())
        return start(command, shell=True, **options)

    def watch(self, group=""):
        if self.process:
            with contextlib.suppress(OSError):
                self.process.stdin.write(f"{group}\n".encode())

    def __exit__(self, *_):
        if self.process:
            with contextlib.suppress(OSError):
                self.process.stdin.close()
            with contextlib.suppress(subprocess.TimeoutExpired), SIGNALS.hold():
                self.process.wait(10)


# ---------------------------------------------------------------- impedir a suspensão

class Refused(Exception):
    """Por que não dá para impedir a suspensão."""


def inhibitor_command(name: str) -> list:
    """O programa que impede a suspensão enquanto vive. Os dois acabam sozinhos se o machine.py morrer: o `cat` quando a entrada dele
    fecha, o `caffeinate` quando o processo de -w termina. Nenhum mexe na tela."""
    return {"Linux": ["systemd-inhibit", "--what=sleep", "--mode=block", "--who=Fermion", "--why=modo autônomo", "cat"],
            "Darwin": ["caffeinate", "-i", "-s", "-w", str(os.getpid())]}.get(name, [])


class Inhibitor:
    """Impede a suspensão desde a criação até o `stop`. Refused quando não dá."""

    def __init__(self):
        self.process, name = None, system()
        if name == "Windows":
            self.execution_state(ES_CONTINUOUS | ES_SYSTEM_REQUIRED)  # vale para esta thread e acaba com ela
            return
        command = inhibitor_command(name)
        if not command:
            raise Refused(f"o sistema {sg.quoted(name)} não tem adaptador")
        try:
            with SIGNALS.hold():
                self.process = start(command, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        except OSError as error:
            raise Refused(f"{command[0]}: {error.strerror or error}") from None

    @staticmethod
    def execution_state(flags: int):
        try:
            windows_call("SetThreadExecutionState", flags)
        except OSError as error:
            raise Refused(f"SetThreadExecutionState: {error}") from None

    def settle(self):
        """Dá ao sistema um instante para recusar o inibidor; volta antes se ele cair."""
        if self.process:
            with contextlib.suppress(subprocess.TimeoutExpired):
                self.process.wait(SETTLE_SECONDS)

    def problem(self) -> str:
        """Por que o inibidor acabou antes da hora; "" = continua ligado. Só a primeira resposta traz o que ele disse."""
        if self.process is None or self.process.poll() is None:
            return ""
        said = b""
        with contextlib.suppress(OSError, ValueError):
            os.set_blocking(self.process.stderr.fileno(), False)  # um filho dele pode manter a saída aberta
            said = self.process.stderr.read() or b""
        return f"{self.process.args[0]} terminou com código {self.process.returncode}: {sg.short(said.decode('utf-8', 'replace'))}"

    def stop(self):
        if self.process is None:
            with contextlib.suppress(Refused):
                self.execution_state(ES_CONTINUOUS)
            return
        stop(self.process)
        for pipe in (self.process.stdin, self.process.stderr):
            with contextlib.suppress(OSError):
                pipe.close()


def find_mandate(project: sg.Project, mid: str) -> dict:
    """O mandato com este número, de qualquer worktree. Entre dois com o mesmo número, o mais novo."""
    if not sg.MANDATE_ID_RE.fullmatch(mid):
        sg.die(f"{sg.quoted(mid)} não é um mandato (use MAND-NNNN)")
    found = sg.load_everywhere(project, sg.now())
    copies = [mandate for mandate in found["mandates"] if mandate["id"] == mid]
    if not copies:
        sg.die("; ".join([f"{mid} não encontrado", *found["problems"]]))
    return max(copies, key=lambda mandate: mandate["granted_at"])


def is_ended(project: sg.Project, mandate: dict) -> bool:
    """Encerrado por uma pessoa em alguma worktree, ou vencido."""
    clock = sg.now()
    return clock >= mandate["until"] or sg.mandate_key(mandate) in sg.ended_mandates(sg.load_everywhere(project, clock))


def open_project() -> sg.Project:
    try:
        return sg.Project(sg.find_root(Path.cwd()))
    except (OSError, ValueError) as error:
        sg.die(f"o projeto não pôde ser lido: {sg.printable(str(error))}")


def cmd_keep_awake(args) -> int:
    until, project, mandate = sg.parse_instant(args.until), None, None
    if until is None:
        sg.die(f"--until {sg.quoted(args.until)}: use data e hora ISO 8601 com fuso (ex: 2026-01-31T18:00:00-03:00)")
    if args.mandate is not None:
        project = open_project()
        mandate = find_mandate(project, args.mandate)
        until = min(until, mandate["until"])

    def is_over() -> bool:
        return sg.now() >= until or (mandate is not None and is_ended(project, mandate))

    def give_up(why: str) -> int:
        warn(f"a máquina pode suspender; o trabalho segue. {why}")
        if mandate:
            sg.log_stop(project, sg.now(), mandate["id"], "may_sleep", why)
        return EXIT_NO_INHIBITOR

    if is_over():
        say("nada a fazer: o prazo ou o mandato já acabou")
        return 0
    inhibitor = None
    try:
        inhibitor = Inhibitor()
        say(f"suspensão impedida até {sg.instant_text(until)}" + (f" ou o fim do {mandate['id']}" if mandate else ""))
        step = SETTLE_SECONDS
        while not is_over():
            wait(min(step, max(0.0, (until - sg.now()).total_seconds())))
            step, problem = STEP_SECONDS, inhibitor.problem()
            if problem:
                return give_up(problem)
        say("fim: a suspensão voltou ao normal")
        return 0
    except Refused as why:
        return give_up(str(why))
    finally:
        if inhibitor:
            inhibitor.stop()


# ---------------------------------------------------------------- medir

def windows_call(name: str, *args):
    """Uma chamada do kernel32: um dict com os campos da estrutura que ela preenche, ou o número que ela devolve. OSError se falhar."""
    try:
        import ctypes
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    except (ImportError, AttributeError) as error:
        raise OSError(f"{name}: só existe no Windows") from error
    if name == "SetThreadExecutionState":
        kernel32.SetThreadExecutionState.argtypes, kernel32.SetThreadExecutionState.restype = [ctypes.c_uint32], ctypes.c_uint32
        result = kernel32.SetThreadExecutionState(*args)
        if not result:
            raise ctypes.WinError(ctypes.get_last_error())
        return result
    fields = {
        "GlobalMemoryStatusEx": [("dwLength", ctypes.c_uint32), ("dwMemoryLoad", ctypes.c_uint32)] + [
            (field, ctypes.c_uint64) for field in ("ullTotalPhys", "ullAvailPhys", "ullTotalPageFile", "ullAvailPageFile",
                                                   "ullTotalVirtual", "ullAvailVirtual", "ullAvailExtendedVirtual")],
        "GetSystemPowerStatus": [(field, ctypes.c_uint8) for field in ("ACLineStatus", "BatteryFlag", "BatteryLifePercent",
                                                                       "SystemStatusFlag")]
        + [("BatteryLifeTime", ctypes.c_uint32), ("BatteryFullLifeTime", ctypes.c_uint32)],
    }[name]
    data = type(name, (ctypes.Structure,), {"_fields_": fields})()
    if name == "GlobalMemoryStatusEx":
        data.dwLength = ctypes.sizeof(data)
    if not getattr(kernel32, name)(ctypes.byref(data)):
        raise ctypes.WinError(ctypes.get_last_error())
    return {field: getattr(data, field) for field, _ in fields}


def read_text(path: str) -> str:
    """Um arquivo do sistema; "" se ele não existe ou não pode ser lido."""
    try:
        return (ROOT / path).read_bytes().decode("utf-8", "replace")
    except OSError:
        return ""


def outputs(*commands) -> list:
    """A saída de cada programa, na ordem; "" para o que falta, falha ou não responde. Rodam juntos, com um prazo só."""
    running, texts, end = [], [], time.monotonic() + PROGRAM_SECONDS
    try:
        for command in commands:
            try:
                with SIGNALS.hold():
                    running.append(start(command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                         env=dict(os.environ, LC_ALL="C")))
            except OSError:
                running.append(None)
        for process in running:
            text = b""
            if process:
                with contextlib.suppress(subprocess.TimeoutExpired):
                    text = process.communicate(timeout=max(0.0, end - time.monotonic()))[0]
            texts.append(text.decode("utf-8", "replace") if process and process.returncode == 0 else "")
    finally:
        for process in filter(None, running):
            stop(process, grace=0)  # só leem: não há o que salvar
            process.stdout.close()
    return texts


def number_after(label: str, text: str, unit=""):
    """O inteiro de uma linha `label: 123 unit`; None em qualquer outro formato."""
    match = re.search(rf"^{re.escape(label)}:[ \t]+([0-9]+){unit}[ \t]*$", text, re.MULTILINE)
    return int(match.group(1)) if match else None


def percent(used, total):
    """Porcentagem exata, para o limite valer sem arredondar. Sem swap, nada está em uso."""
    if used is None or total is None or not 0 <= used <= total:
        return None
    return used * 100 / total if total else 0


def whole(value, top=None):
    """O valor, se for um inteiro entre 0 e `top`; senão None."""
    good = isinstance(value, int) and not isinstance(value, bool) and value >= 0 and (top is None or value <= top)
    return value if good else None


def linux_battery():
    """(porcentagem, descarregando); (None, False) sem medida; None sem bateria. Bateria de mouse ou fone não conta."""
    folder = ROOT / "sys/class/power_supply"
    try:
        names = sorted(os.listdir(folder))
    except OSError:
        return None, False
    levels, draining = [], False
    for name in names:
        read = {file: read_text(f"sys/class/power_supply/{name}/{file}").strip() for file in ("type", "scope", "present", "status",
                                                                                              "capacity")}
        if read["type"] != "Battery" or read["scope"] == "Device" or read["present"] == "0":
            continue
        levels.append(whole(int(read["capacity"]), 100) if re.fullmatch(r"[0-9]{1,3}", read["capacity"]) else None)
        draining = draining or read["status"] == "Discharging"
    if not levels:
        return None
    return (None if None in levels else sum(levels) // len(levels)), draining


def linux() -> dict:
    memory = read_text("proc/meminfo")
    available, total, free = (number_after(label, memory, " kB") for label in ("MemAvailable", "SwapTotal", "SwapFree"))
    folders = [folder for folder in ("run", "var/run") if (ROOT / folder).is_dir()]
    return {"memory": None if available is None else available * 1024,
            "swap": None if None in (total, free) else percent(total - free, total),
            "battery": linux_battery(),
            "restart": any((ROOT / folder / "reboot-required").exists() for folder in folders) if folders else None}


def macos() -> dict:
    pages, swap, power = outputs(["vm_stat"], ["sysctl", "-n", "vm.swapusage"], ["pmset", "-g", "batt"])
    size = re.search(r"page size of ([0-9]+) bytes", pages)
    free, inactive = number_after("Pages free", pages, r"\."), number_after("Pages inactive", pages, r"\.")
    speculative = number_after("Pages speculative", pages, r"\.") or 0
    amounts = re.search(r"total = ([0-9]+)\.([0-9]{2})M\s+used = ([0-9]+)\.([0-9]{2})M", swap)
    total, used = (int(amounts[1] + amounts[2]), int(amounts[3] + amounts[4])) if amounts else (None, None)
    levels = [whole(int(level), 100) for level in re.findall(r"InternalBattery[^\n]*?\s([0-9]{1,3})%;", power)]
    battery = (None, False)
    if levels and None not in levels:
        battery = sum(levels) // len(levels), "drawing from 'Battery Power'" in power
    elif "drawing from" in power and "InternalBattery" not in power:
        battery = None
    return {"memory": None if None in (size, free, inactive) else (free + inactive + speculative) * int(size[1]),
            "swap": percent(used, total), "battery": battery, "restart": None}


def windows() -> dict:
    status = {}
    for name in ("GlobalMemoryStatusEx", "GetSystemPowerStatus"):
        with contextlib.suppress(OSError):
            status.update(windows_call(name))
    # O Windows não diz quanto do arquivo de paginação está em uso: vale a memória reservada, contra o total de memória e paginação.
    total, free = whole(status.get("ullTotalPageFile")), whole(status.get("ullAvailPageFile"))
    flag = whole(status.get("BatteryFlag"), 255)
    level = whole(status.get("BatteryLifePercent"), 100)
    return {"memory": whole(status.get("ullAvailPhys")), "swap": None if None in (total, free) else percent(total - free, total),
            "battery": None if flag not in (None, 255) and flag & 128 else (level, status.get("ACLineStatus") == 0), "restart": None}


def free_disk(folder: Path):
    """None também com o total em 0: pasta de rede ou virtual que não diz o tamanho."""
    try:
        usage = shutil.disk_usage(folder)
    except OSError:
        return None
    return usage.free if usage.total else None


def measure(folder: Path, limits: dict) -> list:
    """Os cinco itens, com o valor, o limite e o estado: ok, attention, critical, unmeasured (sem medida) ou off (limite 0)."""
    unknown = {"memory": None, "swap": None, "battery": (None, False), "restart": None}
    found = {"Linux": linux, "Darwin": macos, "Windows": windows}.get(system(), lambda: unknown)()
    level, draining = found["battery"] or (100, False)
    power = "sem bateria" if found["battery"] is None else f"{level}%" + ("" if draining else " (na tomada)")
    items = []

    def add(item, value, text, limit, unit, state):
        state = "unmeasured" if value is None else state
        items.append({"item": item, "value": NOT_MEASURED if value is None else text, "limit": f"{limit}{unit}",
                      "state": "off" if limit == 0 else state})

    def below(value, minimum) -> str:
        return "ok" if value is None or value >= minimum else "critical" if value * 2 < minimum else "attention"

    for item, value, limit in (("memória disponível", found["memory"], limits["min_free_memory_mb"]),
                               ("disco livre", free_disk(folder), limits["min_free_disk_mb"])):
        add(item, value, f"{(value or 0) // MIB} MB", limit, " MB", below(value, limit * MIB))
    swap = found["swap"]
    add("swap em uso", swap, f"{-int(-(swap or 0) // 1)}%", limits["max_swap_pct"], "%",
        "attention" if (swap or 0) > limits["max_swap_pct"] else "ok")
    add("bateria", level, power, limits["min_battery_pct"], "%", below(level, limits["min_battery_pct"]) if draining else "ok")
    restart = found["restart"]
    items.append({"item": "reinício do sistema", "value": NOT_MEASURED if restart is None else "pendente" if restart else "sem aviso",
                  "limit": None, "state": "unmeasured" if restart is None else "ok"})
    return items


class ConfigOnly(sg.Project):
    """O projeto sem ler as specs: o `check` só precisa da raiz e do sdd-config, e tem pressa."""

    def _load(self):
        pass


def machine_limits(root: Path) -> dict:
    """Os limites do sdd-config; o que não dá para ler fica com o padrão, com aviso."""
    try:
        limits, problems = sg.machine_settings(ConfigOnly(root))
    except (OSError, ValueError) as error:
        limits, problems = dict(sg.MACHINE_DEFAULTS), [f"sdd-config ilegível: {error}"]
    for problem in problems:
        warn(f"{sg.printable(problem)}; no lugar, vale o padrão")
    return limits


STATES = ("ok", "attention", "critical")  # a posição é o código de saída
STATE_NAMES = {"ok": "ok", "attention": "atenção", "critical": "crítico", "unmeasured": NOT_MEASURED, "off": "desligado"}


def cmd_check(args) -> int:
    root = sg.find_root(Path.cwd())
    items = measure(root, machine_limits(root))
    level = max(STATES.index(item["state"]) if item["state"] in STATES else 0 for item in items)
    if args.json:
        print(json.dumps({"status": STATES[level], "items": items}, ensure_ascii=False, indent=2))
        return level
    order = ("critical", "attention", "ok", "unmeasured", "off")  # quem lê só o começo vê o que está errado
    for item in sorted(items, key=lambda item: order.index(item["state"])):
        limit = f" (limite {item['limit']})" if item["limit"] and item["state"] != "off" else ""
        value = "" if item["state"] == "unmeasured" else f" {item['value']}"
        wrong = item["state"] in STATES[1:]  # com algo errado, o stdout é o motivo: só o que passou do limite
        print(f"{STATE_NAMES[item['state']]}: {item['item']}{value}{limit}", file=sys.stdout if wrong or not level else sys.stderr)
    return level


# ---------------------------------------------------------------- chamar o agente de novo

def take_locks(project: sg.Project, mid: str) -> list:
    """Um `supervise` por mandato na máquina e um agente por árvore de trabalho. As travas são do sistema, sobre arquivos vazios junto do
    registro: somem quando o `supervise` e o vigia acabam, e o agente não as herda. Sem elas, sai com 2."""
    log = sg.machine_log(project)
    tree = os.path.realpath(sg.git_path(project.root, "--show-toplevel") or project.root) if log else ""
    name = hashlib.sha256(tree.encode("utf-8", "surrogateescape")).hexdigest()[:16]
    return [take_lock(log and log.parent / f"supervise-{mid}.lock", f"já existe um `supervise` do {mid} nesta máquina"),
            take_lock(log and log.parent / f"tree-{name}.lock",
                      "outro `supervise` já cuida de um agente nesta árvore de trabalho, ou o agente dele ainda está sendo encerrado")]


def take_lock(path, busy: str):
    problem = "sem repositório git"
    for _ in range(sg.NOTE_ATTEMPTS if path else 0):
        try:
            path.parent.mkdir(exist_ok=True)
            file = path.open("ab+")
        except OSError as error:
            problem = error.strerror or str(error)
            if isinstance(error, (FileNotFoundError, FileExistsError)):  # um `mandate next` criou ou apagou a pasta neste instante
                continue
            break
        try:
            lock(file)
            return file
        except BlockingIOError:
            sg.die(busy)
        except OSError as error:
            file.close()
            problem = error.strerror or str(error)
            break
    sg.die(f"sem a trava que impede dois agentes ao mesmo tempo, o `supervise` não começa: {sg.printable(problem)}")


def lock(file):
    """Trava o arquivo sem esperar. BlockingIOError: outro processo está com ela."""
    try:
        import fcntl
    except ImportError:  # Windows
        import msvcrt
        file.seek(0)
        try:
            msvcrt.locking(file.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError as error:
            raise BlockingIOError(*error.args) from None
    else:
        fcntl.flock(file.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)


def branch_tips(project: sg.Project, before: dict) -> dict:
    """{repositório: {branch local: commit}}, com o das specs no modo privado. Se o git falha, vale a leitura anterior."""
    tips = dict(before)
    for root in filter(None, (project.root, project.spec_root)):
        with contextlib.suppress(OSError):
            code, out, _ = sg.run_git(root, "for-each-ref", "--format=%(refname) %(objectname)", "refs/heads", **sg.GIT_PATHS)
            if code == 0:
                tips[str(root)] = dict(line.rsplit(" ", 1) for line in out.splitlines())
    return tips


def has_new_commit(before: dict, after: dict) -> bool:
    """Alguma branch mudou de ponta? Não conta a branch nova numa ponta que já existia, nem a primeira leitura de um repositório."""
    return any(old.get(branch) != tip and (branch in old or tip not in old.values())
               for root, old in before.items() for branch, tip in after[root].items())


class Supervisor:
    def __init__(self, project: sg.Project, mandate: dict, command: str, guard: Guard):
        self.project, self.mandate, self.command, self.guard = project, mandate, command, guard
        self.root, self.mid, self.inhibitor = project.root, mandate["id"], None
        self.awake, self.over = False, False  # o inibidor já foi ligado; o fim do mandato com o agente vivo já foi avisado

    def log(self, event: str, reason: str):
        sg.log_stop(self.project, sg.now(), self.mid, event, reason)

    # O inibidor: um só, da primeira resposta `continue` até o fim. Sem ele o trabalho segue.

    def keep_awake(self):
        if not self.awake:
            self.awake = True
            try:
                self.inhibitor = Inhibitor()
                self.inhibitor.settle()
            except Refused as why:
                self.may_sleep(str(why))
            self.check_inhibitor()

    def may_sleep(self, why: str):
        warn(f"a suspensão não está impedida; o trabalho segue. {why}")
        self.log("may_sleep", why)

    def check_inhibitor(self):
        problem = self.inhibitor.problem() if self.inhibitor else ""
        if problem:
            self.release()
            self.may_sleep(problem)

    def release(self):
        inhibitor, self.inhibitor = self.inhibitor, None
        if inhibitor:
            inhibitor.stop()

    # O mandato

    def ask(self, health: bool) -> dict:
        """A resposta do `mandate next` para este mandato. health: também roda o `health_command`."""
        try:
            self.project, clock = sg.Project(self.root), sg.now()
            answer = sg.mandate_answer(self.project, clock)
            if answer["action"] == "continue" and answer["mandate"] != self.mid:
                return {"action": "stop", "detail": f"{self.mid} acabou: o mandato ativo agora é o {answer['mandate']}"}
            if answer["action"] == "continue" and is_ended(self.project, self.mandate):
                return {"action": "stop", "detail": f"{self.mid} foi encerrado em outra worktree"}
            return sg.with_health(self.project, answer, clock, self.guard.watch) if health else answer
        except Exception as error:  # noqa: BLE001 — seja qual for o defeito, sem resposta o agente não é chamado
            self.log("next_failed", f"o mandate next falhou ({type(error).__name__})")
            sg.die(f"o `mandate next` falhou, e o agente não será chamado: {type(error).__name__}: {sg.short(str(error))}")
        finally:
            self.guard.watch()

    def pause(self, seconds: int):
        """Espera aos poucos, para notar logo o fim do mandato e do inibidor."""
        while seconds > 0 and not is_ended(self.project, self.mandate):
            step = min(seconds, STEP_SECONDS)
            wait(step)
            seconds -= step
            self.check_inhibitor()

    def look_around(self):
        """O que se confere com o agente rodando. O fim do mandato não o interrompe, mas a máquina volta a poder suspender."""
        self.check_inhibitor()
        with contextlib.suppress(OSError, ValueError):
            if not self.over and is_ended(self.project, self.mandate):
                self.over = True
                self.release()
                why = "o mandato acabou com o agente ainda rodando; a suspensão voltou ao normal"
                warn(f"{why}. Ele não será interrompido nem chamado de novo")
                self.log("mandate_ended", why)

    # O agente

    def call(self) -> str:
        """Roda o comando da pessoa, como ela o escreveu, e diz como ele terminou. O prazo do mandato não o interrompe."""
        process = None
        try:
            with SIGNALS.hold():
                process = self.guard.start(self.command, cwd=self.root, stdin=subprocess.DEVNULL)
            while process.returncode is None:
                try:
                    process.wait(STEP_SECONDS)
                except subprocess.TimeoutExpired:
                    self.look_around()
            code = process.returncode
        except OSError as error:
            return f"o agente não começou ({error.strerror or type(error).__name__})"
        finally:
            if process:
                stop(process)  # o que ele deixou rodando mexeria nos arquivos junto com a próxima chamada
            self.guard.watch()
        return f"o agente foi encerrado pelo sinal {-code}" if code < 0 else f"o agente terminou com código {code}"

    def run(self) -> int:
        tips, idle = branch_tips(self.project, {}), 0
        while True:
            answer = self.ask(health=True)
            if answer["action"] == "stop":
                break
            self.keep_awake()
            if answer["kind"] == "wait":
                say(f"esperando {sg.HEALTH_WAIT_MINUTES} minutos: {answer['health']}")
                self.pause(sg.HEALTH_WAIT_MINUTES * 60)
                continue
            ending = self.call()
            before, tips = tips, branch_tips(self.project, tips)
            idle = 0 if has_new_commit(before, tips) else idle + 1
            answer = self.ask(health=False)
            if answer["action"] == "stop":
                say(ending)
                break
            if idle == CALL_LIMIT:
                why = f"{CALL_LIMIT} chamadas seguidas do agente sem commit novo"
                self.log("agent_ended", ending)
                self.log("no_progress", why)
                warn(f"{ending}. Parou: {why}. Veja o `mandate report`")
                return EXIT_NO_PROGRESS
            ending += f"; nova chamada em {CALL_WAITS[idle] // 60} min"
            say(ending)
            self.log("agent_ended", ending)
            self.check_inhibitor()
            self.pause(CALL_WAITS[idle])
        say(f"fim: {answer['detail']}")
        return 0


def cmd_supervise(args) -> int:
    project = open_project()
    mandate = find_mandate(project, args.mandate)
    problems, command = sg.command_problems(project, ["agent_command"]), project.cfg("agent_command")
    if problems or not command:
        sg.die("; ".join(problems) or "sem agent_command no sdd-config: é o comando que chama o agente, e só a pessoa o escreve")
    with contextlib.ExitStack() as stack:
        locks = [stack.enter_context(contextlib.closing(file)) for file in take_locks(project, mandate["id"])]
        guard = stack.enter_context(Guard(locks))
        supervisor = Supervisor(project, mandate, command, guard)
        try:
            say(f"{mandate['id']}, até {sg.instant_text(mandate['until'])}. Comando do agente: {sg.printable(command)}")
            return supervisor.run()
        finally:
            supervisor.release()


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="machine.py", description="Cuida da máquina durante um mandato (references/machine.md).")
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("keep-awake", help="impede a suspensão até o prazo ou o fim do mandato (exit 4: não deu)")
    p.add_argument("--until", required=True, help="prazo ISO 8601 com fuso (ex: 2026-01-31T18:00:00-03:00)")
    p.add_argument("--mandate", metavar="MAND-NNNN", help="acaba também quando este mandato acabar")
    p.set_defaults(run=cmd_keep_awake)
    p = sub.add_parser("check", help="mede memória, swap, disco, bateria e reinício pendente (exit 0 ok, 1 atenção, 2 crítico)")
    p.add_argument("--json", action="store_true")
    p.set_defaults(run=cmd_check)
    p = sub.add_parser("supervise", help="roda o agent_command do sdd-config e o chama de novo enquanto o mandato vale "
                                         "(exit 0 acabou, 2 sem comando ou com erro, 5 sem progresso)")
    p.add_argument("--mandate", metavar="MAND-NNNN", required=True)
    p.set_defaults(run=cmd_supervise)
    args = parser.parse_args(argv)
    with SIGNALS.handled():
        return args.run(args)


if __name__ == "__main__":
    for output in filter(None, (sys.stdout, sys.stderr)):
        # Quem lê a saída por um pipe espera UTF-8; na tela, vale a codificação dela, sem falhar no que ela não tem.
        output.reconfigure(encoding=None if output.isatty() else "utf-8", errors="backslashreplace")
    sys.exit(main())
