# Changelog

Todas as mudanças relevantes da skill `photon-brain` (antes `second-brain`) são documentadas aqui. Este arquivo viaja com a skill (fica na
pasta dela).

O formato segue [Keep a Changelog](https://keepachangelog.com/pt-BR/1.1.0/).
As versões são as de `BRAIN_VERSION` (`AAAA.MM.N`), uma seção por versão, a mais nova primeiro (ADR-0007, ADR-0005).
Cada entrada cita a spec de origem (`SPEC-NNNN`).

## [Unreleased]

## [2026.12.1] - 2026-12-24

### Added
- `references/course-platforms.md`: guia para guardar um curso comprado numa plataforma de membros (Cademi com o player ScaleUp, Hotmart Club com o player da Hotmart): mapear as aulas no navegador da pessoa, baixar o HLS com `yt-dlp --referer`, transcrever com `faster-whisper` na GPU, notas por aula com `ingest --text-file` e `new-note --type lecture`, visão geral, guia e Anki, com as regras de segurança (login pela pessoa, autorização explícita, links assinados fora do chat e apagados, só conteúdo comprado, CPF removido do texto). `SKILL.md` aponta o guia. Só documentação: o `brain.py` e a `BRAIN_VERSION` não mudam (ADR-0007) (SPEC-0121).

### Changed
- `references/course-platforms.md` ganha o terceiro curso conferido (AVA da Platos com o player Mediastream, 376 aulas): plataforma com API JSON chamada de dentro da página logada, com o manifesto bruto em `chmod 600` e apagado no fim; player Mediastream baixado direto do embed `mdstrm.com` com `yt-dlp --referer`; transcrição com `condition_on_previous_text=False`, detecção de saída degenerada, transcrição de novo e conferência da duração com `ffprobe`; seção "Curso grande" (espaço em disco, fila com limite da pasta temporária, `setsid nohup`, `flock` e resumo por aula); na síntese, contradições registradas, segredos ditos em aula como `[removido]` e nomes de pessoas omitidos; no Anki, `html.escape`, modelo reaproveitado e espera pelo Anki fechado (`pgrep`, `pragma quick_check`); na conferência, `rclone copy` antes do `rclone check --one-way` quando `files/` fica fora do sync, contagem de notas no remoto e `missing-file` de notas antigas; e a seção "Curso liberado aos poucos" (calendário, lembretes e só os ids que faltam). `SKILL.md` cita a Platos no ponteiro do guia. Só documentação: o `brain.py` e a `BRAIN_VERSION` não mudam (ADR-0007) (SPEC-0122).

### Fixed
- Regra de arquitetura de processo (`tests/brain_architecture_rules.py`, `subprocess_findings`): fora de `run_processor` passa a reportar também `from subprocess import ...`, `import subprocess as x`, `from os import system`/`popen`/`exec*`/`spawn*` e as chamadas feitas pelo apelido ou pelo nome importado, como a regra da `boson-atlas`. A regra é por nome e não pega acesso dinâmico (`__import__`, `importlib`, `getattr`). Só teste: o `brain.py` e a `BRAIN_VERSION` não mudam (ADR-0007) (SPEC-0062).

## [2026.11.13] - 2026-11-27

### Added
- `EMBEDDED_SHARED_DEFAULTS`: os padrões de `assets/brain-config.yml` embutidos no `brain.py`, usados por `default_shared()` quando `assets/` não existe; uma regra nova de arquitetura (`shared_defaults_findings`) reprova se divergirem do arquivo (SPEC-0111).

### Changed
- O `brain.py` copiado sozinho (sem `assets/`) funciona num vault já iniciado: `config`, `doctor`, `search`, `capture`, `new-note`, `relate`, `index`, `lint`, `inbox` e `ingest` como com a skill inteira (SPEC-0111).
- Sem o modelo no vault nem em `assets/`, `new-note` (e o MOC do `context add`) sai com 2: "modelo <tipo> não encontrado: copie a pasta da skill inteira ou crie templates/<tipo>.md no vault"; o `init` sem `assets/` sai com 2: "init precisa da pasta da skill inteira (assets/ não encontrada)", sem traceback (o `init --join` continua funcionando) (SPEC-0111).
- `references/config.md` e `SKILL.md`: a cópia mínima é `scripts/brain.py` com o vault já iniciado; a completa é a pasta da skill (SPEC-0111).

## [2026.11.12] - 2026-11-27

### Added
- `inbox list` marca o item com cara de segredo com `(possível segredo)` e troca, na prévia, cada valor detectado por `•••`; o `--json` traz `"secret": true` (ou `false`) e a `preview` já mascarada. Nenhum valor aparece na saída (ADR-0014) (SPEC-0112).
- `secret_spans(text)`: as posições de cada valor detectado (senha rotulada, `PIN`, token de prefixo conhecido, chave privada), o detector único do `secret-in-note`, da prévia do `inbox list` e do nome da captura (SPEC-0112).

### Changed
- `secret-in-note` lê também os itens `.txt`, `.url` e `.webloc` da inbox (até 1 MiB cada), com a severidade de hoje (AVISO, exit 0); item que não é UTF-8 é pulado com um aviso no stderr, sem derrubar o `lint` (SPEC-0112).
- O rótulo de senha aceita até três palavras antes do `:`/`=` (`Senha do wifi:`, `token da api =`), e `PIN` seguido de 4 a 8 dígitos conta sem `:` (SPEC-0112).
- O nome da captura sai sem os valores detectados, mantendo o rótulo (`Senha do wifi: …` vira `…-senha-do-wifi.md`; texto só com segredo vira `…-captura.md`), e por ele o `log.md` e a saída do `capture` (SPEC-0112).
- Captura antiga com o valor no nome: o `lint` e o `inbox list` mostram o caminho com o slug do valor como `•••`; `ingest --move` e `inbox done` aceitam esse caminho mascarado quando ele aponta para um único item (senão exit 2, "item não encontrado"), e ao sair da inbox o trecho vira `segredo` no destino, no `log.md`, no título da nota de fonte e nas saídas (Emenda v3) (SPEC-0112).
- O nome antigo com o valor cortado em 60 caracteres também é mascarado (o maior prefixo do slug do valor que termina o nome), e só entre limites do slug: a data e a hora `AAAA-MM-DD-HHMMSS-` do nome nunca são trocadas (Emenda v4) (SPEC-0112).
- As até três palavras do rótulo são só de letras: não cruzam `|`, `—`, parênteses, crase nem números (Emenda v3) (SPEC-0112).
- `references/confidential.md`, `references/maintenance.md`, `references/inbox.md` e `SKILL.md`: item da inbox com segredo vai para o cofre com a referência (`secret-ref`, `--confidential`), e o valor nunca entra numa nota nem numa resposta (SPEC-0112).

## [2026.11.11] - 2026-11-26

### Added
- Chave opcional `connectors.<provedor>` no `brain-config.yml`, com `vault_folder_id` e `inbox_folder_id` (opcional): os IDs das pastas do vault e da inbox no provedor, para o agente que só tem o conector (celular, navegador, sessão na nuvem). Texto opaco, conferido por `^[A-Za-z0-9_-]{8,128}$` e recusado se tiver cara de segredo (detector da SPEC-0050). O `config --json` traz `values.connectors` (`{}` sem a chave) e o `doctor` mostra `OK connectors.<provedor>`, AVISO para provedor desconhecido e ERRO `connectors.<provedor>.<campo> — id inválido` (ADR-0013, ADR-0027) (SPEC-0110).
- `connector set PROVEDOR --vault-folder-id ID [--inbox-folder-id ID]`: grava os IDs mudando só essas linhas do `brain-config.yml` (comentários e o resto do arquivo ficam), com o relógio do vault, e registra `connector set <provedor>` no `log.md`, nunca os IDs; provedor desconhecido, ID inválido ou fuso inválido sai com 2 sem gravar nada. `connector show [--json]` lista os IDs por provedor, ou "nenhum id de conector gravado" (SPEC-0110).
- `references/connectors.md`: achar o vault pelos IDs e, sem eles, pelo `brain-config.yml` com `index.md` e `log.md` na mesma pasta; a inbox é a `layout.inbox` com pai na pasta do vault; ler o `.yml` com `download_file_content` quando o `read_file_content` recusa o tipo; o que fazer se nada ler a configuração. `SKILL.md`, seção **Sessão na nuvem**: conectar só a pasta do vault ("Add folder"), o `init --join` roda na máquina virtual da sessão, e o nome antigo `second-brain` indica a skill avulsa a remover em favor do plugin `fermion` (SPEC-0110).

## [2026.11.10] - 2026-11-26

### Added
- Chave opcional `timezone` no `brain-config.yml` (nome IANA, como `America/Sao_Paulo`): as datas que o `brain.py` grava saem no fuso do vault, mesmo numa sessão na nuvem em UTC; sem a chave, vale o fuso da máquina. O nome é conferido por regex antes do `zoneinfo` da biblioteca padrão. O `doctor` mostra `OK timezone — fuso: <nome>` (ou `fuso: o da máquina (±HH:MM)`) e dá ERRO para nome inválido ou fora da base de fusos; nesse caso os comandos que gravam datas saem com 2 sem gravar nada e os que só leem seguem (ADR-0007, ADR-0027) (SPEC-0109).
- `capture --print --timezone NOME`: o fuso do `created` quando o `brain-config.yml` não pode ser lido; com ele legível vale a chave, e um `--timezone` diferente gera aviso no stderr (SPEC-0109).

### Changed
- O `created` das capturas leva o deslocamento (`2026-11-26T09:15:02-03:00`; UTC sai `+00:00`), e o nome da captura usa a mesma hora. O `created` das notas (`AAAA-MM-DD`) e a linha do `log.md` mantêm o formato, agora no fuso do vault. Capturas antigas, sem deslocamento, continuam lidas (SPEC-0109).

## [2026.11.9] - 2026-11-26

### Added
- `append NOTA --section TÍTULO --text-file ARQ [--json]`: acrescenta o texto do arquivo no fim da seção `## TÍTULO` da nota, ou cria a seção logo antes de `## Relations` (no fim, sem ela). Só acrescenta; linhas em bloco de código cercado (```` ``` ```` ou `~~~`) não contam como título; BOM e fim de linha mantidos; escrita atômica e recusa de link simbólico para fora do vault como no `relate`. O `log.md` recebe `append <caminho> — ## TÍTULO`, nunca o texto. Título vazio, com quebra de linha, começando com `#` ou igual a `Relations`, arquivo ausente, binário, vazio ou maior que 1 MiB, texto com uma linha `## Relations` fora de bloco de código (qualquer caixa e espaços) e nota não encontrada ou fora do vault saem com 2 sem gravar nada (ADR-0007) (SPEC-0107).
- `new-note --body-file ARQ`: o texto do arquivo substitui as seções do modelo entre o `# título` e `## Relations`, com o frontmatter e `## Relations` do modelo; o log registra `<tipo>; com corpo`. Arquivo inválido ou corpo com uma linha `## Relations` fora de bloco de código (qualquer caixa e espaços) sai com 2 sem criar nada (SPEC-0107).

### Changed
- `SKILL.md` e `references/store-flow.md`: o corpo de uma nota nova vai por `new-note --body-file` e o acréscimo a uma nota existente por `append`, nunca editando o arquivo à mão (SPEC-0107).

## [2026.11.8] - 2026-11-17

### Changed
- A configuração local desta máquina passa para `~/.config/photon-brain/config.yml`. Sem `BRAIN_CONFIG_HOME`/`--config-home`, a leitura usa a pasta nova se existir e, se não, a antiga `~/.config/second-brain/config.yml` como reserva; toda gravação (`init`, `init --join`, `backup target add`) vai só para a pasta nova, com a configuração completa, e a antiga nunca é gravada, movida nem apagada. O `doctor` mostra um AVISO com o comando de cópia (`mkdir -p ~/.config/photon-brain && cp -p ~/.config/second-brain/config.yml ~/.config/photon-brain/`) quando só a antiga existe, e outro dizendo que ela é ignorada quando as duas existem; exit code e formato do `--json` não mudam (SPEC-0069, ADR-0020).
- Mensagens com o nome novo: `photon-brain não configurado nesta máquina — rode init (ou init --join)`, `--version` (`photon-brain <versão>`), a descrição do `--help`, a primeira linha do `config`, o cabeçalho do `config.yml` local e o do `brain-config.yml` de vaults novos (`assets/brain-config.yml`; vaults existentes não mudam) (SPEC-0069).
- Backups novos se chamam `photon-brain-AAAA-MM-DD-HHMMSS[-files].zip`. Os antigos `second-brain-…zip` seguem restauráveis e verificáveis, aparecem no `backup list` e entram na rotação: os dois prefixos contam juntos no `backup.keep`, saindo os mais antigos pela data do nome (com e sem `-files` à parte) (SPEC-0069).
- Onboarding e exemplos de cron, launchd e Agendador de Tarefas com o nome novo (`~/photon-brain/vault` para vault novo); agendamentos existentes continuam funcionando, porque chamam o `brain.py` (SPEC-0069).

### Deprecated
- A leitura de `~/.config/second-brain/config.yml` como reserva será removida numa versão futura, não antes de 2027-03 (três versões mensais depois desta, SPEC-0073). Copie a configuração com o comando do `doctor` antes disso. Backups `second-brain-…zip` continuam restauráveis (SPEC-0069).

## [2026.11.7] - 2026-11-16

### Fixed
- `search` e `context` sem `--include-confidential` leem o `log.md` gerado sem as linhas que citam uma nota `confidential: true` ou o arquivo guardado de uma nota de fonte confidencial (pelo caminho em `<files>/` e pelo nome original em `inbox/` da linha `inbox-move` do `ingest --move`), e sem as linhas com um `[[link]]` que resolve para ela; linhas antigas (outra caixa, NFD, `\`) também contam. O caminho só casa inteiro, onde o `log.md` escreve um caminho (depois do comando, de `→ `, `← `, `— ` ou `nota: `): a confidencial `Plan.md` não esconde `projects/Business Plan.md`, e a checagem não cresce com o número de confidenciais. O título, o caminho e o arquivo não aparecem mais em resultado, trecho nem conteúdo do pacote, e o `log.md` só aparece se o texto filtrado ainda casar com a consulta. Com `--include-confidential` nada muda; o arquivo `log.md` não muda (ADR-0007, ADR-0014) (SPEC-0064).

## [2026.11.6] - 2026-11-12

### Changed
- A skill passa a se chamar `photon-brain` (antes `second-brain`); a `description` cita o nome antigo para que pedidos por ele achem a skill. Scripts, pastas de configuração e contratos não mudam (SPEC-0055).

## [2026.11.5] - 2026-11-02

### Fixed
- `SKILL.md` e `references/connectors.md`: numa sessão sem configuração local (exit 3, nuvem ou celular) com conector do provedor, o agente localiza o vault buscando pelo conector o arquivo de nome exatamente `brain-config.yml` e entra direto no modo só conector, sem perguntar nem comentar configuração; onboarding (agora "exit 3 sem conector, ou a pedido") só se o conector não achar o arquivo ou se a pessoa pedir. Com mais de um `brain-config.yml`, vale o que tem `index.md` e `log.md` na mesma pasta; só então uma pergunta curta. `BRAIN_VERSION` 2026.11.5, sem mudança de lógica (SPEC-0052).

## [2026.11.4] - 2026-11-02

### Added
- `scripts/brain.py` (`BRAIN_VERSION` 2026.11.4): backup do vault em vários destinos (SPEC-0051, ADR-0015). `backup target add PASTA` acrescenta um destino a `backup_targets` da configuração local (repetido = "destino já existe"; dentro do vault ou da pasta `files` sai com 2) (SPEC-0051).
- `backup [--dest PASTA ...] [--with-files] [--json]`: um zip `second-brain-AAAA-MM-DD-HHMMSS[-files].zip` por destino, com `vault/…`, `files/…` (opcional) e o manifesto `brain-backup.json` (sha256 de cada entrada), gravado como `.partial`, verificado e renomeado sem sobrescrever; um destino que falha não impede os outros (exit 1); linha `backup` no `log.md` (SPEC-0051).
- Rotação (`rotate_backups`): mantém os `backup.keep` mais recentes por destino e por tipo, só nomes do padrão, só depois de verificar o novo e nunca o novo; é a única remoção do `brain.py` fora da lista fechada de limpezas, e também remove o `.partial` de uma escrita que falhou (ADR-0015, SPEC-0051).
- `backup list [--json]`, `backup verify [ZIP] [--json]` (sem ZIP: o mais novo de cada destino; destino inacessível = `AVISO`, sem mudar o exit sozinho), `restore NOTA --from ZIP` (arquivo novo `<nome> (restaurado AAAA-MM-DD).md`, `-1`, `-2`...) e `restore --from ZIP --to PASTA` (pasta nova ou vazia; recusa entradas com `..` ou caminho absoluto; funciona sem configuração local) (SPEC-0051).
- `brain-config.yml`: chave `backup` (`keep` 10, `warn_days` 7, `with_files` false; inválido usa o padrão com aviso). `doctor`: uma linha `OK|AVISO backup <destino>` por destino e `AVISO backup — nenhum destino configurado` (SPEC-0051).
- `SKILL.md` (seção "Backup e restauração" e comandos) e `references/backup.md` (destinos, quando rodar, restauração, agendamento com cron, launchd e Agendador de Tarefas, zip não cifrado); `references/config.md` e `assets/brain-config.yml` atualizados (SPEC-0051).

### Changed
- `init` mantém os `backup_targets` da configuração local quando a regrava (SPEC-0051).

### Fixed
- Revisão (Emenda v2): arquivo ilegível do vault fica fora do zip e do manifesto, aparece em `skipped` (e na saída) e o `backup` sai com 1, gravando e verificando o resto; link simbólico que aponta para fora do vault (ou da pasta files) fica fora do zip; o mesmo destino por dois caminhos (link simbólico, outra grafia) conta uma vez no `target add` e no `backup` (SPEC-0051).
- `.partial` de um backup interrompido vira AVISO no `backup list` e no `doctor` (`AVISO backup <destino> .partial — …`), sem remoção automática; `restore NOTA` sai com 2 quando o destino fica fora do vault (pasta com link simbólico); `restore --json` traz `from` absoluto; `backup verify --json` traz `verified`; `safe_entry` recusa entrada terminada em `/` (SPEC-0051).

## [2026.11.3] - 2026-11-02

### Added
- `scripts/brain.py` (`BRAIN_VERSION` 2026.11.3): itens confidenciais (SPEC-0050, ADR-0014). Tipo de nota `secret-ref` (modelo `assets/templates/secret-ref.md`) e `new-note --type secret-ref --title X --vault-ref REF`: nota com `confidential: true` e `vault_ref` no formato `<esquema>://<caminho>`, que a skill só valida e nunca abre; sem `--vault-ref`, REF fora do formato ou `--vault-ref` com outro tipo saem com 2 sem criar nada (SPEC-0050).
- `new-note --confidential`: o modelo do tipo com `confidential: true` no frontmatter. Só o booleano `true` marca a nota (`"true"`, `yes` ou outro valor não marcam) (SPEC-0050).
- `ingest ARQUIVO --confidential [--move]`: o arquivo vai para `files` como hoje, nunca roda processador e a nota de fonte só tem `confidential: true`, `size`, `sha256` e `_(confidential: not extracted)_`; `--json` traz `"confidential": true`; o `log.md` cita só os caminhos; URL, `--text-file`, `--kind` ou `--timestamps` junto saem com 2 (SPEC-0050).
- `search`, `related`, `context` e `links` ganham `--include-confidential`; as saídas `--json` (e o `export-notebooklm --json`) ganham `confidential_omitted`, o número de notas confidenciais distintas deixadas fora da saída (SPEC-0050).
- `lint`: regras `secret-in-note` (chave privada, token de prefixo conhecido, senha rotulada) e `personal-data` (CPF, CNPJ e cartão válidos, documento rotulado, padrões extras), as duas AVISO, só em notas sem `confidential: true`, com `<caminho>:<linha>` e o tipo e nunca o valor encontrado. Detectores configuráveis em `lint.personal_data` e `lint.personal_data_patterns` do `brain-config.yml` (nova chave `lint`); padrão inválido ou com quantificador aninhado vira achado `config` (SPEC-0050).
- `doctor`: linha `OK confidential — N notas confidenciais`, só com o número (SPEC-0050).
- `SKILL.md` (seção "Itens confidenciais e segredos") e `references/confidential.md`: segredo nunca no vault nem na inbox pelo conector, `secret-ref` e o gerenciador de senhas (KeePass/KeePassXC como exemplo, `<esquema>://<caminho>` para os outros), `--include-confidential` só a pedido da pessoa, arquivo confidencial não citado nem resumido no modo só conector, nunca abrir o arquivo do gerenciador, anexo no gerenciador para documento muito sensível, as regras do `lint`, falsos positivos e padrões extras; `references/maintenance.md`, `references/note-types.md`, `references/config.md` e `assets/brain-config.yml` atualizados (SPEC-0050).

### Changed
- Notas com `confidential: true` ficam fora de `search`, `related`, `context` e `links` (resultados, vizinhas, links de saída e backlinks; um link para elas não é "quebrado"), dos MOCs (região `notes`) e do `recent`/contagem do `index.md`, a menos que `--include-confidential`; `related --note` e `links` numa nota confidencial sem a opção saem com 2. O `export-notebooklm` nunca inclui nota confidencial e recusa um MOC confidencial (exit 2). O `lint` não acusa `orphan` numa nota confidencial. Notas sem a marca não mudam (SPEC-0050).
- Revisão (Emenda v2): a marca `confidential: true` vale com fim de linha CRLF e com BOM do UTF-8 (busca, `context`, `links`, `index`, exportação e `doctor`; o frontmatter de notas com BOM passa a ser lido); na exportação, um wikilink para nota confidencial (com `#seção` ou `|apelido`) vira `[confidencial]`, sem o título; cartão com dígitos todos iguais não conta; `vault_ref` com caractere de controle é recusado; achados do `lint` de um mesmo arquivo saem pela linha em ordem numérica (SPEC-0050).

## [2026.11.2] - 2026-11-02

### Added
- `scripts/brain.py` (`BRAIN_VERSION` 2026.11.2): `capture TEXTO --print [--context C] [--inbox PASTA] [--json]` — mostra o caminho (relativo ao vault) e o conteúdo da nota de captura, os mesmos que o `capture` gravaria, sem escrever nada (nem no vault, nem na configuração local, nem no `log.md`) e sem exigir configuração: com configuração usa `layout.inbox` e valida o contexto (inválido sai com 2); sem ela usa `inbox` ou o `--inbox`; `--inbox` com configuração sai com 2; saída `"<caminho>\n\n<conteúdo>"` ou `{"path", "content"}` com `--json`; texto vazio sai com 2 (SPEC-0044).
- `capture --print` não falha quando a configuração local existe mas o vault, o `brain-config.yml` dele ou a inbox está ausente ou ilegível (pasta do provedor bloqueada pelo macOS): usa o `layout.inbox` se ele pôde ser lido, senão `inbox` ou o `--inbox` (permitido nesse caso), não lê os nomes da inbox que não consegue ler, nunca escreve e sai com 0 (SPEC-0044).
- `capture`: `--inbox` só vale com `--print` (sem ele sai com 2); `--inbox` na raiz do vault (`""`, `.`, `./`, `a/..`) ou fora dele (`..`, `a/../../x`, caminho absoluto) sai com 2, mesmo com o vault ausente (SPEC-0044).
- `SKILL.md` ("Antes de qualquer fluxo") e `references/connectors.md`: exit 3, ou exit 1 de um vault que o agente não consegue ler, com um conector disponível → modo só conector, a menos que a pessoa queira configurar ou consertar esta máquina (SPEC-0044).
- `capture_note(text, context=None, clock=None)`: o conteúdo da nota de captura, usado pelo `capture` e pelo `capture --print` (SPEC-0044).
- `SKILL.md`: modo só conector — capturar pelo conector do provedor só criando arquivo novo na inbox (nunca editar, mover, apagar nem sobrescrever), consultar só leitura citando `[[nota]]` e avisando que é parcial, e recusar as demais escritas, que ficam para o computador com a pasta (SPEC-0044, ADR-0013).
- `references/connectors.md`: o modo, as regras, o formato da captura, os limites e o conector do Google Drive conferido no diretório de conectores do Claude em 2026-11-02 (OneDrive, iCloud e outros não conferidos); `references/mobile-capture.md` cita o conector como canal de captura (SPEC-0044).

## [2026.11.1] - 2026-11-02

### Fixed
- `SKILL.md`: `description` reescrita com 841 caracteres (antes 1149), dentro do limite de 1024 do upload de skills no claude.ai, mantendo todos os gatilhos e comandos; teste novo garante `description` ≤ 1024 e `name` ≤ 64 em `[a-z0-9-]` (SPEC-0043).

## [2026.10.12] - 2026-10-30

### Added
- `scripts/brain.py` (`BRAIN_VERSION` 2026.10.12): `kebab(name)` — minúsculas, sem acento, cada sequência fora de `[a-z0-9]` vira `-` (`Cálculo_II` → `calculo-ii`) (SPEC-0042).
- `doctor`: AVISO, sem renomear nada, quando a pasta do vault, a de `files` ou a pasta que contém cada uma não está em kebab-case, e para contexto gravado com nome ou pasta fora do padrão (SPEC-0042).

### Changed
- `init --context` e `context add`: o nome do contexto e cada parte da pasta passam a ser kebab-case, com o aviso "nome ajustado para kebab-case: `<de>` → `<para>`"; nome ou parte só de símbolos sai com 2; o título do MOC fica como foi escrito; as pastas de `--adopt --map` não mudam (SPEC-0042).
- `init --context` e `context add`: dois contextos com o mesmo kebab (no mesmo `init` ou contra um contexto gravado) saem com 2 antes de qualquer escrita, citando os dois nomes; as partes iniciais da pasta iguais a uma pasta do `layout`/`para` mantêm a grafia configurada (`Projects/Faculdade` → `Projects/faculdade` com `--map projects=Projects`); nome vazio depois do kebab pede letras a–z ou dígitos 0–9, e nomes só com outros alfabetos não são aceitos (SPEC-0042).
- `SKILL.md`, `references/config.md` e `references/vault-layout.md`: o onboarding sugere `~/second-brain/vault` e `~/second-brain/files`, e a regra do kebab-case está documentada (SPEC-0042).

## [2026.10.11] - 2026-10-30

### Fixed
- `lint` e `doctor` (`scripts/brain.py`, `BRAIN_VERSION` 2026.10.11): padrão de `conflict_patterns` com quantificador aninhado (`(a+)+`, `(a*)*`, `(?:a+)+`, `(\w+\s?)+`...) ou com mais de 500 caracteres vira achado `config` e nunca é usado, em vez de travar; o padrão genérico de `conflict` ignora maiúsculas (`Plano Conflict.md`); `missing-file` diz "fora da pasta files" para caminho absoluto ou com `..`; `--only` vazio sai com 2 e "nenhuma regra em --only"; `.md` ocultos não são notas do `lint` (SPEC-0027).
- `SKILL.md`: o `index` só resolve a órfã que tem contexto; nas demais, `relate` ou uma nota nova (SPEC-0027).
- `export-notebooklm`: grava numa pasta temporária ao lado de `--out` e move no final (uma falha não deixa nada em `--out`); nomes comparados em NFC e sem caixa (`casefold`); `flatten_links` não mexe em código (cercas e inline); todo MOC de `layout.mocs` é bloqueado como caminho; `index` e `log` são recusados como MOC, com exit 2 (SPEC-0027).
- Revisão G4 da SPEC-0027 (`scripts/brain.py`): `conflict_patterns` também recusa um grupo com repetição dentro repetido por contagem (`(a+){20}`, `(a*){2,5}`), e `(x){2}` e `(?:ab){3}` continuam aceitos; `references/config.md`, `providers.md` e `maintenance.md` dizem que a verificação é de melhor esforço (`(a|aa)+` não é detectado) e recomendam padrões simples; `export-notebooklm` apaga a pasta temporária e desfaz os arquivos movidos também numa interrupção (`KeyboardInterrupt`), e recusa `--out` dentro do vault escrito com outra caixa em discos que não diferenciam maiúsculas (o mesmo vale para `files` no `init` e no `doctor` e para `process --out`); `flatten_links` e a busca preservam código inline com sequências de crases de qualquer tamanho (` ``[[x]]`` `); a sugestão do achado `orphan` e `references/maintenance.md` dizem que o `index` só resolve a órfã com contexto; um link para um `.md` oculto é reportado como `broken-link` no `lint`, já que ele não é nota (SPEC-0027).
- Busca: uma cerca de fechamento só aceita espaços depois da marca (```` ```python ```` dentro de um bloco não o fecha); `index.md` e `log.md` (`layout.index` e `layout.log`) e as pastas do layout são comparados sem caixa e em NFC; `references/query-flow.md` diz que o `context` não expande pelo `index.md` nem pelo `log.md` (SPEC-0027).

## [2026.10.10] - 2026-10-30

### Fixed
- Busca (`scripts/brain.py`, `BRAIN_VERSION` 2026.10.10): arquivos `.md` ocultos (nome começando com `.`) não são mais lidos, como no Obsidian; alvo de link e caminhos são comparados em NFC (`[[Ação]]` acha `Ação.md` gravado em NFD); uma cerca de código só fecha com outra do mesmo caractere e com pelo menos o mesmo tamanho; termos com menos de 2 caracteres não contam; `fold` filtra as marcas combinantes com `unicodedata.combining` (SPEC-0026).
- `related` não lista o `index.md` nem o `log.md` (`layout.index` e `layout.log`), nem passa por eles na vizinhança de links; o `context` não expande vizinhos através deles; o `search` continua achando os dois (SPEC-0026).
- `Note` recusa campo desconhecido com `TypeError` (SPEC-0026).
- `references/search.md`: todo `![[anexo]]` aparece em `broken` do `links`; separar anexo de nota quebrada fica para o `lint` (SPEC-0026, SPEC-0023).

## [2026.10.9] - 2026-10-30

### Fixed
- `init` sem `--adopt` numa pasta que só tem `.obsidian/` (vault recém-criado no app do Obsidian), além de `.DS_Store`, `Thumbs.db` ou `desktop.ini`, cria a estrutura padrão completa em vez de pedir `--adopt`, e não altera nada dentro de `.obsidian/`; a checagem vira `is_empty_vault(folder)` no `scripts/brain.py` (`BRAIN_VERSION` 2026.10.9). Qualquer outro arquivo ou pasta continua exigindo `--adopt`; `SKILL.md` e `references/vault-layout.md` citam o caso (SPEC-0025).

## [2026.10.8] - 2026-10-30

### Added
- `export-notebooklm MOC --out PASTA [--hops 0..2] [--combined] [--json]` no `scripts/brain.py` (`BRAIN_VERSION` 2026.10.8), só leitura do vault: junta o MOC (nome do contexto ou caminho), as notas que ele cita e as vizinhas delas por link até `--hops` (padrão 1), reusando o `neighbors` do `context` com o MOC, o `index.md` e o `log.md` bloqueados; grava em `PASTA`, fora do vault, um `.md` por nota (título na primeira linha, sem frontmatter), `sources.md` (de onde veio cada nota) e, com `--combined`, `combined.md`. Cada arquivo é criado em modo exclusivo; `--out` dentro do vault, ou já com arquivos, sai com 2 e nada é escrito; o vault não muda, nem o `log.md` (SPEC-0024, ADR-0007).
- `flatten_links(text)`: wikilinks viram texto simples (`[[Nota|apelido]]` → `apelido`) e embeds de anexo viram `(anexo: nome)` (SPEC-0024).
- `references/notebooklm.md` com o passo a passo de envio, os formatos aceitos e os limites (500.000 palavras ou 200 MB por fonte; 50 fontes por notebook no plano gratuito), conferidos em 2026-10-30 na ajuda oficial do Google; `SKILL.md`: oferecer o pacote do MOC quando a pessoa vai estudar ou se preparar para uma prova (SPEC-0024).

## [2026.10.7] - 2026-10-30

### Added
- `lint [--json] [--only regra,...]` no `scripts/brain.py` (`BRAIN_VERSION` 2026.10.7), só leitura: `broken-link`, `conflict-copy`, `missing-file` e `config` (erro); `orphan`, `stale-inbox` e `frontmatter` (aviso). Cada regra é uma função `check_<regra>` sobre uma única varredura do vault; texto `<ERRO|AVISO> <regra> <caminho> — <detalhe> (sugestão: …)` com o resumo "N erros, M avisos", ou JSON `{"findings", "summary"}`; exit 0 sem erro, 1 com erro, 2 com regra desconhecida em `--only` (SPEC-0023, ADR-0007).
- Chave `conflict_patterns` no `brain-config.yml` (regex sobre o nome do arquivo, com o grupo `base`); ausente = os padrões do provider da configuração local, documentados em `references/providers.md` (por enquanto os genéricos, sem os nomes reais de cada provedor conferidos). Regex inválido vira achado `config` e as outras regras rodam; pasta `files` inacessível vira achado `config` e `missing-file` é pulada (SPEC-0023).
- Link ou embed para anexo (`![[foto.png]]`) só é `broken-link` quando nenhum arquivo com esse nome existe no vault (SPEC-0023).
- `SKILL.md`: fluxo de manutenção em quatro passos (lint, explicar por severidade, propor por achado, aplicar só com o sim do usuário), quando rodar e a regra de nunca apagar; `references/maintenance.md`; `assets/brain-config.yml` com o exemplo comentado de `conflict_patterns` (SPEC-0023).

### Changed
- `doctor` ganha a linha `OK|AVISO|ERRO lint — N erros, M avisos (rode lint)` e passa a sair com 1 quando o `lint` tem erro (SPEC-0023).

## [2026.10.6] - 2026-10-30

### Added
- Processadores no `scripts/brain.py` (`BRAIN_VERSION` 2026.10.6): `run_processor` é o único ponto que roda processo externo — o `command` de `processors.<tipo>` do `brain-config.yml` vira uma lista de argumentos (`shlex.split`, `{input}`, `{output}` e `{output_dir}` trocados numa passada), sem shell, num diretório temporário, com `timeout` (padrão 1800 s; o processo é encerrado) e saída capturada; o texto vem de `{output}`, do maior arquivo da extensão `output` em `{output_dir}` ou do stdout, e legendas `.vtt`/`.srt` viram texto (SPEC-0022, ADR-0009).
- `process ENTRADA [--kind K] [--out ARQ] [--timestamps]`: texto no stdout ou em `--out` (exit 0); sem processador sai com 2 ("nenhum processador para <tipo> — veja references/processors.md"); falha sai com 1 ("processador <tipo> falhou: <motivo>", com o stderr resumido em até 500 caracteres) (SPEC-0022).
- `ingest` detecta o tipo (URL do YouTube, extensões de vídeo e áudio, `.pdf`; `--kind` força) e chama o processador, com o texto sob `## Extracted text`; `--no-process` desliga e `--text-file` tem prioridade; `--timestamps` gera linhas `[mm:ss]` e, no YouTube, `[mm:ss](<url>?t=<s>s)` (ou `&t=`). Falha: aviso, `_(extraction failed: <motivo>)_` na nota, registro no `log.md` e exit 0; sem processador: `_(pending)_` e aviso "sem processador para <tipo>" (SPEC-0022).
- `doctor`: `OK|AVISO processor <tipo> — <executável> (<primeira linha da checagem>)`, rodando o `check` declarado ou `<executável> --version` pelo `run_processor` (SPEC-0022).
- `references/processors.md` com os modelos de yt-dlp (só legendas, `--skip-download`), Whisper (vídeo e áudio) e pdftotext, cada um com versão e data da conferência, o aviso de rede do yt-dlp e como trocar por whisper.cpp; `assets/brain-config.yml` com os modelos comentados; `SKILL.md`: o onboarding oferece os modelos e o passo 2 do fluxo de guardar usa o processador (SPEC-0022).

### Fixed
- Revisão dos processadores: o `run_processor` roda o processador na própria sessão/grupo de processos e, no `timeout` (ou em qualquer erro no meio da execução), encerra o grupo inteiro (`os.killpg` com `SIGKILL` no POSIX; `kill` no Windows), inclusive os netos (ex.: o `ffmpeg` que o Whisper chama) (SPEC-0022, ADR-0009).
- `process --out ARQ` nunca sobrescreve: ARQ que já existe sai com 2 ("já existe: <ARQ>"), ARQ dentro do vault sai com 2 sem gravar nada, e a gravação usa criação exclusiva (SPEC-0022).
- `references/processors.md`: a seção do pdf cita a página de manual do `pdftotext` lida em manpages.debian.org (cópia da página upstream, poppler 26.07.0, 2026-10-30, não executado nesta máquina) e a do Whisper diz que o `ffmpeg` no PATH é pré-requisito (SPEC-0022).

## [2026.10.5] - 2026-10-30

### Added
- Inbox no `scripts/brain.py` (`BRAIN_VERSION` 2026.10.5): `capture TEXTO [--context C] [--json]` cria a nota rápida `inbox/AAAA-MM-DD-HHMMSS-<slug>.md` (`type: capture`; mesmo nome no mesmo segundo → `-1`; texto vazio sai com 2); `inbox list [--json]` lista os itens do mais antigo para o mais novo com `kind` (`text`, `link`, `file`, `syncing` para placeholders `.icloud` e arquivos de 0 bytes recentes), `size`, `age_days`, `stale` e `preview`; `inbox done ITEM [--note CAMINHO]` move um item de texto ou link já guardado para `raw/processed/AAAA-MM/` e registra a nota no log (`file` e `syncing` saem com 2) (SPEC-0021).
- `ingest ITEM --move`: o arquivo sai da inbox para `files` em vez de ser copiado; fonte fora da inbox sai com 2 ("--move só vale para itens da inbox"). `move_out_of_inbox` é a única função que move arquivo: só de dentro da inbox, nunca sobrescreve o destino (`-1`, `-2`...) e nunca apaga (SPEC-0021, ADR-0007).
- `inbox_stale_days` no `brain-config.yml` (padrão 7 quando ausente), visível no `config` (SPEC-0021).
- `SKILL.md`: fluxo de processar a inbox em quatro passos; `references/inbox.md`; `references/mobile-capture.md` com a captura pelo celular em cada provedor da v1 (iOS e Android) e pelo Obsidian mobile, só com os fatos verificados do ADR-0008 (SPEC-0021).

### Fixed
- Revisão da inbox: `inbox done --note` com caminho absoluto dentro do vault grava o caminho relativo ao vault, e fora do vault sai com 2 sem mover nada (o `log.md` nunca tem caminho absoluto) (SPEC-0021).
- `ingest --move` e `inbox done` recusam com 2 item que é link simbólico ou que está numa subpasta oculta da inbox (como o `inbox list`, que não os mostra); nada se move e o log não muda (SPEC-0021).
- Caracteres de controle no nome de um item saem escapados (`\n`, `\t`, `\x1b`) no `log.md` e na saída: um registro por linha (SPEC-0021).
- `.md`/`.txt` com bytes NUL é `file`; a prévia do `inbox list` não tem caracteres de controle; a prévia de `.webloc` resolve as entidades XML (`&amp;` → `&`) (SPEC-0021).
- `inbox_stale_days` inválido (negativo, decimal, texto) usa 7 com aviso na lista `warnings` do `config --json` e `AVISO inbox_stale_days` no `doctor` (SPEC-0021).
- Documentação: `mobile-capture.md` sem "pago" entre os fatos verificados e com a linha do iCloud no Android como orientação não verificada; `config.md` documenta `inbox_stale_days`; `inbox.md` diz que o `ingest --move` falha com segurança quando `files` fica em outro volume (sem cópia automática na v1) e descreve a janela teórica entre a reserva do destino e o `os.replace` (SPEC-0021).

## [2026.10.4] - 2026-10-30

### Added
- Fluxo de consultar no `scripts/brain.py` (`BRAIN_VERSION` 2026.10.4): `context QUERY [--context] [--hops 0..2] [--limit] [--max-chars] [--json]` monta, só lendo o vault, o pacote de notas da pergunta — o MOC do contexto primeiro, os resultados da busca pela pontuação e os vizinhos por link (saída e backlinks) por distância e título, sem repetir nota; notas inteiras até `--max-chars` (padrão 40.000), pulando para `omitted` a que não cabe e continuando com as seguintes; o MOC nunca é atravessado na expansão; links quebrados em `broken`. `context add` continua igual: vale quando `add` é a primeira palavra depois de `context` (SPEC-0020).
- Tipo de nota `answer` (`assets/templates/answer.md`, com `question`, `cites` e as seções `Question`, `Answer`, `Gaps` e `Relations`), aceito pelo `new-note --type answer` (SPEC-0020).
- `SKILL.md`: fluxo de consultar em quatro passos (buscar com `context`, ler e seguir links, responder citando `[[nota]]` e apontando lacunas, oferecer salvar como `answer` com o sim da pessoa); `references/query-flow.md`; `references/note-types.md` com o tipo `answer` (SPEC-0020).

### Fixed
- Revisão do fluxo de consultar: com `--context` o MOC entra primeiro mas não é atravessado (notas alcançáveis só por ele ficam fora); o corte por `--max-chars` pula a nota que não cabe e continua tentando as seguintes; `context` reaproveita a leitura do vault dos outros comandos; `query-flow.md` explica que vaults já configurados usam o modelo `answer` da skill até copiá-lo para `templates/` (SPEC-0020).

## [2026.10.3] - 2026-10-30

### Added
- Fluxo de guardar no `scripts/brain.py` (`BRAIN_VERSION` 2026.10.3): `ingest FONTE` (arquivo copiado para `<files>/<contexto ou inbox>/<AAAA>/` sem sobrescrever, URL sem cópia, nota de fonte `raw/AAAA-MM-DD-<slug>.md` com `## Extracted text` de `--text-file` ou `_(pending)_`), `new-note` (modelo do tipo, do vault ou da skill, na pasta do contexto ou em `resources/`), `relate DE PARA --why [--both]` (linha `- [[Nota]] — motivo` na seção `## Relations`) e `index [--context]` (regiões `notes` dos MOCs e `contexts`/`recent` do `index.md`) (SPEC-0019).
- Escrita segura: `note_path` (título sanitizado, caminho fora do vault recusado com exit 2), `write_new_file` (nunca sobrescreve: "nota já existe"), `append_relation` e `replace_region` (só a região muda; ausente é acrescentada no fim); toda escrita com uma linha no `log.md` (SPEC-0019).
- `SKILL.md`: fluxo de guardar em seis passos (classificar, guardar o bruto, buscar relações, escrever, ligar e indexar, reportar) e o formato da seção `Relations`; `references/store-flow.md` e `references/note-types.md` com os sete tipos e o frontmatter comum (SPEC-0019).

### Fixed
- Revisão do fluxo de guardar: `replace_region`/`index` recusam marcadores de região órfãos, invertidos ou duplicados e o `index` valida tudo antes de escrever; nomes de contexto do `brain-config.yml` validados (nada fora de `files` nem do vault; `doctor` aponta); título com `{date}`, aspas ou ` #` mantido literal e legível no frontmatter; nome de arquivo de título longo cortado em 200 bytes; relação com apelido não se repete; CRLF mantido; `ingest` com `raw/` sem permissão diz onde ficou a cópia; `created` inválido fora dos recentes; nota ou MOC que é link simbólico nunca vira arquivo comum; `store-flow.md` com o limite garantido (< 3 s para 5.000 notas) (SPEC-0019).

## [2026.10.2] - 2026-10-30

### Added
- Comandos de só leitura `search QUERY [--context] [--type] [--tag] [--limit] [--json]` (TF-IDF com peso 3 no título, 2 nas tags e 1 no corpo, sem acentos e sem stopwords pt/en, trecho de até 160 caracteres), `related (--note | --text) [--limit] [--json]` (cosseno TF-IDF, tags em comum, mesmo contexto e vizinhança de links, com os motivos) e `links NOTA [--json]` (saída, backlinks e quebrados) no `scripts/brain.py` (`BRAIN_VERSION` 2026.10.2) (SPEC-0018).
- Leitura de notas (`parse_note`, `scan_vault`) com frontmatter, título, tags (frontmatter e `#tag` fora de código) e wikilinks, e resolução de links como o Obsidian (`resolve_link`: nome sem diferenciar maiúsculas, caminho com `/`, o mais curto nos empates); ignora `.obsidian/`, `.trash/`, a pasta de templates e o que não é `.md`; frontmatter inválido ou arquivo que não é UTF-8 vira aviso em `warnings` sem derrubar o comando (SPEC-0018).
- `SKILL.md`: quando usar `search`, `related` e `links` nos fluxos de guardar e de consultar; `references/search.md` com a pontuação e os filtros (SPEC-0018).

## [2026.10.1] - 2026-10-30

### Added
- Skill `second-brain`: `SKILL.md` com o onboarding (vault novo, `--adopt`, `init --join`) e o uso direto quando configurado; `references/config.md`, `providers.md` (Google Drive, OneDrive, iCloud e pasta local, com avisos de iOS e Android) e `vault-layout.md`; modelos de nota e `brain-config.yml` padrão em `assets/` (SPEC-0017).
- `scripts/brain.py` (`BRAIN_VERSION` 2026.10.1, só biblioteca padrão): configuração em duas camadas (`$BRAIN_CONFIG_HOME/config.yml` local e `<vault>/brain-config.yml` compartilhada) com a origem de cada valor; comandos `init` (novo, `--adopt` com `--map`, `--context`, `--force` com `.bak`, `--join`), `config [--json]`, `context add` e `doctor [--json]`; toda escrita no vault registrada no `log.md` (SPEC-0017).
- Proteções do vault (SPEC-0017, emenda v2): valores de `layout`, `para` e `contexts.<c>.folder` fora do vault (absolutos ou com `..`) fazem os comandos saírem com 1 e aparecem como ERRO no `doctor`; `init` recusa pasta não vazia sem `--adopt` e não adota `log.md`/`index.md` do usuário (`--map log=<outro>`); `brain-config.yml` gerado a partir de `assets/brain-config.yml` com os comentários; `context add` só insere a linha nova em `contexts`, com a indentação existente, e recusa `contexts` inline; `doctor` continua com `brain-config.yml` ilegível; `providers.md` só afirma o que a fonte verificada do ADR-0008 diz.
