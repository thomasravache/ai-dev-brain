"""Máquina ativa, vigiada e com retomada (SPEC-0137): `machine.py keep-awake | check | supervise`, `health_command` no
`mandate next` e o bloco de paradas do `mandate report`.

Run: python3 -m unittest discover -s skills/gluon-spec/tests -p test_machine.py

O projeto e o relógio (`self.clock`, no lugar de `spec_graph.now()`) são os do test_mandate.py. O `machine.py` roda no
mesmo processo, com estes pontos trocados pelos testes, e só estes:

- `machine.main(argv)`: a CLI. Devolve o código ou termina com SystemExit; o projeto sai da pasta atual;
- `machine.system()`: o nome do sistema, como em `platform.system()` ("Linux", "Darwin", "Windows");
- `machine.wait(seconds)`: a única espera de relógio do `keep-awake` e do `supervise`. O fim do agente é esperado no
  próprio processo dele, e não por aqui;
- `machine.ROOT`: a raiz dos arquivos do sistema; no Linux, `proc/meminfo`, `sys/class/power_supply/*` e
  `run/reboot-required` (ou `var/run/reboot-required`) são lidos a partir dela;
- `machine.STEP_SECONDS`: de quantos em quantos segundos o `supervise` confere o inibidor e o mandato, também com o agente
  rodando (segundos de verdade, porque o agente é um processo de verdade); lido na hora do uso;
- `machine.SETTLE_SECONDS`: quanto o `supervise` espera, de verdade, o sistema recusar o inibidor. Fica curto onde a recusa não é o
  que se testa;
- `machine.windows_call(name, *args)`: a chamada do Windows. Devolve um dict com os campos da estrutura
  (`GlobalMemoryStatusEx`, `GetSystemPowerStatus`) ou o número (`SetThreadExecutionState`), e falha com OSError.

A hora é lida em `spec_graph.now()` e o disco em `shutil.disk_usage(pasta)`, sempre pelo módulo, para a troca valer. No
macOS, as fontes são `vm_stat` (disponível = livres e inativas, com ou sem as especulativas e purgáveis), `sysctl vm.swapusage`
e `pmset -g batt`. Os programas são procurados no PATH, que aqui é uma pasta do teste com programas falsos: o inibidor de
verdade nunca é chamado.

O que o contrato não fixa e os testes combinam: o aviso do `health_command` com defeito cita o nome da chave, e o do `check` com
limite inválido, o do item; o relatório conta as linhas ilegíveis como "N linhas"; no `--json`, `state` usa as palavras do
`status`.
"""
import collections
import contextlib
import datetime as dt
import json
import os
import re
import resource
import shlex
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

TESTS = Path(__file__).resolve().parent
sys.path.insert(0, str(TESTS))
import test_mandate
from test_decisions import DecisionTest, unprintable
from test_mandate import (
    AS_ROOT,
    HOUR,
    NOW,
    SECOND,
    UNTIL,
    PrivateProject,
    Repo,
    files,
    git,
    instants,
    ready,
    seen,
)
from test_properties import process
from test_spec_graph import SKILL, sg

try:
    import machine
except ModuleNotFoundError as missing:
    if missing.name != "machine":
        raise
    machine = None  # os testes que precisam dele falham dizendo isso, e os do `mandate next` rodam

SCRIPT = SKILL / "scripts" / "machine.py"
MISSING = "scripts/machine.py ainda não existe"
FIRST, SECOND_SPEC = "SPEC-0001", "SPEC-0002"
MINUTE = dt.timedelta(minutes=1)
SOON = NOW + 10 * MINUTE
NOTICE = 5 * MINUTE  # o tempo máximo até notar que o mandato acabou
MIB, KIB = 1024 ** 2, 1024
NOT_MEASURED = "não medido"
TOOLS = ("git", "sh", "cat", "cp", "env", "head", "kill", "mkdir", "mv", "rm", "sed", "sleep", "tail", "touch", "tr", "wc", "yes")
MEMORY_CAP = 512 * 1024 ** 2  # teto dos processos que uma saída sem fim faria crescer; o teste nunca pesa na máquina
QUICK = 0.02  # no lugar do segundo que o `supervise` dá ao sistema para recusar o inibidor
UNREADABLE = r"Paradas da máquina ou do agente.*\n+.*não pôde ser lido"
STUBBORN = "trap '' TERM; while :; do sleep 0.2; done"  # só o SIGKILL acaba com ele
Usage = collections.namedtuple("Usage", "total used free")

ITEMS = {"memória": r"(?i)mem[óo]ria", "swap": r"(?i)swap", "disco": r"(?i)disco", "bateria": r"(?i)bateria|energia",
         "reinício": r"(?i)rein[ií]cio"}
LIMITS = """\
machine:
  min_free_memory_mb: 1000
  max_swap_pct: 90
  min_free_disk_mb: 2000
  min_battery_pct: 30
"""
OFF = "machine:\n  min_free_memory_mb: 0\n  max_swap_pct: 0\n  min_free_disk_mb: 0\n  min_battery_pct: 0\n"

# A resposta de `mandate next` antes de existir o `health_command`.
NEXT_TODAY = """\
{
  "action": "continue",
  "kind": "spec",
  "mandate": "MAND-0001",
  "doubts": {
    "sources": [
      "adr",
      "padrao",
      "pesquisa"
    ],
    "rule": "na dúvida, o mais simples"
  },
  "spec": "SPEC-0001",
  "step": "EXECUTE: `set SPEC-0001 status=in-progress` e despache o Test-writer (references/multi-agent.md)",
  "skipped": [
    {
      "spec": "SPEC-0006",
      "why": "⛔ aguarda implementação de SPEC-0005"
    }
  ]
}
"""
NEXT_TEXT_TODAY = """\
Continue com SPEC-0001 (MAND-0001): EXECUTE: `set SPEC-0001 status=in-progress` e despache o Test-writer (references/multi-agent.md)
Dúvidas: adr → padrao → pesquisa; regra da pessoa: "na dúvida, o mais simples"
  pulada SPEC-0006: ⛔ aguarda implementação de SPEC-0005
"""

# O systemd-inhibit de mentira: anota os argumentos e vira o comando que recebeu, como o de verdade, que vive enquanto ele viver.
INHIBIT = """\
while [ $# -gt 0 ]; do
  case "$1" in
    --) shift; break;;
    --what|--who|--why|--mode) shift 2;;
    -*) shift;;
    *) break;;
  esac
done
[ $# -gt 0 ] || exit 0
exec "$@"
"""
CAFFEINATE = """\
limit=86400; pid=
while [ $# -gt 0 ]; do
  case "$1" in
    -*t) limit=$2; shift 2;;
    -*w) pid=$2; shift 2;;
    -*) shift;;
    *) exec "$@";;
  esac
done
[ -n "$pid" ] || exec sleep "$limit"
while kill -0 "$pid" 2>/dev/null; do sleep 0.2; done
"""

VM_STAT = """\
Mach Virtual Memory Statistics: (page size of {page} bytes)
Pages free:                               {free}.
Pages active:                             200000.
Pages inactive:                           {inactive}.
Pages speculative:                             0.
Pages throttled:                               0.
Pages wired down:                         100000.
Pages purgeable:                               0.
"Translation faults":                  123456789.
Pages occupied by compressor:              50000.
Swapins:                                       0.
Swapouts:                                      0.
"""
STRANGE = {
    "vazio": b"",
    "texto qualquer": b"nada disso faz sentido\n",
    "sem valor": b"MemTotal:\nMemAvailable:\nSwapTotal:\nSwapFree:\nPages free:\nvm.swapusage: total =\n",
    "palavra no lugar do número": b"MemTotal: x kB\nMemAvailable: muito kB\nSwapTotal: a kB\nSwapFree: b kB\nPages free: c.\n",
    "bytes fora do UTF-8": b"\xff\xfe\x00MemAvailable: \xff kB\nPages free: \xff.\n",
    "números em outro formato": b"MemAvailable: 1.024,5 kB\nvm.swapusage: total = 2048,00M  used = x\nPages free: 1e3.\n",
}

# O que o `validate` recusa em `machine`: {rótulo: (bloco, a chave que a mensagem cita)}.
BAD_MACHINE = {
    "negativo": ("machine:\n  min_free_memory_mb: -1\n", "min_free_memory_mb"),
    "disco negativo": ("machine:\n  min_free_disk_mb: -2048\n", "min_free_disk_mb"),
    "palavra": ("machine:\n  min_free_disk_mb: muito\n", "min_free_disk_mb"),
    "com vírgula decimal": ("machine:\n  max_swap_pct: 90,5\n", "max_swap_pct"),
    "com ponto decimal": ("machine:\n  max_swap_pct: 90.5\n", "max_swap_pct"),
    "com unidade": ("machine:\n  min_free_memory_mb: 1GB\n", "min_free_memory_mb"),
    "com o sinal de porcentagem": ("machine:\n  min_battery_pct: 30%\n", "min_battery_pct"),
    "swap acima de 100": ("machine:\n  max_swap_pct: 101\n", "max_swap_pct"),
    "bateria acima de 100": ("machine:\n  min_battery_pct: 101\n", "min_battery_pct"),
    "lista no lugar do número": ("machine:\n  min_battery_pct: [30]\n", "min_battery_pct"),
    "chave desconhecida": ("machine:\n  min_free_ram: 10\n", "min_free_ram"),
    "texto no lugar do bloco": ("machine: sim\n", "machine"),
    "lista no lugar do bloco": ("machine: [1024, 90]\n", "machine"),
}


class Stuck(BaseException):
    """O laço não termina. Não é Exception, para o código em teste não a engolir."""


def setUpModule():
    test_mandate.setUpModule()


def tearDownModule():
    test_mandate.tearDownModule()


# ---------------------------------------------------------------- apoio

def ended(pid: int) -> bool:
    """O processo acabou? Um zumbi, que só espera o pai recolher, já acabou."""
    try:
        os.kill(pid, 0)
        return Path(f"/proc/{pid}/stat").read_text(encoding="utf-8", errors="replace").rpartition(")")[2].split()[0] == "Z"
    except (ProcessLookupError, FileNotFoundError):
        return not alive(pid)


def alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    return not Path("/proc/self/stat").exists() or Path(f"/proc/{pid}/stat").exists()


def until_true(condition, seconds=20) -> bool:
    """Espera de verdade, curta, por algo que outro processo faz."""
    end = time.monotonic() + seconds
    while not condition():
        if time.monotonic() > end:
            return False
        time.sleep(0.02)
    return True


def scalars(value) -> list:
    """Tudo o que há num JSON, chaves também, como texto."""
    if isinstance(value, dict):
        return [text for key, item in value.items() for text in (str(key), *scalars(item))]
    return [text for item in value for text in scalars(item)] if isinstance(value, list) else [str(value)]


@contextlib.contextmanager
def capture(folder: Path):
    """stdout e stderr em dois arquivos, com a saída dos processos filhos junto e na ordem."""
    paths = [folder / "stdout.txt", folder / "stderr.txt"]
    old_streams, saved, streams = (sys.stdout, sys.stderr), [os.dup(1), os.dup(2)], []
    for stream in old_streams:
        stream.flush()
    try:
        for number, path in enumerate(paths, start=1):
            streams.append(path.open("w", encoding="utf-8", errors="backslashreplace", buffering=1))
            os.dup2(streams[-1].fileno(), number)
        sys.stdout, sys.stderr = streams
        yield paths
    finally:
        sys.stdout, sys.stderr = old_streams
        for number, fd in enumerate(saved, start=1):
            os.dup2(fd, number)
            os.close(fd)
        for stream in streams:
            stream.close()


@contextlib.contextmanager
def inside(folder: Path):
    before = Path.cwd()
    os.chdir(folder)
    try:
        yield
    finally:
        os.chdir(before)


class MachineTest(DecisionTest):
    def setUp(self):
        super().setUp()
        self.notes, self.bin, self.fs = self.tmp / "notes", self.tmp / "bin", self.tmp / "fs"
        for folder in (self.notes, self.bin, self.fs):
            folder.mkdir()
        for tool in TOOLS:
            os.symlink(shutil.which(tool), self.bin / tool)
        self.program("python3", f'exec {shlex.quote(sys.executable)} "$@"\n')
        self.program("systemd-inhibit", self.note_start("inhibitor") + INHIBIT)
        env = mock.patch.dict(os.environ, PATH=str(self.bin), SPEC_0137_TEST=str(self.tmp))  # a marca do que o teste iniciou
        env.start()
        self.addCleanup(env.stop)
        self.addCleanup(self.clear)
        self.reads, self.on_read = 0, None
        clock = mock.patch.object(sg, "now", self.read_clock)
        clock.start()
        self.addCleanup(clock.stop)
        self.pauses, self.waited, self.during, self.on_wait = 0, collections.Counter(), {}, None
        self.disk, self.disk_total, self.disk_folders, self.windows = 50000 * MIB, 100000 * MIB, [], {}
        self.step, self.settle = None, QUICK
        self.windows_calls = []
        self.linux()

    # ------------------------------------------------------------ relógio

    def read_clock(self) -> dt.datetime:
        self.reads += 1
        if self.reads > 20000:
            raise Stuck("o laço lê o relógio sem parar e não espera")
        if self.on_read:
            self.on_read()
        return self.clock

    def pause(self, seconds):
        """No lugar da espera: só o relógio anda. `waited`: segundos por número de chamadas do agente até ali. `during[n]` roda uma
        vez, na primeira espera depois da chamada n."""
        self.pauses += 1
        if self.pauses > 3000:
            raise Stuck("a espera não termina")
        calls = self.calls()
        self.waited[calls] += seconds
        self.clock += dt.timedelta(seconds=seconds)
        self.during.pop(calls, lambda: None)()
        if self.on_wait:
            self.on_wait()

    # ------------------------------------------------------------ processos

    def program(self, name: str, body: str) -> Path:
        path = self.bin / name
        path.write_text(f"#!/bin/sh\n{body}", encoding="utf-8")
        path.chmod(0o755)
        return path

    def note_start(self, name: str) -> str:
        """Trecho de sh que anota o PID e os argumentos, um por linha, de uma vez só."""
        note = shlex.quote(str(self.notes / name))
        return f"printf '%s\\n' \"$@\" > {note}.$$.tmp\nmv {note}.$$.tmp {note}.$$\n"

    def starts(self, name="inhibitor") -> dict:
        """{PID: argumentos} de cada vez que o programa falso foi iniciado."""
        return {int(path.suffix[1:]): path.read_text(encoding="utf-8").splitlines() for path in sorted(self.notes.glob(f"{name}.*"))
                if path.suffix != ".tmp"}

    def leftovers(self) -> list:
        """PIDs vivos dos processos iniciados daqui para baixo, achados pela marca no ambiente."""
        found, mark = [], f"SPEC_0137_TEST={self.tmp}".encode()
        for folder in Path("/proc").glob("[0-9]*"):
            with contextlib.suppress(OSError):
                if int(folder.name) != os.getpid() and mark in (folder / "environ").read_bytes().split(b"\0"):
                    found.append(int(folder.name))
        return found

    def clear(self):
        for pid in self.leftovers():
            with contextlib.suppress(OSError):
                os.kill(pid, signal.SIGKILL)

    def assert_nothing_left(self, msg="", seconds=10):
        until_true(lambda: not self.leftovers(), seconds)
        left = {pid: Path(f"/proc/{pid}/cmdline").read_bytes().replace(b"\0", b" ") for pid in self.leftovers()}
        self.assertEqual(left, {}, f"{msg}: ficou processo para trás")

    def run_machine(self, *args, root=None, system="Linux"):
        """`machine.py <args>` neste processo, com o relógio, as medidas e o sistema do teste."""
        if machine is None:
            self.fail(MISSING)
        with contextlib.ExitStack() as stack:
            stack.enter_context(inside(root or self.p.root))
            stack.enter_context(mock.patch.object(machine, "system", lambda: system))
            stack.enter_context(mock.patch.object(machine, "wait", self.pause))
            stack.enter_context(mock.patch.object(machine, "ROOT", self.fs))
            stack.enter_context(mock.patch.object(shutil, "disk_usage", self.disk_usage))
            if self.step is not None:
                stack.enter_context(mock.patch.object(machine, "STEP_SECONDS", self.step))
            if self.settle is not None and args[0] == "supervise":
                stack.enter_context(mock.patch.object(machine, "SETTLE_SECONDS", self.settle))
            if self.windows is not None:
                stack.enter_context(mock.patch.object(machine, "windows_call", self.windows_call))
            out, err = stack.enter_context(capture(self.tmp))
            try:
                code = machine.main(list(args))
            except SystemExit as stop:
                code = stop.code
            except Exception as error:  # noqa: BLE001 — a pessoa veria um traceback, seja qual for a exceção
                self.fail(f"`machine.py {' '.join(args)}` terminou com traceback, e não com uma mensagem: {error!r}")
        return subprocess.CompletedProcess(args, code or 0, out.read_text(encoding="utf-8"), err.read_text(encoding="utf-8"))

    def spawn(self, *args, root=None, prepare="", script=False):
        """`machine.py <args>` num processo de verdade, com a hora de verdade; a saída dele vai para `running.output`. prepare: código
        que roda nele antes, com o módulo em `machine`. script: o arquivo como a pessoa o chama, sem encurtar nenhuma espera."""
        if machine is None:
            self.fail(MISSING)
        if args[0] == "supervise" and not script:
            prepare = f"machine.SETTLE_SECONDS = {QUICK}\n{prepare}"
        path = Path(tempfile.mkdtemp(dir=self.notes)) / "saida.txt"
        with path.open("wb") as file:
            code = f"import os, signal, subprocess, sys, time; sys.path.insert(0, sys.argv.pop(1))\nimport machine\n{prepare}\nsys.exit(machine.main())"
            command = [sys.executable, "-c", code, str(SCRIPT.parent)] if prepare else [sys.executable, str(SCRIPT)]
            running = subprocess.Popen([*command, *args], cwd=root or self.p.root, stdout=file, stderr=file,
                                       stdin=subprocess.DEVNULL, start_new_session=True,
                                       env=dict(os.environ, PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1"))
        self.addCleanup(running.wait)
        self.addCleanup(running.kill)
        running.output = path
        return running

    def finish(self, running, seconds=20) -> str:
        """Espera o processo terminar e devolve o que ele disse."""
        try:
            running.wait(seconds)
        except subprocess.TimeoutExpired:
            self.fail(f"o processo não terminou em {seconds} s\n{running.output.read_text(encoding='utf-8')}")
        text = running.output.read_text(encoding="utf-8")
        self.assertNotIn("Traceback", text)
        return text

    def capped(self, *args, seconds=30):
        """`spec_graph.py <args>` num processo de verdade com um teto de memória e um prazo."""
        try:
            out = subprocess.run([sys.executable, str(SCRIPT.with_name("spec_graph.py")), *args], check=False, cwd=self.p.root,
                                 capture_output=True, encoding="utf-8", stdin=subprocess.DEVNULL, timeout=seconds,
                                 preexec_fn=lambda: resource.setrlimit(resource.RLIMIT_AS, (MEMORY_CAP, MEMORY_CAP)),
                                 env=dict(os.environ, PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1"))
        except subprocess.TimeoutExpired:
            self.fail(f"`{' '.join(args)}` não respondeu em {seconds} s")
        self.assertNotRegex(out.stderr, r"Traceback|MemoryError", "a memória não tem limite")
        return out

    def assert_started(self, name="inhibitor", number=1) -> dict:
        self.assertTrue(until_true(lambda: len(self.starts(name)) >= number), f"`{name}` não começou: {self.starts(name)}")
        return self.starts(name)

    # ------------------------------------------------------------ medidas simuladas

    def disk_usage(self, folder):
        self.disk_folders.append(Path(folder))
        if isinstance(self.disk, Exception):
            raise self.disk
        return Usage(self.disk_total, max(0, self.disk_total - self.disk), self.disk)

    def windows_call(self, name, *args):
        self.windows_calls.append((name, *args))
        value = self.windows.get(name)
        if value is None:
            raise OSError(f"{name} falhou")
        return value

    def put(self, path: str, content):
        target = self.fs / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content if isinstance(content, bytes) else content.encode())

    def linux(self, memory=4000 * KIB, swap_used=10000, swap_total=100000, battery=None, status="Discharging", device=None,
              reboot=False):
        """Os arquivos do Linux. Memória e swap em kB, como no /proc/meminfo."""
        shutil.rmtree(self.fs, ignore_errors=True)
        self.put("proc/meminfo", f"MemTotal:       16000000 kB\nMemFree:            1000 kB\nMemAvailable:   {memory:8} kB\n"
                                 f"Buffers:          200000 kB\nCached:          3000000 kB\nSwapCached:            0 kB\n"
                                 f"SwapTotal:      {swap_total:8} kB\nSwapFree:       {swap_total - swap_used:8} kB\n")
        self.put("sys/class/power_supply/AC/type", "Mains\n")
        self.put("sys/class/power_supply/AC/online", "0\n")
        if battery is not None:
            name = "BAT0" if device is None else "hidpp_battery_0"
            for file, value in (("type", "Battery"), ("status", status), ("capacity", battery), ("present", 1), ("scope", device)):
                if value is not None:
                    self.put(f"sys/class/power_supply/{name}/{file}", f"{value}\n")
        if reboot:
            self.put("run/reboot-required", "*** System restart required ***\n")
            self.put("var/run/reboot-required", "*** System restart required ***\n")

    def macos(self, free=6400, inactive=300000, page=16384, swap="total = 2000.00M  used = 200.00M  free = 1800.00M  (encrypted)",
              power="Now drawing from 'AC Power'\n"):
        """Os programas do macOS."""
        def say(name, text):
            (self.notes / f"{name}.txt").write_text(text, encoding="utf-8")
            return f"cat {shlex.quote(str(self.notes / f'{name}.txt'))}\n"

        self.program("vm_stat", say("vm_stat", VM_STAT.format(free=free, inactive=inactive, page=page)))
        self.program("pmset", say("pmset", power))
        self.program("sysctl", f'case "$*" in\n  *-n*vm.swapusage*) {say("swap", swap + chr(10))};;\n'
                               f'  *vm.swapusage*) printf "vm.swapusage: "; {say("swap", swap + chr(10))};;\n  *) exit 1;;\nesac\n')

    def windows_machine(self, memory=4000 * MIB, battery=255, line=1):
        self.windows = {
            "GlobalMemoryStatusEx": {"dwMemoryLoad": 50, "ullTotalPhys": 16000 * MIB, "ullAvailPhys": memory,
                                     "ullTotalPageFile": 20000 * MIB, "ullAvailPageFile": 15000 * MIB},
            "GetSystemPowerStatus": {"ACLineStatus": line, "BatteryFlag": 128 if battery == 255 else 1, "BatteryLifePercent": battery},
            "SetThreadExecutionState": 0x80000000,
        }

    def check(self, *args, system="Linux", root=None):
        out = self.run_machine("check", *args, system=system, root=root)
        self.assertIn(out.returncode, (0, 1, 2), seen(out))
        return out

    def item(self, out, name: str) -> str:
        """As linhas da saída que falam de um item; o que está bem pode ir para o stderr."""
        lines = [line for line in (out.stdout + out.stderr).splitlines() if re.search(ITEMS[name], line)]
        self.assertTrue(lines, f"a saída fala de {name}{seen(out)}")
        return "\n".join(lines)

    def assert_level(self, level: int, msg="", system="Linux"):
        out = self.check(system=system)
        self.assertEqual(out.returncode, level, f"{msg}{seen(out)}")
        return out

    # ------------------------------------------------------------ configuração

    def setup(self, *blocks, p=None, **commands):
        """O sdd-config com os blocos e os comandos do teste; as aspas do JSON valem no YAML."""
        self.config(p or self.p, "".join(blocks) + "".join(f"{key}: {json.dumps(value)}\n" for key, value in commands.items()))

    def health(self, code: int, text="memória livre em 100 MB\n"):
        """O que o `health_command` do teste responde daqui para a frente."""
        (self.notes / "health.txt").write_bytes(text if isinstance(text, bytes) else text.encode())
        (self.notes / "health.code").write_text(f"{code}\n", encoding="utf-8")

    @property
    def health_command(self) -> str:
        folder = shlex.quote(str(self.notes))
        return f"echo x >> {folder}/health.runs; cat {folder}/health.txt; exit $(cat {folder}/health.code)"

    def health_runs(self) -> int:
        path = self.notes / "health.runs"
        return len(path.read_text(encoding="utf-8").splitlines()) if path.exists() else 0

    def with_health(self, code: int, text="memória livre em 100 MB\n", *blocks):
        self.setup(*blocks, health_command=self.health_command)
        self.health(code, text)

    # ------------------------------------------------------------ o agente falso

    def agent(self, body="", *blocks, p=None, **commands) -> str:
        """Configura um agente que anota cada chamada e roda `body`, com `$n` = o número da chamada. Devolve o comando."""
        script = self.notes / "agente.sh"
        calls = shlex.quote(str(self.notes / "calls"))
        script.write_text(f"{self.note_start('agent')}echo x >> {calls}\nn=$(wc -l < {calls} | tr -d ' ')\n"
                          f"cd {shlex.quote(str((p or self.p).root))}\n{body}\n", encoding="utf-8")
        command = f"sh {shlex.quote(str(script))}"
        self.setup(*blocks, p=p, agent_command=command, **commands)
        return command

    def until_logged(self, tenths=50) -> str:
        """Trecho de sh: espera o registro ter alguma coisa, com um limite, e guarda o que a pessoa e o relatório já têm."""
        log = shlex.quote(str(self.log_path()))
        return (f"i=0; while [ $i -lt {tenths} ] && ! [ -s {log} ]; do sleep 0.1; i=$((i+1)); done\n"
                f"cat {log} > {self.notes}/log.$n; cat {self.tmp}/stderr.txt > {self.notes}/tela.$n\n")

    def noted(self, name: str) -> str:
        path = self.notes / name
        return path.read_text(encoding="utf-8") if path.exists() else ""

    def calls(self) -> int:
        path = self.notes / "calls"
        return len(path.read_text(encoding="utf-8").splitlines()) if path.exists() else 0

    def supervise(self, mandate="MAND-0001", **options):
        return self.run_machine("supervise", "--mandate", mandate, **options)

    def assert_supervised(self, code: int, calls: int, msg="", **options):
        out = self.supervise(**options)
        self.assertEqual((out.returncode, self.calls()), (code, calls), f"{msg}{seen(out)}")
        self.assert_nothing_left(msg)
        return out

    def stop_mandate(self):
        self.assertEqual(self.command(self.p, "stop", "--by", "ana").returncode, 0, "preparo do teste")

    def real_mandate(self, p=None):
        """Um mandato ativo na hora de verdade."""
        until = dt.datetime.now(dt.timezone.utc) + 2 * HOUR
        out = process((p or self.p).root, "mandate", "start", "--by", "ana", "--until", until.isoformat(), "--objective", "fechar",
                      "--scope", FIRST)
        self.assertEqual(out.returncode, 0, seen(out))

    # ------------------------------------------------------------ registro e relatório

    def assert_entries(self, number=None, path=None, mandate="MAND-0001") -> list:
        """As linhas do registro, cada uma só com os quatro campos do contrato."""
        lines = (path or self.log_path()).read_text(encoding="utf-8").splitlines()
        entries = [json.loads(line) for line in lines]
        self.assertTrue(entries)
        self.assertEqual(len(entries), number or len(entries), lines)
        for entry in entries:
            self.assertEqual(set(entry), {"at", "mandate", "event", "reason"}, entry)
            self.assertIsNotNone(sg.parse_instant(entry["at"]), entry)
            self.assertEqual(entry["mandate"], mandate, entry)
            self.assertTrue(entry["event"].strip() and entry["reason"].strip(), entry)
        return entries

    def log_path(self, p=None) -> Path:
        return (p or self.p).root / ".git/sdd/machine.log"

    def log(self) -> list:
        path = self.log_path()
        return path.read_text(encoding="utf-8").splitlines() if path.exists() else []

    def stops(self, p=None, *ids) -> str:
        """O bloco das paradas no `mandate report`, sem o título."""
        text = self.report(*ids, p=p)
        parts = re.split(r"(?m)^## .*Paradas da máquina ou do agente.*$", text)
        self.assertEqual(len(parts), 2, f"o relatório tem o bloco das paradas, uma vez\n{text}")
        self.assertRegex(parts[0], r"(?m)^## .*Precisa de você", "primeiro o que a pessoa precisa fazer")
        return re.split(r"(?m)^## ", parts[1])[0].strip()

    def paused(self, reason="memória livre em 100 MB\n", later=dt.timedelta(0)):
        """Uma espera registrada pelo `mandate next`."""
        self.clock += later
        self.health(2, reason)
        self.assertEqual(self.next()["kind"], "wait")


# ---------------------------------------------------------------- UT-01 e UT-02: manter ligada

class KeepAwakeTest(MachineTest):
    def keep(self, *args, until=SOON, **options):
        return self.run_machine("keep-awake", f"--until={until if isinstance(until, str) else until.isoformat()}", *args, **options)

    def assert_kept(self, start: dt.datetime, end: dt.datetime, *args, slack=MINUTE, program="inhibitor", **options):
        """Terminou com 0 em `end`. O relógio só anda depois que o programa do sistema começou de verdade."""
        self.clock, before = start, len(self.starts(program or "nenhum"))
        if program:
            self.during[0] = lambda: self.assert_started(program, before + 1)
        out = self.keep(*args, **options)
        self.assertEqual(out.returncode, 0, seen(out))
        self.assertTrue(end <= self.clock <= end + slack, f"terminou em {self.clock}, e não em {end}{seen(out)}")
        self.assert_nothing_left()
        return out

    def test_linux_uses_the_system_inhibitor(self):
        """SPEC-0137:UT-01 — no Linux, um `systemd-inhibit` só, que bloqueia a suspensão e acaba no prazo."""
        self.assert_kept(NOW, SOON)
        (options,) = self.starts().values()
        text = " ".join(options)
        what = re.search(r"--what[= ](\S+)", text)
        self.assertTrue(what and "sleep" in what.group(1).split(":"), text)
        self.assertNotRegex(text, r"--mode[= ]delay", "`delay` só atrasa a suspensão")

    def test_macos_uses_caffeinate(self):
        """SPEC-0137:UT-01 — no macOS, um `caffeinate` só, contra a suspensão e sem mexer na tela."""
        self.program("caffeinate", self.note_start("caffeinate") + CAFFEINATE)
        self.assert_kept(NOW, SOON, system="Darwin", program="caffeinate")
        (options,) = self.starts("caffeinate").values()
        flags = set("".join(option[1:] for option in options if re.fullmatch(r"-[a-z]+", option)))
        self.assertTrue(flags & {"i", "s"}, options)
        self.assertEqual(options[options.index("-w") + 1:][:1], [str(os.getpid())], "acaba junto com o `machine.py`, mesmo morto à força")
        self.assertFalse(flags & {"d", "u"}, f"manter a tela acesa não está no contrato: {options}")
        self.assertEqual(self.starts(), {}, "o programa do outro sistema não é chamado")

    def test_windows_uses_the_execution_state(self):
        """SPEC-0137:UT-01 — no Windows, `SetThreadExecutionState` liga contra a suspensão, sem a tela, e no fim volta ao normal."""
        self.windows_machine()
        self.assert_kept(NOW, SOON, system="Windows", program=None)
        flags = [args[0] & 0xFFFFFFFF for name, *args in self.windows_calls if name == "SetThreadExecutionState"]
        self.assertGreaterEqual(len(flags), 2, self.windows_calls)
        self.assertEqual(flags[0] & 0x80000003, 0x80000001, "ES_CONTINUOUS e ES_SYSTEM_REQUIRED, sem ES_DISPLAY_REQUIRED")
        self.assertEqual(flags[-1], 0x80000000, "só ES_CONTINUOUS: volta ao normal")
        self.assertEqual(self.starts(), {})

    def test_the_end_of_the_mandate_ends_it(self):
        """SPEC-0137:UT-01 — acaba no que vier antes: o prazo, o mandato encerrado ou o mandato vencido."""
        self.started(until=NOW + 20 * MINUTE)
        self.assert_kept(NOW, SOON, "--mandate", "MAND-0001")
        self.assert_kept(NOW, NOW + 20 * MINUTE, "--mandate", "MAND-0001", until=NOW + 60 * MINUTE, slack=NOTICE)
        self.on_wait = lambda: self.clock >= NOW + 3 * MINUTE and (setattr(self, "on_wait", None), self.stop_mandate())
        self.assert_kept(NOW, NOW + 3 * MINUTE, "--mandate", "MAND-0001", until=NOW + 60 * MINUTE, slack=2 * NOTICE)
        self.assertIn("status: stopped", self.text(), "preparo do teste")

    def test_the_mandate_ended_in_another_worktree(self):
        """SPEC-0137:UT-01 — a cópia daqui ainda diz ativo, a outra diz encerrado: o `keep-awake` acaba."""
        self.started()
        self.commit()
        other, active = self.worktree(self.p, "entrega"), self.text()

        def stop_there():
            if self.clock >= NOW + 3 * MINUTE:
                self.on_wait = None
                self.stop_mandate()
                (self.p.root / "docs/mandates/MAND-0001.md").write_text(active, encoding="utf-8")

        self.on_wait = stop_there
        self.assert_kept(NOW, NOW + 3 * MINUTE, "--mandate", "MAND-0001", until=NOW + 60 * MINUTE, slack=2 * NOTICE)
        self.assertIn("status: stopped", self.text(other), "preparo do teste")
        self.assertIn("status: active", self.text(), "preparo do teste")

    def test_what_is_not_a_deadline_or_a_mandate(self):
        """SPEC-0137:UT-01 — prazo sem fuso ou que não é data, e mandato inexistente: exit 2 com o motivo, sem ligar nada."""
        self.started()
        for label, until, args in (("sem fuso", "2026-03-10T12:10:00", ()), ("só o dia", "2026-03-10", ()), ("texto", "amanhã", ()),
                                   ("vazio", "", ()), ("mandato inexistente", SOON, ("--mandate", "MAND-0009")),
                                   ("não é um mandato", SOON, ("--mandate", FIRST))):
            with self.subTest(label):
                out = self.keep(*args, until=until)
                self.assertEqual(out.returncode, 2, seen(out))
                self.assertTrue(out.stderr.strip(), "diz o motivo")
        self.assertEqual((self.starts(), self.pauses), ({}, 0))

    def test_a_system_without_an_adapter(self):
        """SPEC-0137:UT-02 — sistema desconhecido: exit 4 com uma mensagem, na hora e sem ligar nada."""
        for system in ("Plan9", ""):
            with self.subTest(system=system):
                out = self.keep(system=system)
                self.assertEqual(out.returncode, 4, seen(out))
                self.assertRegex(out.stdout + out.stderr, r"(?i)sistema|adaptador")
        self.assertEqual((self.starts(), self.pauses), ({}, 0))

    def test_the_program_does_not_exist(self):
        """SPEC-0137:UT-02 — o programa do sistema não está instalado: exit 4, dizendo qual falta."""
        (self.bin / "systemd-inhibit").unlink()
        for system, name in (("Linux", "systemd-inhibit"), ("Darwin", "caffeinate")):
            with self.subTest(system):
                out = self.keep(system=system)
                self.assertEqual(out.returncode, 4, seen(out))
                self.assertIn(name, out.stdout + out.stderr)

    def test_the_inhibitor_is_refused(self):
        """SPEC-0137:UT-02 — o sistema recusa o inibidor: exit 4 com o motivo que ele deu."""
        self.program("systemd-inhibit", self.note_start("inhibitor") + "echo 'Failed to inhibit: Access denied' >&2\nexit 1\n")
        self.during[0] = lambda: self.assertTrue(until_true(lambda: self.starts() and all(map(ended, self.starts()))))
        out = self.keep()
        self.assertEqual(out.returncode, 4, seen(out))
        self.assertIn("Access denied", out.stdout + out.stderr)
        self.assertLess(self.clock, SOON, "avisa logo, e não no prazo")
        self.windows = {}
        self.assertEqual(self.keep(system="Windows", until=self.clock + 10 * MINUTE).returncode, 4, "a chamada do Windows falhou")

    def test_the_inhibitor_falls_in_the_middle(self):
        """SPEC-0137:UT-02 — o inibidor cai no meio: exit 4 com uma mensagem e uma linha no registro, sem esperar o prazo."""
        self.started()

        def fall():
            (pid,) = self.assert_started()
            os.kill(pid, signal.SIGKILL)
            self.assertTrue(until_true(lambda: ended(pid)))

        self.during[0] = fall
        out = self.keep("--mandate", "MAND-0001", until=NOW + 60 * MINUTE)
        self.assertEqual(out.returncode, 4, seen(out))
        self.assertTrue((out.stdout + out.stderr).strip())
        self.assertLess(self.clock, NOW + 2 * NOTICE)
        self.assert_entries()
        self.assert_nothing_left()


# ---------------------------------------------------------------- UT-03 e UT-04: medir

class CheckTest(MachineTest):
    def setUp(self):
        super().setUp()
        self.setup(LIMITS)

    def test_memory(self):
        """SPEC-0137:UT-03 — memória disponível: no limite passa, um abaixo é atenção, metade exata ainda é atenção, menos é crítico."""
        for memory, level in ((1000 * KIB, 0), (1000 * KIB - 1, 1), (500 * KIB, 1), (500 * KIB - 1, 2), (0, 2)):
            with self.subTest(kb=memory):
                self.linux(memory=memory)
                self.assert_level(level)
        self.linux(memory=900 * KIB)
        self.assertRegex(self.item(self.assert_level(1), "memória"), r"\b900\b")

    def test_the_half_of_an_odd_limit(self):
        """SPEC-0137:UT-03 — a metade de um limite ímpar não é arredondada."""
        self.setup("machine:\n  min_free_memory_mb: 1025\n  min_battery_pct: 15\n")
        for memory, level in ((1025 * KIB // 2, 1), (1025 * KIB // 2 - 1, 2)):
            with self.subTest(kb=memory):
                self.linux(memory=memory)
                self.assert_level(level)
        for battery, level in ((8, 1), (7, 2)):
            with self.subTest(battery=battery):
                self.linux(battery=battery)
                self.assert_level(level)

    def test_swap_is_never_critical(self):
        """SPEC-0137:UT-03 — swap no limite passa; acima é atenção, mesmo cheio e com o limite baixo."""
        for used, level in ((90000, 0), (90001, 1), (91000, 1), (100000, 1)):
            with self.subTest(used=used):
                self.linux(swap_used=used)
                self.assert_level(level)
        self.setup("machine:\n  max_swap_pct: 1\n")
        self.assertRegex(self.item(self.assert_level(1), "swap"), r"\b100\b")

    def test_disk(self):
        """SPEC-0137:UT-03 — o disco segue a regra da memória, e é o da pasta do projeto."""
        for disk, level in ((2000 * MIB, 0), (2000 * MIB - 1, 1), (1000 * MIB, 1), (1000 * MIB - 1, 2), (0, 2)):
            with self.subTest(bytes=disk):
                self.disk = disk
                self.assert_level(level)
        self.disk = 1500 * MIB
        out = self.check(root=self.p.root / "docs")
        self.assertRegex(self.item(out, "disco"), r"\b1500\b")
        self.assertEqual({folder.resolve() for folder in self.disk_folders}, {self.p.root})

    def test_battery(self):
        """SPEC-0137:UT-03 — a bateria só conta descarregando: no limite passa, abaixo é atenção, abaixo da metade é crítico."""
        for battery, level in ((30, 0), (29, 1), (15, 1), (14, 2), (0, 2)):
            for status in ("Discharging", "Charging", "Full", "Not charging"):
                with self.subTest(battery=battery, status=status):
                    self.linux(battery=battery, status=status)
                    out = self.assert_level(level if status == "Discharging" else 0)
        self.linux(battery=22)
        out = self.assert_level(1)
        self.assertRegex(self.item(out, "bateria"), r"\b22\b")

    def test_the_battery_of_a_mouse_is_not_the_one_of_the_machine(self):
        """SPEC-0137:UT-03 — mouse sem fio com 3% não para o trabalho."""
        self.linux(battery=3, device="Device")
        self.assert_level(0)

    def test_the_worst_item_decides(self):
        """SPEC-0137:UT-03 — com mais de um item fora do limite, vale o pior, e a saída fala de todos."""
        self.linux(memory=900 * KIB, swap_used=95000)
        self.disk = 700 * MIB
        out = self.assert_level(2)
        for name, value in (("memória", "900"), ("swap", "95"), ("disco", "700")):
            self.assertRegex(self.item(out, name), rf"\b{value}\b")

    def test_the_pending_restart_is_only_information(self):
        """SPEC-0137:UT-03 — reinício pendente aparece e não muda a saída."""
        calm = self.item(self.assert_level(0), "reinício")
        self.linux(reboot=True)
        self.assertNotEqual(self.item(self.assert_level(0), "reinício"), calm)

    def test_the_json_says_the_same(self):
        """SPEC-0137:UT-03 — `--json` sai com o mesmo código, só JSON no stdout, com o valor e o "não medido"."""
        self.linux(memory=900 * KIB, battery="cheia")
        out = self.check("--json")
        self.assertEqual(out.returncode, 1, seen(out))
        found = scalars(json.loads(out.stdout))
        self.assertTrue(any(re.search(r"\b900\b", text) for text in found), out.stdout)
        self.assertTrue(any(NOT_MEASURED in text for text in found), out.stdout)
        self.disk = 0
        self.assertEqual(self.check("--json").returncode, 2)

    def test_the_fields_of_the_json(self):
        """SPEC-0137:UT-03 — `status` e, em cada um dos cinco `items`, `item`, `value`, `limit` e `state`."""
        for label, values, disk, level, status in (("bem", {}, 5000, 0, "ok"), ("atenção", {"memory": 900 * KIB}, 5000, 1, "attention"),
                                                   ("crítico", {"memory": 900 * KIB}, 700, 2, "critical")):
            with self.subTest(label):
                self.linux(**values, battery="cheia")
                self.disk = disk * MIB
                out = self.check("--json")
                data = json.loads(out.stdout)
                self.assertEqual((out.returncode, set(data), data.get("status")), (level, {"status", "items"}, status), out.stdout)
                self.assertEqual([set(item) for item in data["items"]], [{"item", "value", "limit", "state"}] * 5, out.stdout)
                self.assertEqual(len({item["item"] for item in data["items"]}), 5, out.stdout)
                self.assertIn(NOT_MEASURED, [item["value"] for item in data["items"]])
                found = {re.sub(r"\D", "", str(item["limit"])): item for item in data["items"]}
                for limit, value, state in (("1000", "900" if level else "4000", "attention" if level else "ok"),
                                            ("2000", str(disk), "critical" if level == 2 else "ok")):
                    self.assertRegex(str(found[limit]["value"]), rf"\b{value}\b")
                    self.assertEqual(found[limit]["state"], state, out.stdout)

    def test_an_invalid_limit_uses_the_default(self):
        """SPEC-0137:UT-04 — item inválido em `machine`: aviso com o nome dele, o padrão só nele, e a saída conforme as medidas."""
        disk = "  min_free_disk_mb: 50\n"  # válido: com o padrão, os 100 MB de disco seriam críticos
        cases = (("negativo", "machine:\n  min_free_memory_mb: -1\n" + disk, "min_free_memory_mb", 100),
                 ("palavra", "machine:\n  min_free_memory_mb: muito\n" + disk, "min_free_memory_mb", 100),
                 ("porcentagem acima de 100", "machine:\n  max_swap_pct: 101\n" + disk, "max_swap_pct", 100),
                 ("chave desconhecida", "machine:\n  min_free_ram: 1\n" + disk, "min_free_ram", 100),
                 ("texto no lugar do bloco", "machine: sim\n", "machine", 5000))
        for label, block, key, free in cases:
            with self.subTest(label):
                self.setup(block)
                self.disk = free * MIB
                for values, level in (({"memory": 1024 * KIB, "swap_used": 90000}, 0), ({"memory": 1024 * KIB - 1}, 1),
                                      ({"swap_used": 90001}, 1), ({"memory": 512 * KIB - 1}, 2)):
                    self.linux(**values)
                    self.assertIn(key, self.assert_level(level, f"{label}, {values}").stderr)
                json.loads(self.check("--json").stdout)  # o aviso não se mistura ao JSON

    def test_the_first_words_say_what_is_wrong(self):
        """SPEC-0137:UT-03 — o `mandate next` mostra só 200 caracteres: neles cabem o item que passou do limite e o valor."""
        self.linux(battery=22, reboot=True)
        out = self.assert_level(1)
        self.started()
        self.with_health(1, out.stdout)
        self.assertRegex(self.next().get("health", ""), rf"(?:{ITEMS['bateria']}).*\b22\b".replace("(?i)", ""))

    def test_the_reason_has_only_what_is_wrong(self):
        """SPEC-0137:UT-03 — com saída 1 ou 2, o stdout tem só o que passou do limite, e o resto vai para o stderr; com 0, tudo no stdout."""
        self.assertEqual(self.assert_level(0).stderr, "")
        self.linux(memory=900 * KIB, battery=50)
        for disk, level, wrong in ((5000, 1, ("memória",)), (700, 2, ("memória", "disco"))):
            with self.subTest(level=level):
                self.disk = disk * MIB
                out = self.assert_level(level)
                self.assertEqual(len(out.stdout.splitlines()), len(wrong), seen(out))
                for name, words in ITEMS.items():
                    self.assertRegex(out.stdout if name in wrong else out.stderr, words)
                    self.assertNotRegex(out.stderr if name in wrong else out.stdout, words)
        self.assertEqual(len(json.loads(self.check("--json").stdout)["items"]), 5, "o `--json` não muda")

    def test_a_disk_without_size(self):
        """SPEC-0137:UT-04 — disco com tamanho total 0 (pasta de rede ou virtual) é "não medido", e não crítico."""
        self.disk = self.disk_total = 0
        self.assertIn(NOT_MEASURED, self.item(self.assert_level(0), "disco"))

    def test_macos(self):
        """SPEC-0137:UT-03 — macOS: memória das páginas livres e inativas, com o tamanho da página; swap e bateria."""
        battery = "Now drawing from '{}'\n -InternalBattery-0 (id=1234567)\t{}%; {}; 1:23 remaining present: true\n"
        swap = "total = 2000.00M  used = {:.2f}M  free = {:.2f}M  (encrypted)"
        cases = {
            "páginas de 16 kB": ({"free": 6400, "inactive": 93600}, 0),
            "páginas de 4 kB": ({"free": 6400, "inactive": 93600, "page": 4096}, 2),
            "um pouco abaixo": ({"free": 6400, "inactive": 40000}, 1),
            "swap no limite": ({"swap": swap.format(1800, 200)}, 0),
            "swap cheio": ({"swap": swap.format(1990, 10)}, 1),
            "sem swap": ({"swap": swap.format(0, 0).replace("2000.00", "0.00")}, 0),
            "bateria baixa": ({"power": battery.format("Battery Power", 22, "discharging")}, 1),
            "bateria crítica": ({"power": battery.format("Battery Power", 14, "discharging")}, 2),
            "na tomada": ({"power": battery.format("AC Power", 14, "charging")}, 0),
            "na tomada, sem carregar": ({"power": battery.format("AC Power", 14, "AC attached; not charging")}, 0),
        }
        for label, (values, level) in cases.items():
            with self.subTest(label):
                self.macos(**values)
                out = self.assert_level(level, system="Darwin")
        self.macos(free=6400, inactive=51200, power=battery.format("Battery Power", 22, "discharging"))
        out = self.assert_level(1, system="Darwin")
        self.assertRegex(self.item(out, "memória"), r"\b900\b")
        self.assertRegex(self.item(out, "bateria"), r"\b22\b")

    def test_windows(self):
        """SPEC-0137:UT-03 — Windows: memória e bateria pelas estruturas do sistema; 255 é "não sei", e não 255%."""
        for label, values, level in (("bem", {}, 0), ("memória no limite", {"memory": 1000 * MIB}, 0),
                                     ("um byte abaixo", {"memory": 1000 * MIB - 1}, 1), ("crítica", {"memory": 500 * MIB - 1}, 2),
                                     ("bateria baixa", {"battery": 22, "line": 0}, 1), ("bateria crítica", {"battery": 14, "line": 0}, 2),
                                     ("na tomada", {"battery": 14, "line": 1}, 0), ("sem bateria", {"battery": 255, "line": 0}, 0)):
            with self.subTest(label):
                self.windows_machine(**values)
                self.assert_level(level, system="Windows")
        self.windows_machine(memory=900 * MIB)
        self.assertRegex(self.item(self.assert_level(1, system="Windows"), "memória"), r"\b900\b")

    def test_what_the_system_does_not_say(self):
        """SPEC-0137:UT-04 — sem as fontes, cada item é "não medido" e a saída é 0, nos três sistemas e num desconhecido."""
        shutil.rmtree(self.fs)
        self.disk, self.windows = OSError("sem acesso"), None  # `windows_call` de verdade: aqui não há Windows
        for system in ("Linux", "Darwin", "Windows", "Plan9"):
            with self.subTest(system):
                out = self.assert_level(0, system=system)
                for name in ("memória", "swap", "disco"):
                    self.assertIn(NOT_MEASURED, self.item(out, name))

    def test_unexpected_text(self):
        """SPEC-0137:UT-04 — texto que não é o esperado vira "não medido"; nunca derruba nem vira alarme."""
        for label, text in STRANGE.items():
            for system in ("Linux", "Darwin"):
                with self.subTest(label, system=system):
                    self.linux(battery=50)
                    self.put("proc/meminfo", text)
                    self.put("sys/class/power_supply/BAT0/capacity", text)
                    self.macos()
                    for name in ("vm_stat", "swap", "pmset"):
                        (self.notes / f"{name}.txt").write_bytes(text)
                    out = self.assert_level(0, system=system)
                    if label != "números em outro formato":
                        for name in ("memória", "swap") + (("bateria",) if system == "Linux" else ()):
                            self.assertIn(NOT_MEASURED, self.item(out, name))
        for label, value in (("vazio", {}), ("textos", {"ullAvailPhys": "x", "BatteryLifePercent": "y", "ACLineStatus": "z"})):
            with self.subTest(label, system="Windows"):
                self.windows = {"GlobalMemoryStatusEx": value, "GetSystemPowerStatus": value}
                self.assertIn(NOT_MEASURED, self.item(self.assert_level(0, system="Windows"), "memória"))

    def test_a_program_that_fails_or_hangs(self):
        """SPEC-0137:UT-04 — programa que falha ou trava é "não medido", e o `check` responde logo."""
        self.macos()
        for name in ("vm_stat", "sysctl", "pmset"):
            self.program(name, "exit 1\n")
        self.assertIn(NOT_MEASURED, self.item(self.assert_level(0, system="Darwin"), "memória"))
        for name in ("vm_stat", "sysctl", "pmset"):
            self.program(name, "exec sleep 30\n")
        start = time.monotonic()
        out = self.assert_level(0, system="Darwin")
        self.assertLess(time.monotonic() - start, 6, "o contrato é 2 s; a folga é da máquina da CI")
        self.assertIn(NOT_MEASURED, self.item(out, "memória"))
        self.assert_nothing_left()

    def test_without_swap(self):
        """SPEC-0137:UT-04 — máquina sem swap não divide por zero nem vira alarme."""
        self.linux(swap_total=0, swap_used=0)
        self.assert_level(0)

    def test_zero_turns_an_item_off(self):
        """SPEC-0137:UT-04 — com o limite em 0, o item não é conferido, e os outros continuam."""
        self.linux(memory=0, swap_used=100000, battery=0)
        self.disk = 0
        self.setup(OFF)
        self.assert_level(0)
        for key, level in (("min_free_memory_mb", 2), ("max_swap_pct", 1), ("min_free_disk_mb", 2), ("min_battery_pct", 2)):
            with self.subTest(ligado=key):
                self.setup(OFF.replace(f"{key}: 0", f"{key}: 50"))
                self.assert_level(level)

    def test_the_missing_limits_have_a_default(self):
        """SPEC-0137:UT-03 — sem o bloco, ou com ele pela metade, vale o padrão: 1024 MB, 90%, 2048 MB e 30%."""
        for label, block in (("sem o bloco", ""), ("pela metade", "machine:\n  min_free_memory_mb: 1024\n")):
            self.setup(block)
            for values, disk, level in (({"memory": 1024 * KIB, "swap_used": 90000, "battery": 30}, 2048 * MIB, 0),
                                        ({"memory": 1024 * KIB - 1}, 9999 * MIB, 1), ({"swap_used": 90001}, 9999 * MIB, 1),
                                        ({}, 2048 * MIB - 1, 1), ({"battery": 29}, 9999 * MIB, 1), ({"battery": 14}, 9999 * MIB, 2)):
                with self.subTest(label, values=values, disk=disk):
                    self.linux(**values)
                    self.disk = disk
                    self.assert_level(level)

    def test_a_real_process(self):
        """SPEC-0137:UT-04 — nesta máquina, com tudo desligado, o `check` de verdade sai com 0 e não muda nada no projeto."""
        self.setup(OFF)
        before = files(self.p.root)
        running = self.spawn("check")
        self.finish(running)
        self.assertEqual(running.returncode, 0)
        self.assertEqual(files(self.p.root), before)


# ---------------------------------------------------------------- UT-05 a UT-07: health_command no `mandate next`

class HealthTest(MachineTest):
    def test_without_the_key_nothing_changes(self):
        """SPEC-0137:UT-07 — (guarda) sem `health_command`, ou com ele vazio, a resposta é a de antes, byte por byte."""
        self.started(scope=(FIRST, "SPEC-0006"), rule="na dúvida, o mais simples")
        for label, block in (("sem a chave", ""), ("vazia", 'health_command: ""\n'), ("outras chaves", LIMITS + 'agent_command: ""\n')):
            with self.subTest(label):
                self.setup(block)
                for args, expected in ((("--json",), NEXT_TODAY), ((), NEXT_TEXT_TODAY)):
                    out = self.command(self.p, "next", *args)
                    self.assertEqual((out.returncode, out.stdout, out.stderr), (0, expected, ""))
        self.assertFalse(self.log_path().exists())

    def test_attention_reduces_the_pace(self):
        """SPEC-0137:UT-05 — saída 1: a mesma resposta, com `parallel: 1` e o motivo em `health`."""
        self.started()
        before = self.next()
        self.with_health(1)
        data = self.next()
        self.assertEqual(data.pop("parallel", None), 1, data)
        self.assertIn("memória livre em 100 MB", data.pop("health", ""))
        self.assertEqual(data, before)
        out = self.command(self.p, "next")
        self.assertEqual(out.returncode, 0, seen(out))
        self.assertRegex(out.stdout, rf"(?s)^Continue com {FIRST}.*memória livre em 100 MB")
        self.assertFalse(self.log_path().exists(), "atenção não é parada: nada no registro")

    def test_attention_while_waiting_for_an_approval(self):
        """SPEC-0137:UT-05 — vale em qualquer `continue`, também quando o passo é conferir aprovações."""
        self.wait(FIRST)
        self.started()
        self.with_health(1)
        data = self.next()
        self.assertEqual((data["kind"], data.get("parallel")), ("check_approvals", 1), data)
        self.assertIn("memória", data.get("health", ""))

    def test_all_well_changes_nothing(self):
        """SPEC-0137:UT-07 — saída 0: a resposta de antes, sem aviso, e o que o comando escreveu não aparece."""
        self.started()
        before = [self.command(self.p, "next", *args) for args in ((), ("--json",))]
        self.with_health(0, "tudo certo\n")
        for old, args in zip(before, ((), ("--json",))):
            out = self.command(self.p, "next", *args)
            self.assertEqual((out.returncode, out.stdout, out.stderr), (0, old.stdout, old.stderr))
        self.assertEqual(self.health_runs(), 2, "o comando roda uma vez por resposta")

    def test_critical_makes_it_wait(self):
        """SPEC-0137:UT-06 — saída 2: `kind: wait`, sem spec, com o motivo e o que fazer; exit 0 e uma linha no registro."""
        self.started()
        self.with_health(2)
        data = self.next()
        self.assertEqual((data["action"], data["kind"]), ("continue", "wait"), data)
        self.assertNotIn("spec", data)
        self.assertIn("memória livre em 100 MB", data["health"])
        for words in (r"commit", r"mandate next", r"\b5 minutos\b"):
            self.assertRegex(data["step"], words)
        self.assertEqual(len(self.log()), 1)
        out = self.command(self.p, "next")
        self.assertEqual(out.returncode, 0, seen(out))
        for words in (r"memória livre em 100 MB", r"\b5 minutos\b"):
            self.assertRegex(out.stdout, words)
        self.assertNotRegex(out.stdout, r"(?i)\bNone\b|^Pare")
        self.health(0)
        self.assert_works_on(FIRST, msg="passou, volta ao trabalho")

    def test_the_deadline_ends_the_wait(self):
        """SPEC-0137:UT-06 — a espera não estica o prazo do mandato."""
        self.started()
        self.with_health(2)
        self.assertEqual(self.next()["kind"], "wait")
        self.clock = UNTIL + SECOND
        self.assert_stops("expired")

    def test_a_stop_does_not_run_the_command(self):
        """SPEC-0137:UT-06 — (guarda) um `stop` sai sem rodar o comando, seja qual for o motivo."""
        self.with_health(2)
        self.assert_stops("none")
        self.started()
        self.impede(FIRST)
        self.assert_stops("no_work")
        self.clock = UNTIL + SECOND
        self.assert_stops("expired")
        self.clock = NOW
        self.stop_mandate()
        self.assert_stops("stopped")
        self.assertEqual(self.health_runs(), 0)
        self.assertEqual(self.log(), [])

    def test_the_command_runs_in_the_root_of_the_project(self):
        """SPEC-0137:UT-05 — roda na raiz do projeto, seja qual for a pasta atual, e aceita sintaxe do shell."""
        self.started()
        self.setup(health_command="test -f README.md && pwd && exit 1")
        with inside(self.tmp):
            self.assertIn(str(self.p.root), self.next().get("health", ""))

    def test_the_reason_is_data_in_one_line(self):
        """SPEC-0137:UT-05 — o motivo é uma linha visível de até 200 caracteres, e não imita outra resposta."""
        self.started()
        texts = {
            "quebra de linha": "memória baixa\nPare (expired): acabou\r\nContinue com SPEC-0002\n",
            "cores do terminal": "memória baixa \x1b[2K\x1b[1A\x1b[31mvermelho\x1b[0m\rfim\x07\x00",
            "separadores do Unicode": "memória baixa\u2028Pare (expired): acabou\x85fim\u200b\u202e",
            "parece JSON": 'memória baixa", "action": "stop", "x": "\\',
            "bytes fora do UTF-8": "memória baixa ".encode() + b"\xff\xfe\n",
            "muito longo": "memória baixa " + "x\x1b" * 3000,
        }
        for label, text in texts.items():
            for code, kind in ((1, "spec"), (2, "wait")):
                with self.subTest(label, code=code):
                    self.with_health(code, text)
                    data = self.next()
                    self.assertEqual((data["action"], data["kind"]), ("continue", kind), data)
                    self.assertIn("health", data)
                    self.assertEqual(unprintable(data["health"]), [], repr(data["health"]))
                    self.assertNotIn("\n", data["health"])
                    self.assertIn("memória baixa", data["health"])
                    self.assertLessEqual(len(data["health"]), 200)
                    out = self.command(self.p, "next").stdout
                    self.assertEqual(unprintable(out), [], repr(out))
                    self.assertNotRegex(out, r"(?m)^Pare|^Continue com SPEC-0002")

    def test_a_broken_command_does_not_stop_the_work(self):
        """SPEC-0137:UT-07 — outro código, comando inexistente ou morto: a resposta de antes, com aviso no stderr."""
        self.started()
        before = self.command(self.p, "next", "--json")
        for command in ("echo ruim; exit 3", "exit 4", "exit 124", "exit 255", "comando-que-nao-existe", "kill -9 $$", "kill -1 $$"):
            with self.subTest(command):
                self.setup(health_command=command)
                out = self.command(self.p, "next", "--json")
                self.assertEqual((out.returncode, out.stdout), (0, before.stdout), seen(out))
                self.assertIn("health_command", out.stderr)
                self.assertEqual(unprintable(out.stderr), [])
        self.assertEqual(self.log(), [])

    def test_critical_without_a_reason_is_a_broken_command(self):
        """SPEC-0137:UT-07 — saída 2 sem o motivo no stdout (caminho errado, erro de argumento) segue normal, com aviso; com o
        motivo, espera."""
        self.started()
        before = self.command(self.p, "next", "--json")
        for command in ("exit 2", "echo 'usage: machine.py' >&2; exit 2", "printf ' \\n\\t\\n'; exit 2",
                        f"python3 {self.tmp}/nao-existe/machine.py check"):
            with self.subTest(command):
                self.setup(health_command=command)
                out = self.command(self.p, "next", "--json")
                self.assertEqual((out.returncode, out.stdout), (0, before.stdout), seen(out))
                self.assertIn("health_command", out.stderr)
        self.assertEqual(self.log(), [], "o que não é parada não vai para o registro")
        self.setup(health_command="echo detalhe >&2; echo disco cheio; exit 2")
        data = self.next()
        self.assertEqual(data["kind"], "wait")
        self.assertIn("disco cheio", data["health"])

    def test_a_slow_command_is_ended_with_its_children(self):
        """SPEC-0137:UT-07 — passou de 5 s: a resposta de antes com aviso, e nem o filho que ignora o SIGTERM sobra. Um de 1 s vale."""
        self.started()
        before = self.command(self.p, "next", "--json")
        self.setup(health_command="sleep 1; echo memória; exit 1")
        self.assertEqual(self.next().get("parallel"), 1)
        stubborn = f"sh -c 'trap \"\" TERM; echo x > {self.notes}/child.$$; while :; do sleep 1; done' & wait; exit 2"
        self.setup(health_command=stubborn)
        start = time.monotonic()
        out = self.command(self.p, "next", "--json")
        spent = time.monotonic() - start
        self.assertEqual((out.returncode, out.stdout), (0, before.stdout), seen(out))
        self.assertIn("health_command", out.stderr)
        self.assertTrue(list(self.notes.glob("child.*")), "preparo do teste: o filho começou")
        self.assertTrue(4.5 < spent < 9.5, f"levou {spent:.1f} s; são 5 s e o encerramento")
        self.assert_nothing_left("o comando demorado")

    def test_an_endless_output_has_a_limit(self):
        """SPEC-0137:UT-07 — comando que escreve sem parar, no stdout ou no stderr: segue normal com aviso e com a memória limitada."""
        self.real_mandate()
        for command in ("yes", "yes >&2"):
            with self.subTest(command):
                self.setup(health_command=command)
                out = self.capped("mandate", "next", "--json")
                self.assertEqual((out.returncode, json.loads(out.stdout)["kind"]), (0, "spec"), seen(out))
                self.assertNotIn("health", json.loads(out.stdout))
                self.assertIn("health_command", out.stderr)
                self.assert_nothing_left(command)

    def test_the_output_is_read_up_to_64_kb(self):
        """SPEC-0137:UT-07 — até 64 KB no stdout a saída 2 vale; um byte a mais é conferência quebrada; o stderr não conta."""
        self.started()
        for size, kind in ((65536, "wait"), (65537, "spec"), (300000, "spec")):
            with self.subTest(size=size):
                self.setup(health_command=f"head -c {size} /dev/zero | tr '\\0' x; exit 2")
                out = self.command(self.p, "next", "--json")
                self.assertEqual(json.loads(out.stdout)["kind"], kind, seen(out)[:2000])
                self.assertEqual("health_command" in out.stderr, kind == "spec")
        self.setup(health_command="head -c 300000 /dev/zero | tr '\\0' x >&2; echo disco cheio; exit 2")
        self.assertEqual(self.next().get("health"), "disco cheio")

    def test_a_child_that_holds_the_output(self):
        """SPEC-0137:UT-06 — a resposta é a do processo principal: um filho com o stdout aberto não a atrasa, não a muda e não sobra."""
        self.started()
        for code, kind in ((2, "wait"), (1, "spec")):
            with self.subTest(code=code):
                self.setup(health_command=f"sleep 9 & echo motivo; exit {code}")
                start = time.monotonic()
                data = self.next()
                self.assertLess(time.monotonic() - start, 4, "esperou o filho")
                self.assertEqual((data["kind"], data.get("health")), (kind, "motivo"), data)
                self.assert_nothing_left()

    def test_a_child_left_in_the_background(self):
        """SPEC-0137:UT-06 — (guarda) o filho que não segura a saída também não sobra depois da resposta."""
        self.started()
        self.setup(health_command="sleep 60 > /dev/null 2>&1 & echo motivo; exit 2")
        self.assertEqual(self.next()["kind"], "wait")
        self.assert_nothing_left()

    def test_the_log_is_shared_by_the_worktrees(self):
        """SPEC-0137:UT-06 — a espera vista em outra worktree vai para o mesmo registro, fora da árvore, uma linha JSON com hora,
        mandato e motivo."""
        self.with_health(2)
        self.started()
        self.commit()
        other = self.worktree(self.p, "entrega")
        self.clock = NOW + HOUR
        self.assertEqual(self.next(other)["kind"], "wait")
        (entry,) = self.assert_entries(1)
        self.assertEqual(sg.parse_instant(entry["at"]), NOW + HOUR)
        self.assertIn("memória livre em 100 MB", entry["reason"])
        for p in (self.p, other):
            self.assertEqual(git(p.root, "status", "--porcelain"), "", "o registro não suja a árvore")
            self.assertIn("memória livre em 100 MB", self.stops(p))

    def test_a_log_that_cannot_be_written(self):
        """SPEC-0137:UT-06 — sem conseguir gravar o registro, avisa e responde do mesmo jeito."""
        self.started()
        self.with_health(2)
        folder = self.p.root / ".git/sdd"
        for label, prepare in (("o registro é uma pasta", lambda: self.log_path().mkdir(parents=True)),
                               ("a pasta é um arquivo", lambda: (shutil.rmtree(folder), folder.write_text("x", encoding="utf-8")))):
            with self.subTest(label):
                prepare()
                out = self.command(self.p, "next", "--json")
                self.assertEqual((out.returncode, json.loads(out.stdout)["kind"]), (0, "wait"), seen(out))
                self.assertTrue(out.stderr.strip(), "avisa")


# ---------------------------------------------------------------- UT-08 a UT-10: chamar o agente de novo

class SuperviseTest(MachineTest):
    def test_it_calls_again_after_a_growing_wait(self):
        """SPEC-0137:UT-08 — o agente cai cinco vezes: esperas de 1, 5, 15 e 15 minutos, com um inibidor só, do começo ao fim."""
        self.started()
        self.agent("exit 1")
        self.during[1] = self.assert_started
        out = self.assert_supervised(5, 5)
        self.assertEqual({calls: seconds for calls, seconds in self.waited.items() if seconds}, {1: 60, 2: 300, 3: 900, 4: 900}, seen(out))
        self.assertEqual(len(self.starts()), 1, "um inibidor só")

    def test_the_inhibitor_covers_the_agent(self):
        """SPEC-0137:UT-08 — o inibidor está ligado em todas as chamadas do agente."""
        self.started()
        self.agent(f"{self.inhibitors('kill -0', f'&& echo x >> {self.notes}/covered')}exit 1")
        self.assert_supervised(5, 5)
        covered = self.notes / "covered"
        self.assertEqual(len(covered.read_text(encoding="utf-8").splitlines()) if covered.exists() else 0, 5)

    def test_without_the_inhibitor_the_work_goes_on(self):
        """SPEC-0137:UT-08 — sistema sem adaptador, programa ausente ou recusado: avisa e chama o agente do mesmo jeito."""
        self.started()
        self.settle = None  # a recusa chega a tempo
        for label, system, prepare in (
                ("sem adaptador", "Plan9", lambda: None),
                ("recusado", "Linux", lambda: self.program("systemd-inhibit", "echo 'Access denied' >&2\nexit 1\n")),
                ("ausente", "Linux", lambda: (self.bin / "systemd-inhibit").unlink())):
            with self.subTest(label):
                (self.notes / "calls").unlink(missing_ok=True)
                self.clock = NOW
                prepare()
                self.agent("exit 1")
                out = self.assert_supervised(5, 5, label, system=system)
                self.assertRegex(out.stdout + out.stderr, r"(?i)suspens|suspend|inibidor|keep-awake")

    def test_nothing_is_added_to_the_command(self):
        """SPEC-0137:UT-08 — o comando roda como a pessoa escreveu, aspas e tudo, sem opção a mais."""
        self.started()
        command = self.agent("exit 1")
        self.setup(agent_command=f"{command} --modo 'dois nomes' \"$((1+1))\"")
        self.assert_supervised(5, 5)
        self.assertEqual(list(self.starts("agent").values()), [["--modo", "dois nomes", "2"]] * 5)

    def test_five_calls_without_progress(self):
        """SPEC-0137:UT-09 — conta também o agente que sai com 0; mudança sem commit, tag e branch remota não são progresso."""
        bodies = {
            "sai com 0": "exit 0",
            "muda sem commit": "echo $n > solto.txt; git add solto.txt",
            "cria tag": "git tag t$n",
            "cria branch numa ponta que já existe": "git branch b$n",
            "atualiza a branch remota": "git update-ref refs/remotes/origin/x $(git commit-tree -m x$n HEAD^{tree})",
        }
        for label, body in bodies.items():
            with self.subTest(label):
                self.p, self.clock = self.project(), NOW
                (self.notes / "calls").unlink(missing_ok=True)
                self.started()
                self.agent(body)
                out = self.assert_supervised(5, 5, label)
                self.assertTrue((out.stdout + out.stderr).strip(), "diz por que parou")
                self.assertTrue(self.log(), "a parada fica no registro")

    def test_a_commit_restarts_the_count(self):
        """SPEC-0137:UT-09 — um commit na terceira chamada zera a contagem: esperas de 1, 1, 5, 15 e 15 minutos, e para
        depois de cinco chamadas seguidas sem commit."""
        self.started()
        self.commit()
        other = self.worktree(self.p, "entrega")
        for label, where in (("nesta worktree", self.p.root), ("em outra worktree", other.root)):
            with self.subTest(label):
                (self.notes / "calls").unlink(missing_ok=True)
                self.waited.clear()
                self.clock = NOW
                self.agent(f"[ $n = 3 ] && git -C {shlex.quote(str(where))} commit -q --allow-empty -m passo\nexit 1")
                self.assert_supervised(5, 8, label)
                self.assertEqual({calls: seconds for calls, seconds in self.waited.items() if seconds},
                                 {1: 60, 2: 300, 3: 60, 4: 60, 5: 300, 6: 900, 7: 900})

    def test_a_wait_does_not_count(self):
        """SPEC-0137:UT-09 — com `kind: wait`, espera 5 minutos sem chamar o agente, e a chamada que não houve não conta."""
        self.started()
        self.agent("exit 1", health_command=self.health_command)
        self.health(2)

        def recover():
            if self.clock >= NOW + 10 * MINUTE:
                self.health(0)

        self.on_wait = recover
        self.during[2] = lambda: (self.health(2), setattr(self, "on_wait", lambda: self.waited[2] >= 900 and self.health(0)))
        out = self.assert_supervised(5, 5)
        self.assertEqual(self.waited[0], 600, f"duas esperas de 5 minutos antes da primeira chamada{seen(out)}")
        self.assertEqual(self.waited[2], 900, f"os 5 minutos da segunda queda e duas esperas de 5{seen(out)}")

    def test_an_ended_mandate_makes_no_call(self):
        """SPEC-0137:UT-10 — encerrado, vencido ou sem o que fazer: exit 0, com o motivo, sem chamar o agente."""
        cases = {"encerrado": (self.stop_mandate, r"(?i)encerrado"), "vencido": (lambda: setattr(self, "clock", UNTIL), r"(?i)venc"),
                 "sem trabalho": (lambda: self.impede(FIRST), r"(?i)nenhuma spec")}
        for label, (end, reason) in cases.items():
            with self.subTest(label):
                self.p, self.clock = self.project(), NOW
                self.started()
                self.agent("exit 1")
                end()
                out = self.assert_supervised(0, 0, label)
                self.assertRegex(out.stdout + out.stderr, reason)

    def test_the_mandate_ends_between_two_calls(self):
        """SPEC-0137:UT-10 — encerrado ou vencido durante a espera: sai com 0 sem nova chamada, mesmo que já exista outro mandato."""
        def another():
            self.stop_mandate()
            self.started()
            self.assertTrue((self.p.root / "docs/mandates/MAND-0002.md").exists())

        for label, end in (("encerrado", self.stop_mandate), ("vencido", lambda: setattr(self, "clock", UNTIL)),
                           ("outro no lugar", another)):
            with self.subTest(label):
                self.p, self.clock = self.project(), NOW
                (self.notes / "calls").unlink(missing_ok=True)
                self.started()
                self.agent("exit 1")
                self.during = {2: end}
                self.assert_supervised(0, 2, label)

    def test_the_mandate_ended_in_another_worktree(self):
        """SPEC-0137:UT-10 — (guarda) a cópia daqui ainda diz ativo, a outra diz encerrado: sai com 0 sem nova chamada."""
        self.started()
        self.agent("exit 1")
        self.commit()
        other, active = self.worktree(self.p, "entrega"), self.text()

        def stop_there():
            self.stop_mandate()
            (self.p.root / "docs/mandates/MAND-0001.md").write_text(active, encoding="utf-8")

        self.during = {2: stop_there}
        self.assert_supervised(0, 2)
        self.assertIn("status: stopped", self.text(other), "preparo do teste")

    def test_the_mandate_ends_with_the_agent_working(self):
        """SPEC-0137:UT-10 — o inibidor é solto na hora, com um aviso e uma linha no registro, e o agente continua até acabar."""
        self.started()
        self.step = 0.1
        self.agent(f"{self.until_logged()}sleep 0.5\n{self.inhibitors('kill -0', f'&& echo x > {self.notes}/still')}"
                   f"echo x > {self.notes}/finished")
        self.on_read = lambda: self.calls() and setattr(self, "clock", max(self.clock, UNTIL + SECOND))
        out = self.assert_supervised(0, 1)
        self.assertEqual(self.noted("finished"), "x\n", "o agente foi interrompido")
        first = self.noted("log.1").splitlines()
        self.assertEqual(len(first), 1, f"uma linha no registro, com o agente ainda rodando{seen(out)}")
        self.assertTrue(self.noted("tela.1").strip(), "um aviso, com o agente ainda rodando")
        self.assertEqual(self.noted("still"), "", "o inibidor continuou ligado")
        event = json.loads(first[0])["event"]
        self.assertEqual([entry["event"] for entry in self.assert_entries()].count(event), 1, "uma vez só")

    def inhibitors(self, command: str, then="") -> str:
        """Trecho de sh: espera o inibidor falso começar, com um limite, e roda o comando com o PID de cada um."""
        return (f"i=0; while [ $i -lt 50 ]; do set -- {self.notes}/inhibitor.*[0-9]; [ -f \"$1\" ] && break; sleep 0.1; i=$((i+1)); done\n"
                f"for f in \"$@\"; do {command} ${{f##*.}} {then}; done\n")

    def usual_step(self):
        """Depois da primeira chamada, os passos voltam a ter um minuto: a espera aqui só anda o relógio do teste."""
        machine.STEP_SECONDS = 60

    def assert_told_once(self, out, words: str):
        """O aviso e a linha do registro saíram com o agente ainda na primeira chamada, e uma vez só."""
        self.assertIn(words, self.noted("log.1"), f"o registro, antes de o agente terminar{seen(out)}")
        self.assertIn(words, self.noted("tela.1"), f"o aviso, antes de o agente terminar{seen(out)}")
        self.assertEqual("\n".join(self.log()).count(words), 1, self.log())
        self.assertEqual(out.stderr.count(words), 1, out.stderr)

    def test_a_refused_inhibitor_is_told_at_once(self):
        """SPEC-0137:UT-08 — o sistema recusa o inibidor: aviso e registro antes de o agente terminar, uma vez em cinco chamadas."""
        self.started()
        self.step = 0.1
        self.program("systemd-inhibit", "echo 'Access denied' >&2\nexit 1\n")
        self.agent(f"[ $n = 1 ] || exit 1\n{self.until_logged()}exit 1")
        self.during[1] = self.usual_step
        self.assert_told_once(self.assert_supervised(5, 5), "Access denied")

    def test_the_refusal_is_known_before_the_first_call(self):
        """SPEC-0137:UT-08 — (guarda) o sistema leva um instante para recusar: a primeira chamada já encontra o aviso e o registro."""
        self.started()
        self.settle = None
        self.program("systemd-inhibit", "sleep 0.2; echo 'Access denied' >&2\nexit 1\n")
        self.agent(f"[ $n = 1 ] || exit 1\n{self.until_logged(tenths=0)}exit 1")
        self.assert_told_once(self.assert_supervised(5, 5), "Access denied")

    def test_an_inhibitor_that_falls_is_told_at_once(self):
        """SPEC-0137:UT-08 — o inibidor cai com o agente rodando: aviso e registro antes de ele terminar, uma vez."""
        self.started()
        self.step = 0.1
        self.agent(f"[ $n = 1 ] || exit 1\n{self.inhibitors('kill -9')}{self.until_logged()}exit 1")
        self.during[1] = self.usual_step
        self.assert_told_once(self.assert_supervised(5, 5), "systemd-inhibit")

    def test_the_command_is_read_once(self):
        """SPEC-0137:UT-08 — (guarda) o agente que troca o `agent_command` não muda o que roda na próxima chamada."""
        self.started()
        self.agent(f"echo 'agent_command: \"echo x > {self.notes}/trocado\"' > docs/specs/sdd-config.yml; exit 1")
        self.assert_supervised(5, 5)
        self.assertEqual(self.noted("trocado"), "")

    def test_the_input_of_the_person_is_not_shared(self):
        """SPEC-0137:UT-08 — (guarda) nem o agente nem o `health_command` leem a entrada de quem chamou."""
        self.started()
        self.agent(f"cat >> {self.notes}/agente.entrada; exit 1", health_command=f"cat >> {self.notes}/health.entrada")
        typed = self.tmp / "digitado"
        typed.write_text("SEGREDO\n" * 50, encoding="utf-8")
        saved = os.dup(0)
        try:
            with typed.open("rb") as file:
                os.dup2(file.fileno(), 0)
            self.assert_supervised(5, 5)
        finally:
            os.dup2(saved, 0)
            os.close(saved)
        for name in ("agente.entrada", "health.entrada"):
            self.assertTrue((self.notes / name).exists(), "preparo do teste")
            self.assertEqual(self.noted(name), "", name)

    def test_the_children_of_the_agent_end_before_the_next_call(self):
        """SPEC-0137:UT-08 — (guarda) o que o agente deixou rodando no grupo dele acaba antes da próxima chamada."""
        self.started()
        self.agent(f"for pid in $(cat {self.notes}/kids); do kill -0 $pid && echo x > {self.notes}/together; done\n"
                   f"sleep 60 & echo $! >> {self.notes}/kids; exit 1")
        (self.notes / "kids").touch()
        self.assert_supervised(5, 5)
        self.assertEqual((len(self.noted("kids").split()), self.noted("together")), (5, ""))

    def test_a_git_failure_is_not_progress(self):
        """SPEC-0137:UT-09 — com o git falhando ao ler as branches, vale a leitura anterior: nem a falha nem a volta contam como commit,
        e o commit feito nesse meio aparece depois."""
        real, broken = os.readlink(self.bin / "git"), self.notes / "git.broken"
        (self.bin / "git").unlink()
        self.program("git", f'[ -f {broken} ] && case "$*" in *for-each-ref*) echo erro >&2; exit 128;; esac\nexec {real} "$@"\n')
        body = f"[ $n = 2 ] && touch {broken}{{}}\n[ $n = 3 ] && rm {broken}\nexit 1"
        for label, extra, calls in (("sem commit", "", 5), ("com commit", " && git commit -q --allow-empty -m passo", 8)):
            with self.subTest(label):
                self.p, self.clock = self.project(), NOW
                (self.notes / "calls").unlink(missing_ok=True)
                self.started()
                self.agent(body.format(extra))
                self.assert_supervised(5, calls, label)

    def test_a_lock_that_cannot_be_created(self):
        """SPEC-0137:UT-12 — sem conseguir criar a trava, sai com 2 e o motivo, sem chamar o agente nem ligar o inibidor."""
        def a_file():
            (self.p.root / ".git/sdd").write_text("x", encoding="utf-8")

        def read_only():
            folder = self.p.root / ".git/sdd"
            folder.mkdir()
            self.deny(folder, 0o500)

        for label, prepare in (("a pasta é um arquivo", a_file), ("a pasta só pode ser lida", read_only)):
            with self.subTest(label):
                if prepare is read_only and AS_ROOT:
                    self.skipTest("o root grava em qualquer pasta")
                self.p, self.clock = self.project(), NOW
                self.started()
                self.agent("exit 1")
                prepare()
                out = self.supervise()
                self.assertEqual((out.returncode, self.calls()), (2, 0), seen(out))
                self.assertTrue(out.stderr.strip(), "diz o motivo")
        self.assertEqual(self.starts(), {})

    def test_without_the_guard_it_does_not_start(self):
        """SPEC-0137:UT-12 — (guarda) sem o vigia, que segura as travas, ninguém encerraria o agente: sai com 2 e o motivo."""
        self.started()
        self.agent("exit 1")
        real = subprocess.Popen

        def popen(command, *args, **options):
            if options.get("pass_fds"):  # só o vigia recebe as travas
                raise BlockingIOError("sem processos livres")
            return real(command, *args, **options)

        with mock.patch.object(subprocess, "Popen", popen):
            out = self.assert_supervised(2, 0)
        self.assertTrue(out.stderr.strip(), "diz o motivo")
        self.assertEqual(self.starts(), {})

    def test_the_agent_does_not_hold_the_lock(self):
        """SPEC-0137:UT-10 — (guarda) um programa que o agente soltou numa sessão própria não impede o próximo `supervise`."""
        self.started()
        self.agent(f"[ $n = 1 ] || exit 1\npython3 -c 'import os, time; os.setsid(); open(\"{self.notes}/solto\", \"w\").close(); time.sleep(60)' &\n"
                   f"while [ ! -f {self.notes}/solto ]; do sleep 0.05; done; exit 1")
        self.assertEqual((self.supervise().returncode, self.calls()), (5, 5))
        self.assertTrue(self.leftovers(), "preparo do teste: o programa solto continua")
        self.assertEqual((self.supervise().returncode, self.calls()), (5, 10))

    def test_the_deadline_does_not_kill_the_agent(self):
        """SPEC-0137:UT-10 — o prazo passa com o agente trabalhando: ele termina o que faz, e não é chamado de novo."""
        self.started()
        self.step = 0.1
        self.agent(f"sleep 0.6; echo x > {self.notes}/finished")
        self.on_read = lambda: self.calls() and setattr(self, "clock", max(self.clock, UNTIL + SECOND))
        self.on_wait = self.on_read
        self.assert_supervised(0, 1)
        self.assertTrue((self.notes / "finished").exists(), "o agente foi interrompido pelo prazo")

    def test_an_error_in_next_ends_it(self):
        """SPEC-0137:UT-10 — se o `mandate next` falha no meio, sai com 2 e uma mensagem, sem nova chamada."""
        self.started()
        self.agent("printf '\\377\\376 estragado' > docs/specs/sdd-config.yml; exit 1")
        out = self.assert_supervised(2, 1)
        self.assertTrue(out.stderr.strip(), "diz o motivo")
        self.assert_entries()
        self.assertNotRegex("\n".join(self.log()), r"codec|decode|position|0xff", "do erro, só o tipo vai para o registro")

    def test_a_mandate_that_does_not_exist(self):
        """SPEC-0137:UT-10 — o `supervise` de um mandato que não existe sai com 2 e não chama o agente, com outro ativo ou sem nenhum."""
        self.agent("exit 1")
        for prepare in (lambda: None, self.started):
            prepare()
            out = self.supervise("MAND-0009")
            self.assertEqual((out.returncode, self.calls()), (2, 0), seen(out))
            self.assertIn("MAND-0009", out.stderr)
        self.assertEqual(self.starts(), {})
        self.assert_nothing_left()

    def test_without_the_command(self):
        """SPEC-0137:UT-12 — sem `agent_command`, ou com ele vazio: exit 2 com o nome da chave, sem ligar o inibidor."""
        self.started()
        for label, block in (("sem a chave", ""), ("vazia", 'agent_command: ""\n'), ("só espaço", 'agent_command: "  "\n')):
            with self.subTest(label):
                self.setup(block)
                out = self.supervise()
                self.assertEqual(out.returncode, 2, seen(out))
                self.assertIn("agent_command", out.stderr)
        self.assertEqual((self.starts(), self.pauses), ({}, 0))

    def test_the_log_never_has_the_words_of_the_agent(self):
        """SPEC-0137:UT-09 — o registro tem hora, mandato e motivo; nunca a saída nem o texto do comando do agente."""
        self.started()
        command = self.agent("echo SEGREDO-NA-SAIDA; echo SEGREDO-NO-ERRO >&2; exit 7")
        self.setup(agent_command=f"{command} SEGREDO-NO-COMANDO")
        self.assert_supervised(5, 5)
        self.assert_entries()
        self.assertNotRegex("\n".join(self.log()), r"SEGREDO|agente\.sh")
        self.assertNotRegex(self.stops(), r"SEGREDO|agente\.sh")

    def test_a_log_that_cannot_be_written(self):
        """SPEC-0137:UT-09 — sem conseguir gravar o registro, avisa e segue até o fim."""
        self.started()
        self.log_path().mkdir(parents=True)
        self.agent("exit 1")
        self.assertTrue(self.assert_supervised(5, 5).stderr.strip(), "avisa")

    def test_in_private_mode_the_commits_of_the_specs_count(self):
        """SPEC-0137:UT-09 — no modo privado, o commit no repositório das specs também é progresso."""
        p = PrivateProject(self.tmp / "privado")
        env = mock.patch.dict(os.environ, {**p.e.env, "PATH": str(self.bin), "SPEC_0137_TEST": str(self.tmp)})
        env.start()
        self.addCleanup(env.stop)
        ready(p, p.new("full", "Carrinho"))
        script = self.notes / "agente.sh"
        self.agent()  # só para criar o script; a configuração do modo privado fica no spec_root
        text = script.read_text(encoding="utf-8")
        script.write_text(f"{text}[ $n = 3 ] && git -C {shlex.quote(str(p.e.spec_root))} commit -q --allow-empty -m passo\nexit 1\n",
                          encoding="utf-8")
        (p.e.spec_root / "sdd-config.yml").write_text(f"base_branch: main\nagent_command: {json.dumps(f'sh {script}')}\n",
                                                      encoding="utf-8")
        self.clock = dt.datetime.now(dt.timezone.utc)
        out = self.start(p, until=self.clock + 6 * HOUR)
        self.assertEqual(out.returncode, 0, seen(out))
        self.clock += MINUTE  # a CLI do modo privado roda em outro processo, com a hora de verdade
        self.assert_supervised(5, 8, root=p.e.repo)
        self.assert_entries(path=p.e.spec_root / ".git/sdd/machine.log")
        self.assert_nothing_for_the_team(p)

    def assert_nothing_for_the_team(self, p):
        self.assertEqual(p.e.repo_status(), "", "nada no repositório do time")
        self.assertFalse((p.e.repo / ".git/sdd").exists(), "nem o registro nem a trava na pasta do git dele")

    def test_in_private_mode_the_log_is_with_the_specs(self):
        """SPEC-0137:UT-06 — no modo privado, a espera do `mandate next` vai para o repositório das specs, e o relatório a mostra."""
        p = PrivateProject(self.tmp / "privado")
        ready(p, p.new("full", "Carrinho"))
        self.health(2)
        (p.e.spec_root / "sdd-config.yml").write_text(f"base_branch: main\nhealth_command: {json.dumps(self.health_command)}\n",
                                                      encoding="utf-8")
        out = self.start(p, until=dt.datetime.now(dt.timezone.utc) + HOUR)
        self.assertEqual(out.returncode, 0, seen(out))
        self.assertEqual(self.next(p)["kind"], "wait")
        self.assert_entries(1, p.e.spec_root / ".git/sdd/machine.log")
        self.assertIn("memória livre em 100 MB", self.stops(p))
        self.assert_nothing_for_the_team(p)


# ---------------------------------------------------------------- UT-11: relatório

class ReportTest(MachineTest):
    def setUp(self):
        super().setUp()
        self.setup(health_command=self.health_command)

    def test_without_a_log(self):
        """SPEC-0137:UT-11 — sem registro, ou com ele vazio, o bloco diz "nada", e o relatório continua só lendo."""
        self.started()
        self.assertRegex(self.stops(), r"(?i)^\W*nada\W*$")
        self.assertFalse(self.log_path().parent.exists())
        self.log_path().parent.mkdir()
        self.log_path().touch()
        self.assertRegex(self.stops(), r"(?i)^\W*nada\W*$")

    def test_the_stops_come_in_order(self):
        """SPEC-0137:UT-11 — cada parada com horário e motivo, na ordem; repetições seguidas viram uma, com o primeiro e o último."""
        self.started()
        for minutes, reason in ((0, "disco cheio"), (5, "memória baixa"), (5, "memória baixa"), (5, "memória baixa"), (5, "disco cheio")):
            self.paused(reason, minutes * MINUTE)
        self.assertEqual(len(self.log()), 5, "o registro guarda cada uma")
        lines = [line for line in self.stops().splitlines() if "disco cheio" in line or "memória baixa" in line]
        self.assertEqual([re.findall(r"disco cheio|memória baixa", line) for line in lines],
                         [["disco cheio"], ["memória baixa"], ["disco cheio"]], self.stops())
        self.assertEqual([instants(line) for line in lines],
                         [{NOW}, {NOW + 5 * MINUTE, NOW + 15 * MINUTE}, {NOW + 20 * MINUTE}], self.stops())

    def test_a_reason_that_changes_only_in_the_numbers(self):
        """SPEC-0137:UT-11 — repetições seguidas que só mudam nos números viram uma, com o primeiro e o último horário e o último motivo."""
        self.started()
        for amount in (110, 100, 95, 8):
            self.paused(f"memória livre em {amount} MB, limite 1024 MB", 5 * MINUTE)
        self.paused("disco livre em 8 MB, limite 1024 MB", 5 * MINUTE)
        lines = [line for line in self.stops().splitlines() if "limite" in line]
        self.assertEqual(len(lines), 2, self.stops())
        self.assertIn("memória livre em 8 MB", lines[0])
        self.assertNotRegex(lines[0], r"\b(?:110|100|95) MB")
        self.assertEqual([instants(line) for line in lines], [{NOW + 5 * MINUTE, NOW + 20 * MINUTE}, {NOW + 25 * MINUTE}])

    def test_a_cut_line_does_not_take_the_next_one(self):
        """SPEC-0137:UT-11 — (guarda) a última gravação parou no meio: a próxima parada continua legível."""
        self.started()
        self.paused("antes")
        with self.log_path().open("ab") as file:
            file.write(b'{"at": "2026-03-10T12:0')
        self.paused("depois", MINUTE)
        self.assertRegex(self.stops(), r"(?s)antes.*depois")
        self.assertRegex(self.stops(), r"\b1 linha\b")

    def test_an_old_mandate_with_the_same_number(self):
        """SPEC-0137:UT-11 — (guarda) o número pode ser reusado: as paradas de antes deste mandato não são dele."""
        path = self.started()
        self.paused("motivo antigo")
        path.unlink()
        self.clock += HOUR
        self.assertEqual(self.started(), path, "preparo do teste: o mesmo número")
        self.assertRegex(self.stops(), r"(?i)^\W*nada\W*$")

    def test_a_log_that_is_not_a_common_file(self):
        """SPEC-0137:UT-11 — um pipe ou um dispositivo no lugar do registro não trava o relatório nem enche a memória."""
        self.setup()
        self.real_mandate()
        self.log_path().parent.mkdir()
        for label, prepare in (("pipe", lambda: os.mkfifo(self.log_path())), ("dispositivo", lambda: os.symlink("/dev/zero", self.log_path()))):
            with self.subTest(label):
                self.log_path().unlink(missing_ok=True)
                prepare()
                out = self.capped("mandate", "report", seconds=10)
                self.assertEqual(out.returncode, 0, seen(out))
                self.assertRegex(out.stdout, UNREADABLE)

    def test_a_log_that_is_a_broken_link(self):
        """SPEC-0137:UT-11 — link quebrado no lugar do registro: "não pôde ser lido", e nunca "nada"."""
        self.started()
        self.log_path().parent.mkdir()
        self.log_path().symlink_to(self.tmp / "sumiu/machine.log")
        self.assertRegex(self.stops(), r"não pôde ser lido")

    def test_falls_with_different_codes_stay_apart(self):
        """SPEC-0137:UT-11 — o código e o sinal separam as quedas; a espera diferente não separa as do mesmo código."""
        self.started()
        self.agent("case $n in 1|2|4) exit 1;; 3) git commit -q --allow-empty -m passo; exit 127;; 5|8) exit 0;;\n"
                   "  6) kill -9 $$;; 7) kill -15 $$;; esac")
        self.assert_supervised(5, 8)
        falls = [line for line in self.stops().splitlines() if "sem commit" not in line]
        ends = ("1", "127", "1", "0", "(?:9|137)", "(?:15|143)", "0")
        self.assertEqual(len(falls), len(ends), self.stops())
        for line, end in zip(falls, ends):
            self.assertRegex(line, rf"(?:código|sinal) {end}\b")
        self.assertEqual([len(instants(line)) for line in falls], [2] + [1] * 6, "só as duas primeiras são a mesma queda")

    def test_only_the_end_of_a_big_log_is_read(self):
        """SPEC-0137:UT-11 — do registro, só o último 1 MB, e o bloco diz que cortou; um pequeno sai inteiro, sem essa frase."""
        cut = r"(?i)\b1 MB\b|\bcort"
        self.started()
        self.paused("a mais antiga")
        self.paused("a do meio")
        self.assertNotRegex(self.stops(), cut)
        old, middle = self.log_path().read_bytes().splitlines(keepends=True)
        self.log_path().write_bytes(old + middle * (1100 * 1024 // len(middle)))
        self.paused("a mais nova", MINUTE)
        block = self.stops()
        self.assertRegex(block, cut)
        self.assertRegex(block, r"(?s)a do meio.*a mais nova")
        self.assertNotIn("a mais antiga", block)

    def test_what_the_supervise_wrote(self):
        """SPEC-0137:UT-11 — a queda do agente e a parada sem progresso aparecem, com o horário da primeira e da última."""
        self.started()
        self.agent("exit 1")
        self.assert_supervised(5, 5)
        found = instants(self.stops())
        self.assertIn(self.clock, found, self.stops())
        self.assertIn(NOW, found, self.stops())

    def test_only_this_mandate(self):
        """SPEC-0137:UT-11 — cada relatório mostra só as paradas do mandato dele."""
        self.started()
        self.paused("motivo do primeiro")
        self.stop_mandate()
        self.started()
        self.assertRegex(self.stops(), r"(?i)^\W*nada\W*$")
        self.paused("motivo do segundo", MINUTE)
        self.assertIn("motivo do segundo", self.stops())
        self.assertNotIn("motivo do primeiro", self.stops())
        first = self.stops(None, "MAND-0001")
        self.assertIn("motivo do primeiro", first)
        self.assertNotIn("motivo do segundo", first)

    def test_damaged_lines_are_skipped_and_counted(self):
        """SPEC-0137:UT-11 — linha que não dá para ler é ignorada e contada; as boas continuam."""
        self.started()
        self.paused("antes")
        good = self.log_path().read_bytes()
        bad = [b"isto nao e JSON", b"\xff\xfe\x00", good.strip()[:-5], b"[]", b"42", b"null", b"{}"]
        self.log_path().write_bytes(good + b"\n".join(bad) + b"\n")
        self.paused("depois", MINUTE)
        block = self.stops()
        self.assertRegex(block, r"(?s)antes.*depois")
        self.assertRegex(block, rf"(?i)\b{len(bad)} linhas?\b", "diz quantas não deu para ler")

    def test_a_line_with_the_wrong_values(self):
        """SPEC-0137:UT-11 — uma linha com o tipo errado em qualquer campo não derruba o relatório nem esconde as outras."""
        self.started()
        self.paused("a primeira")
        good = json.loads(self.log()[0])
        for key in good:
            for value in (None, [], {}, 7, "", "x\n## 1. Precisa de você\n- SPEC-0099", "2026-99-99T00:00:00Z"):
                with self.subTest(key=key, value=value):
                    self.log_path().write_text(f"{json.dumps(good)}\n{json.dumps({**good, key: value})}\n", encoding="utf-8")
                    self.assertIn("a primeira", self.stops())
                    self.assertNotRegex(self.report(), r"(?m)^- SPEC-0099")

    def test_the_reason_never_looks_like_the_report(self):
        """SPEC-0137:UT-11 — o motivo não abre bloco, item nem controle do terminal, nem some com o que vem depois."""
        self.started()
        for text in ("x\n## 1. Precisa de você\n- SPEC-0099 espera o H1", "x\x1b[2K\x1b[1A\r- SPEC-0099", "x <!-- e o resto some"):
            with self.subTest(text):
                self.log_path().unlink(missing_ok=True)
                self.paused(text)
                text = self.report()
                self.assertEqual(unprintable(text), [])
                self.assertNotRegex(text, r"(?m)^- SPEC-0099|<!--")
                self.stops()

    def test_a_log_that_cannot_be_read(self):
        """SPEC-0137:UT-11 — se o registro é uma pasta, o resto do relatório sai do mesmo jeito."""
        self.started()
        self.log_path().mkdir(parents=True)
        self.stops()


# ---------------------------------------------------------------- UT-12: configuração

class ConfigTest(MachineTest):
    def test_invalid_limits_are_refused(self):
        """SPEC-0137:UT-12 — o `validate` recusa chave desconhecida, o que não é inteiro, negativo e porcentagem acima de 100."""
        for label, (block, key) in BAD_MACHINE.items():
            with self.subTest(label):
                self.setup(block)
                errors = [line for line in self.errors() if key in line and "sdd-config" in line]
                self.assertTrue(errors, f"nenhum erro cita {key}: {self.errors()}")
                self.assertEqual(self.p.run("validate").returncode, 1)

    def test_a_command_that_is_not_a_command(self):
        """SPEC-0137:UT-12 — `true`, `false` ou número no lugar do comando é quem quis ligar ou desligar: o `validate` recusa."""
        for key in ("health_command", "agent_command"):
            for value in ("true", "false", "0", "1", "30"):
                with self.subTest(key, value=value):
                    self.setup(f"{key}: {value}\n")
                    self.assertTrue([line for line in self.errors() if key in line], self.errors())

    def test_the_reference_explains_the_quotes(self):
        """SPEC-0137:UT-12 — `references/machine.md` recomenda aspas em volta do comando e avisa para não usar `2>&1`."""
        text = (SKILL / "references/machine.md").read_text(encoding="utf-8")
        self.assertRegex(text, r"(?i)\bquot(?:e|es|ed|ing)\b")
        self.assertIn("2>&1", text)

    def test_the_reference_tells_the_accepted_limits(self):
        """SPEC-0137:UT-12 — dois projetos no mesmo repositório dividem a trava e o registro; filho solto do `health_command`, em sessão
        própria, que escreve sem parar faz a resposta contar como conferência quebrada."""
        lines = (SKILL / "references/machine.md").read_text(encoding="utf-8").splitlines()
        for words in ((r"\bprojects\b", r"\brepositor", r"\block", r"\blog\b"),
                      (r"`health_command`", r"\bsession\b", r"\b(?:writ|output|stdout)", r"\bbroken\b")):
            self.assertTrue([line for line in lines if all(re.search(word, line, re.IGNORECASE) for word in words)], words)

    def test_valid_limits_are_accepted(self):
        """SPEC-0137:UT-12 — (guarda) o bloco inteiro, pela metade, desligado e nas bordas não é erro."""
        for label, block in (("sem o bloco", ""), ("inteiro", LIMITS), ("pela metade", "machine:\n  max_swap_pct: 80\n"), ("desligado", OFF),
                             ("bordas", "machine:\n  max_swap_pct: 100\n  min_battery_pct: 100\n"),
                             ("com os comandos", 'health_command: "sh confere.sh"\nagent_command: "agente --modo x"\n' + LIMITS)):
            with self.subTest(label):
                self.setup(block)
                self.assertEqual(self.errors(), [])


# ---------------------------------------------------------------- IT-01 e IT-02: processos de verdade

@unittest.skipUnless(Path("/proc/self/environ").exists(), "acha os processos que sobram pelo /proc")
class ProcessTest(MachineTest):
    def bystander(self) -> int:
        """Outro inibidor, com o mesmo nome, que não é do `machine.py`: ninguém pode encerrá-lo."""
        folder = self.tmp / "alheio"
        folder.mkdir()
        path = folder / "systemd-inhibit"
        path.write_text("#!/bin/sh\nsleep 120\n:\n", encoding="utf-8")
        path.chmod(0o755)
        env = {name: value for name, value in os.environ.items() if name != "SPEC_0137_TEST"}
        other = subprocess.Popen([str(path)], env=env, start_new_session=True)
        self.addCleanup(other.wait)
        self.addCleanup(lambda: os.killpg(other.pid, signal.SIGKILL))  # o grupo é só dele e do sleep dele
        return other.pid

    def test_a_short_deadline(self):
        """SPEC-0137:IT-01 — o inibidor começa, vive até o prazo e é encerrado; o de outra pessoa continua."""
        other = self.bystander()
        until = dt.datetime.now(dt.timezone.utc) + 3 * SECOND
        running = self.spawn("keep-awake", "--until", until.isoformat())
        (pid,) = self.assert_started()
        if dt.datetime.now(dt.timezone.utc) < until - SECOND:
            self.assertFalse(ended(pid), "o inibidor vive até o prazo")
        self.finish(running)
        self.assertEqual(running.returncode, 0)
        self.assertGreaterEqual(dt.datetime.now(dt.timezone.utc), until)
        self.assert_nothing_left()
        self.assertFalse(ended(other), "encerrou um processo que não iniciou")

    def test_an_interruption(self):
        """SPEC-0137:IT-01 — interrompido, encerra o inibidor antes de sair; morto à força, o inibidor acaba em poucos segundos."""
        until = (dt.datetime.now(dt.timezone.utc) + HOUR).isoformat()
        for number, (sent, code) in enumerate(((signal.SIGINT, 130), (signal.SIGTERM, 143), (signal.SIGKILL, -9)), start=1):
            with self.subTest(sent.name):
                running = self.spawn("keep-awake", "--until", until)
                self.assert_started(number=number)
                time.sleep(0.3)  # já esperando, e não no começo
                running.send_signal(sent)
                self.finish(running)
                self.assertEqual(running.returncode, code)
                self.assert_nothing_left(sent.name)

    def test_the_agent_falls_and_goes_on_from_where_it_was(self):
        """SPEC-0137:IT-02 — morto no meio, o agente é chamado de novo, na mesma spec e com a mudança sem commit no lugar."""
        self.started(scope=(FIRST, SECOND_SPEC))
        self.p.set(FIRST, status="in-progress")
        self.commit()
        note = shlex.quote(str(self.notes / "visto"))
        self.agent("case $n in\n"
                   "  1) mkdir -p src; echo metade > src/carrinho.py; kill -9 $$;;\n"
                   f"  2) cat src/carrinho.py > {note}; echo inteiro >> src/carrinho.py; git add src; git commit -qm passo;;\n"
                   "esac")
        specs = []
        self.during = {1: lambda: specs.append(self.next()["spec"]), 2: self.stop_mandate}
        self.assert_supervised(0, 2)
        self.assertEqual(specs, [FIRST])
        self.assertEqual((self.notes / "visto").read_text(encoding="utf-8"), "metade\n", "a mudança sem commit foi descartada")
        self.assertEqual(git(self.p.root, "show", "HEAD:src/carrinho.py"), "metade\ninteiro\n")
        self.assertIn(NOW, instants(self.stops()), "a queda está no relatório")

    def test_the_command_is_shown_before_the_first_call(self):
        """SPEC-0137:IT-02 — quem olha a tela vê o comando do agente antes de ele rodar."""
        self.real_mandate()
        command = self.agent(f"cat {self.notes}/*/saida.txt > {self.notes}/tela.tmp; mv {self.notes}/tela.tmp {self.notes}/tela; sleep 60")
        self.spawn("supervise", "--mandate", "MAND-0001", script=True)
        screen = self.notes / "tela"
        self.assertTrue(until_true(screen.exists), "o agente não foi chamado")
        self.assertIn(command, screen.read_text(encoding="utf-8"))

    def test_the_person_interrupts_the_supervise(self):
        """SPEC-0137:IT-02 — interrompido, com o agente rodando ou na espera, encerra só o que iniciou e não chama de novo."""
        other = self.bystander()
        self.real_mandate()
        for label, body in (("agente rodando", "sleep 120 & sleep 120"), ("na espera", "exit 1")):
            for sent, code in ((signal.SIGINT, 130), (signal.SIGTERM, 143)):
                with self.subTest(label, sinal=sent.name):
                    (self.notes / "calls").unlink(missing_ok=True)
                    self.agent(body)
                    running = self.spawn("supervise", "--mandate", "MAND-0001")
                    self.assertTrue(until_true(self.calls), "o agente não foi chamado")
                    if label == "na espera":
                        self.assertTrue(until_true(lambda: "nova chamada" in running.output.read_text(encoding="utf-8")))  # noqa: B023
                    time.sleep(0.1)
                    running.send_signal(sent)
                    self.finish(running)
                    self.assertEqual(running.returncode, code)
                    self.assert_nothing_left(label)
                    self.assertEqual(self.calls(), 1)
        self.assertFalse(ended(other), "encerrou um processo que não iniciou")

    def test_a_signal_while_the_agent_starts(self):
        """SPEC-0137:IT-02 — (guarda) o sinal que chega com o agente nascendo espera: nenhum processo fica sem dono."""
        self.real_mandate()
        self.agent("sleep 120")
        running = self.spawn("supervise", "--mandate", "MAND-0001", prepare="""
real = subprocess.Popen
def popen(command, *args, **options):
    process = real(command, *args, **options)
    if "agente.sh" in repr(command):
        os.kill(os.getpid(), signal.SIGTERM)
    return process
subprocess.Popen = popen
""")
        self.finish(running)
        self.assertEqual(running.returncode, 143)
        self.assert_nothing_left()

    def test_a_second_signal_while_it_cleans(self):
        """SPEC-0137:IT-02 — (guarda) o agente tem um prazo para salvar, e um segundo sinal nesse meio não corta a limpeza."""
        self.real_mandate()
        self.agent(f"trap 'echo x > {self.notes}/saving; sleep 1; echo x > {self.notes}/saved; exit 0' TERM\n"
                   f"echo x > {self.notes}/ready; while :; do sleep 0.1; done")
        running = self.spawn("supervise", "--mandate", "MAND-0001")
        self.assertTrue(until_true((self.notes / "ready").exists), "o agente não foi chamado")
        running.send_signal(signal.SIGTERM)
        self.assertTrue(until_true((self.notes / "saving").exists), "o agente não foi avisado")
        running.send_signal(signal.SIGINT)
        self.finish(running)
        self.assertEqual((running.returncode, self.noted("saved")), (143, "x\n"))
        self.assert_nothing_left()

    def test_killed_by_force(self):
        """SPEC-0137:IT-02 — (guarda) morto com SIGKILL, o `supervise` leva o que estava rodando, mesmo o que ignora o SIGTERM."""
        other, runs = self.project(), []  # os dois casos juntos, cada um no projeto dele
        slow = "echo x > {}; sleep 120"
        ready = [self.notes / "agent.ready", self.notes / "health.ready"]
        self.agent(f"trap '' TERM; {slow.format(ready[0])}")
        self.setup(p=other, agent_command="exit 1", health_command=slow.format(ready[1]))
        for p in (self.p, other):
            self.real_mandate(p)
            runs.append(self.spawn("supervise", "--mandate", "MAND-0001", root=p.root))
        self.assertTrue(until_true(lambda: all(path.exists() for path in ready)), "preparo do teste")
        time.sleep(0.3)  # o grupo já foi anotado
        for running in runs:
            running.kill()
            running.wait()
        self.assert_nothing_left(seconds=20)

    def test_a_guard_that_was_ended_comes_back(self):
        """SPEC-0137:IT-02 — (guarda) alguém encerrou o vigia entre duas chamadas: a próxima tem outro, que leva o agente junto."""
        self.real_mandate()
        self.agent(f"[ $n = 1 ] && exit 1\necho x > {self.notes}/again; sleep 120")
        waiting, go = self.notes / "waiting", self.notes / "go"
        running = self.spawn("supervise", "--mandate", "MAND-0001", prepare=f"""
def wait(seconds):
    open({str(waiting)!r}, "w").close()
    while not os.path.exists({str(go)!r}):
        time.sleep(0.02)
machine.wait = wait
""")
        self.assertTrue(until_true(waiting.exists), "o agente não foi chamado")
        guards = set(self.leftovers()) - {running.pid, *self.assert_started()}  # parado na espera, só o vigia sobra
        self.assertEqual(len(guards), 1, "preparo do teste")
        for pid in guards:
            os.kill(pid, signal.SIGKILL)
        go.touch()
        self.assertTrue(until_true((self.notes / "again").exists), "o agente não foi chamado de novo")
        running.kill()
        running.wait()
        self.assert_nothing_left()

    def refused(self, mandate: str, p, calls=1):
        """Um segundo `supervise` que não entra: sai com 2 e o motivo, sem chamar o agente."""
        second = self.spawn("supervise", "--mandate", mandate, root=p.root)
        until_true(lambda: second.poll() is not None or self.calls() > calls)
        self.assertEqual((second.poll(), self.calls()), (2, calls), "(código de saída, chamadas do agente)")
        self.assertTrue(self.finish(second).strip(), "diz o motivo")

    def test_one_supervise_for_each_mandate(self):
        """SPEC-0137:IT-02 — o segundo do mesmo mandato sai com 2, também de outra worktree; quando o primeiro e o agente dele acabam,
        a trava some."""
        self.real_mandate()
        self.agent("sleep 120")
        self.commit()
        other = self.worktree(self.p, "entrega")
        first = self.spawn("supervise", "--mandate", "MAND-0001")
        self.assertTrue(until_true(self.calls), "o agente não foi chamado")
        for label, p in (("mesma worktree", self.p), ("outra worktree", other)):
            with self.subTest(label):
                self.refused("MAND-0001", p)
                self.assertIsNone(first.poll(), "o primeiro continua")
        first.kill()
        first.wait()
        self.assert_nothing_left("o inibidor e o agente acabam com o `supervise`", seconds=20)
        self.spawn("supervise", "--mandate", "MAND-0001")
        self.assertTrue(until_true(lambda: self.calls() == 2), "a trava ficou para trás")

    def test_the_lock_lasts_as_long_as_the_agent(self):
        """SPEC-0137:IT-02 — morto à força com um agente que ignora o SIGTERM: ninguém entra até ele acabar, e depois entra."""
        self.real_mandate()
        self.agent(f"[ $n = 1 ] || exec sleep 120\n{STUBBORN}")
        first = self.spawn("supervise", "--mandate", "MAND-0001")
        (agent,) = self.assert_started("agent")
        self.assertTrue(until_true(self.calls), "o agente não foi chamado")
        time.sleep(0.3)  # o agente já ignora o SIGTERM, e o grupo já foi anotado
        first.kill()
        first.wait()
        self.refused("MAND-0001", self.p)
        self.assertFalse(ended(agent), "preparo do teste: o agente antigo ainda rodava")
        self.assert_nothing_left(seconds=20)
        self.spawn("supervise", "--mandate", "MAND-0001")
        self.assertTrue(until_true(lambda: self.calls() == 2), "a trava ficou para trás")

    def test_one_agent_for_each_tree(self):
        """SPEC-0137:IT-02 — com o agente vivo, outro mandato na mesma árvore sai com 2; o da outra worktree não é barrado."""
        self.real_mandate()
        self.agent("sleep 120")
        self.commit()
        other = self.worktree(self.p, "entrega")
        first = self.spawn("supervise", "--mandate", "MAND-0001")
        self.assertTrue(until_true(self.calls), "o agente não foi chamado")
        self.assertEqual(process(self.p.root, "mandate", "stop", "--by", "ana").returncode, 0, "preparo do teste")
        self.real_mandate(other)
        shutil.copy(other.root / "docs/mandates/MAND-0002.md", self.p.root / "docs/mandates")  # como depois de um merge
        self.refused("MAND-0002", self.p)
        self.assertIsNone(first.poll(), "o primeiro continua")
        self.spawn("supervise", "--mandate", "MAND-0002", root=other.root)
        self.assertTrue(until_true(lambda: self.calls() == 2), "a outra worktree foi barrada")
        self.assertIsNone(first.poll(), "o primeiro continua")

    def test_two_projects_in_one_tree(self):
        """SPEC-0137:IT-02 — (guarda) a árvore é a do git: o `supervise` de um projeto numa subpasta sai com 2 com o do outro rodando."""
        self.agent("sleep 120")
        other = Repo(self.p.root / "outro")
        shutil.copytree(self.p.root, other.root, ignore=shutil.ignore_patterns(".git", "outro"))
        self.real_mandate(other)
        self.assertEqual(process(other.root, "mandate", "stop", "--by", "ana").returncode, 0, "preparo do teste")
        self.real_mandate(other)  # MAND-0002, para a trava do mandato não ser a que barra
        self.real_mandate()
        first = self.spawn("supervise", "--mandate", "MAND-0001")
        self.assertTrue(until_true(self.calls), "o agente não foi chamado")
        self.refused("MAND-0002", other)
        self.assertIsNone(first.poll(), "o primeiro continua")


if __name__ == "__main__":
    unittest.main()
