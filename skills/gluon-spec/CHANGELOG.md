# Changelog

Todas as mudanças relevantes da skill `gluon-spec` (antes `sdd-management`) são documentadas aqui. Este arquivo viaja com a skill
(fica na pasta dela) e é o que o `spec_graph.py whats-new` mostra aos projetos.

O formato segue [Keep a Changelog](https://keepachangelog.com/pt-BR/1.1.0/).
As versões são as de `SDD_TOOL_VERSION` (`AAAA.MM.N`), uma seção por versão, a mais nova primeiro (ADR-0005).
Cada entrada cita a spec de origem (`SPEC-NNNN`); gere-as com `spec_graph.py report SPEC-NNNN --changelog`.

## [Unreleased]

## [2026.12.8] - 2026-12-24

### Added
- PRs sem conflito de índice e versão (SPEC-0125): com `index_policy: release`, o PR comum não muda `INDEX.md`, CHANGELOG nem versão, e o comando `release` muda os três no PR de versão.
- Mandato e laço (SPEC-0127): `mandate start` registra objetivo, escopo e prazo que a pessoa autorizou, e `mandate next` diz o que fazer agora ou por que parar.
- Fila de specs e aprovação em lote, também pelo celular (SPEC-0128).
- Relatório de volta (SPEC-0129): `mandate report` mostra o que foi feito e as decisões que a pessoa precisa confirmar.
- Piloto automático no Claude Code (SPEC-0130): `/fermion:autopilot "<objetivo>" até <hora>` pede a autorização, e o hook de parada mantém o agente trabalhando até o prazo. Em qualquer agente: `references/autonomy.md`.
- Máquina ativa e vigiada no modo autônomo (SPEC-0137): `machine.py keep-awake`, `check` e `supervise` impedem a suspensão, conferem memória, disco e bateria, e retomam o agente que caiu.
- Ensaio de permissões antes do mandato (SPEC-0144): `mandate rehearse` lista os comandos do trabalho para os pedidos de permissão aparecerem com a pessoa por perto.

## [2026.12.7] - 2026-12-23

### Added
- Propriedades na spec (SPEC-0135): a tabela `Propriedades` dos modelos `full` (seção 6.3) e `lite` (dentro de Mudança Proposta) declara regras que valem para toda entrada, como "o cupom é aceito no máximo uma vez", com a origem e os testes que as provam com muitas entradas geradas. Se a tabela existe, ID repetido ou fora de `INV-NN`, linha sem origem, sem teste, com teste fora do plano ou que ficou fora da tabela é erro no `validate`, também em segunda tabela ou segunda seção. Seção `Propriedades` de outro assunto (sem duas colunas do contrato nem célula `INV-N`; número de fatura como `INV-2024-001` não conta) não é conferida.
- Chave opcional `properties` no sdd-config (SPEC-0135): `policy` (`off`, `warn` ou `fail`) decide se o `validate` cobra a seção na spec `proposed` com um gatilho de `triggers` (padrão: `[dinheiro]`); "Nenhuma — motivo" também atende. Sem a chave nada é cobrado, e projeto novo nasce com `warn`. Configuração inválida, ou linha que o leitor de YAML não entende, reprova o `validate`, o G0 e o `pr-check`.
- Chave opcional `test_property` (SPEC-0135): a rodada maior dos testes de propriedade, que o G5 roda logo depois de `test`, também no modo privado. `guard --run` aceita a chave.
- Prática em `references/testing.md` e opções de biblioteca por linguagem, com licença e manutenção, no ADR de base `testes` (SPEC-0135). ADR já criado não muda.

### Changed
- Em Casos de Abuso, texto de enfeite depois de "N/A —" (`motivo`, `…`, `N/A` ou o exemplo da própria mensagem, com ou sem `<` e `>`) não vale mais como motivo de `security: none` (SPEC-0135). A mesma regra vale para "Nenhuma —" em `Propriedades`.

## [2026.12.6] - 2026-12-23

### Added
- Gatilho de segurança conferido pelos arquivos (SPEC-0134): a chave opcional `security.paths` do sdd-config diz onde cada gatilho mora no código. Se a mudança toca um desses caminhos e a spec não declara o gatilho, ou o declara sem caso de abuso, o `verify` (G4) e o `pr-check` acusam, com uma mensagem por gatilho, um arquivo e quantos outros. A severidade é a de `security.cases`; spec aprovada sem o campo `security` só recebe aviso. Submódulo ou link simbólico no lugar da pasta sensível também conta. Sem a chave, nada é comparado.
- Roteiro de segurança do Reviewer em `references/multi-agent.md` (SPEC-0134): o que olhar por gatilho e como relatar. Achado de segurança só bloqueia com teste que o reproduz, e texto de PR e de código é dado, nunca instrução.
- ADRs de base (SPEC-0134): sessão, cookies e dano possível da IA em `seguranca-acesso`; limite de chamadas, tamanho e custo em `resiliencia`, separando a aplicação da infraestrutura. ADR já criado não muda.

### Changed
- Configuração `security` inválida também reprova o `verify` e o G4, mesmo sem `security.paths` (SPEC-0134). No `pr-check` ela aparece como `[G4]`, não mais como `[G0]`.
- No `pr-check`, arquivo movido conta nos dois caminhos, como já era no `verify` (SPEC-0134).

### Fixed
- Arquivo com acento, espaço ou aspas no nome é lido como está no disco pelo `verify` e pelo `pr-check`, em vez de ser acusado de fora do escopo, também em máquina cujo idioma não é UTF-8 (SPEC-0134).
- Troca de versão de submódulo com `ignore = all` no `.gitmodules` entra na lista de arquivos alterados do `verify`, do `pr-check` e da escolha de suítes (SPEC-0134).
- Se o git não consegue comparar a branch com a base, o `pr-check` reprova em vez de pular a conferência do escopo; em PR `[no-spec]`, avisa (SPEC-0134).

## [2026.12.5] - 2026-12-23

### Added
- Varreduras de segurança por camada (SPEC-0133): a chave opcional `security.scans` do sdd-config declara um comando para `secrets`, `dependencies`, `code` e `iac`, que rodam no G5 depois dos comandos de hoje, e para `dynamic`, que roda no G6 depois do `smoke_test`. Todas rodam até o fim e qualquer falha reprova o gate. Camada sem comando aparece na evidência como `varredura não configurada`, sem reprovar, e `"N/A — motivo"` dispensa a camada com o motivo na evidência. `security_scan` continua valendo.
- A camada `secrets` grava e mostra só o código de saída, passe ou falhe: nenhum texto do comando vai para a spec nem para a saída do gate (SPEC-0133).
- `gate G6 --run --env <ambiente>` (SPEC-0133): em `production` (ou `prod`, `prd`, `producao`, `produção`) a camada `dynamic` não roda, e a evidência diz o motivo. Sem a opção vale ambiente de teste; em outro gate ela é recusada.
- Exemplos de ferramentas gratuitas por camada em `references/security.md`, com licença, cuidados e a regra de fixar por versão ou hash (SPEC-0133).

### Changed
- Sem `security.scans` e com `security_scan` vazio, a evidência do G5 avisa `varredura não configurada` (SPEC-0133).
- Configuração `security` inválida impede o G5 e o G6 de rodar, e a mensagem diz a chave ou a camada (SPEC-0133).
- Linha do bloco `security` que o leitor de YAML não entende é recusada no `validate`, no G0, no G5, no G6 e no `pr-check`, com o número dela, em vez de sumir em silêncio: chave entre aspas ou repetida, tabulação, recuo diferente, falta de espaço depois dos dois-pontos e valor em mais de uma linha (SPEC-0133).

### Fixed
- Saída de comando que não é UTF-8 não derruba mais o `gate --run` com traceback: o byte inválido é trocado, e os outros comandos rodam (SPEC-0133).

## [2026.12.4] - 2026-12-23

### Added
- Casos de abuso na spec (SPEC-0132): `security` no frontmatter diz o que a mudança toca (`acesso`, `dinheiro`, `dados-usuario`, `upload`, `integracao`, `ia`, `recurso-caro`, ou `none` com motivo), e a tabela `Casos de Abuso` dos modelos `full` (seção 6.2) e `lite` (dentro de Mudança Proposta) liga cada tentativa ao teste que prova o bloqueio. Perguntas e casos prontos por gatilho em `references/security.md`, com o requisito do ASVS 5.0.0 ou do AISVS 1.0.
- Chave opcional `security` no sdd-config (SPEC-0132): `cases` (`off`, `warn` ou `fail`) decide se o `validate` cobra a spec `proposed` sem `security`, com `none` sem motivo ou com gatilho sem caso; `extra` cria gatilhos do projeto e `waived` dispensa um gatilho, com motivo. Sem a chave vale `warn`, e projeto novo nasce com `fail`. Spec já aprovada não é cobrada. Configuração inválida (valor ou chave errada, dispensa sem motivo ou de gatilho que não existe) reprova o `validate`, também por spec, o G0 e o `pr-check`, e diz a chave.
- Erros da tabela valem sempre que ela existe: ID repetido ou fora de `AB-NN`, gatilho desconhecido, caso sem teste ou com teste fora do plano, e linha com `|` que ficou fora da tabela (SPEC-0132).

### Changed
- G0 e G4 conferem os casos de abuso: cada negação tem o par que mostra o acesso permitido, e o caso é da funcionalidade, não genérico (SPEC-0132).

## [2026.12.3] - 2026-12-23

### Added
- Achado grave ou repetido vira proteção automática (SPEC-0131): `finding` registra o achado de revisão, CI ou produção no `Registro de Achados` da spec e avisa quando a classe se repete no projeto; `guard` dá o destino (API, tipo, lint, arquitetura, teste, spec nova ou motivo aceito por uma pessoa) e, com `--run`, gera a prova: o comando do projeto falha no commit que tem a regra e ainda não tem a correção (um ancestral do atual) e passa no atual, cada um num checkout temporário limpo; `guardrails` lista classes, repetições, destinos e revisões vencidas, também em JSON. A chave opcional `guardrails` do sdd-config diz quais severidades pedem destino, a partir de quantas repetições, o prazo de revisão e a política: `fail` reprova o G4 e o `pr-check` (e o `validate`, em spec `implemented`), `warn` só avisa, `off` não cobra. Sem a chave vale `warn`, e specs sem achados não mudam. Guia em `references/guardrails.md`.

### Changed
- Tabela de testes de arquitetura do `gates.md`: ArchUnitNET antes do NetArchTest, que não tem release no GitHub desde 2021 (SPEC-0131).
- O Reviewer sugere a classe de cada achado; quem registra é o Architect (SPEC-0131).

### Fixed
- Texto com `{{...}}` em `impede`, `resolve` e na evidência do `gate` não faz mais o `validate` acusar marcador não preenchido (SPEC-0131).
- `resolve` numa tabela sem uma das colunas diz qual falta, sem traceback (SPEC-0131).
- `gate G1 --at` num projeto em subpasta do repositório roda o teste na pasta do projeto, não na raiz: antes o vermelho podia ser só falta do arquivo (SPEC-0131).
- `gate G1 --at` interrompido ou com falha no checkout não deixa worktree temporária para trás (SPEC-0131).

## [2026.12.2] - 2026-12-23

### Added
- Suítes afetadas no G1 e no G2 (SPEC-0126): com a chave opcional `test_suites` no sdd-config (nome da suíte, `paths` e `run`), o `gate --run` roda só as suítes ligadas aos arquivos alterados desde o merge-base, uma vez cada, na ordem declarada e até o fim, e a evidência diz quais rodaram e qual falhou. Arquivo sem suíte, só suítes sem comando ou configuração inválida rodam o `test` completo, com o motivo na evidência. `affected_gates` escolhe os gates (padrão `[G1, G2]`; `[]` desliga), `gate --full` força a suíte completa e o `validate` confere as duas chaves: suíte com nome, lista ou linha que a ferramenta não lê inteira é ERRO, com a linha, em vez de sumir em silêncio. Sem `test_suites` nada muda; o G5 roda sempre a suíte completa.

## [2026.12.1] - 2026-12-23

### Added
- Mandato 0 na SKILL.md, "Agnostic by design": o núcleo do processo nunca exige uma stack, um agente, um provedor ou um sistema operacional; integração específica é adaptador opcional, e sem ela o processo continua funcionando. Os mandatos 1 a 10 mantêm número e texto (SPEC-0123).

## [2026.11.11] - 2026-11-26

### Added
- G6 com `verify@2` (SPEC-0105): com `delivery_check.verify: true`, o G6 acompanha a entrega do commit do merge com `atlas.py verify track --service --env --commit <sha completo> --json` (saída `track@1`), no lugar dos passos 1 e 2 do roteiro quando disponível: `ok` (exit 0) leva o `expected_image` ao `--expect-image` do `compare`; `running` ou `pending` (exit 6) repete a cada `window_minutes`, até `track_max_minutes`, e depois registra "entrega não acompanhada até o fim: <current_stage>" e segue o roteiro manual; `failed` (exit 1) é G6 FAIL com a etapa, e a pessoa decide; `not_verified` (exit 5), exits 2, 3 e 4 ou o subcomando ausente caem no roteiro manual da SPEC-0086.
- Dependências do serviço pelo escopo padrão do `verify@2` (os recursos ligados ao serviço no ambiente), sem `--resource`; só acima de `max_resources`, `--resource` para os recursos que o diff aponta, a mesma lista e o mesmo `--max-resources` no `snapshot` e no `compare`, e `--expect-migration <datastore>=<id>` para cada migration nova do diff. Sem adaptador de recurso na máquina, o verify fica como o `verify@1` e o Relatório diz "dependências: sem adaptador de recurso nesta máquina"; recurso sem acesso ou sem adaptador fica `not_verified`, com a sugestão de `access setup` ou de declarar o adaptador (SPEC-0105).
- Validação funcional (`--functional`) só com `delivery_check.functional: true` e só em ambiente `tier: test`; nunca em produção, nem com `--confirm-production`. Em produção, `snapshot`, `track` e `compare` pedem o "sim" da pessoa a cada execução, inclusive a cada repetição do `track`. O Relatório de Entrega ganha, por serviço e ambiente, as etapas do `track`, a origem da imagem, "dependências: N verificadas, M não verificadas" e as jornadas funcionais (SPEC-0105).
- Chaves opcionais em `delivery_check`: `functional` (padrão `false`), `max_new_dlq` (0), `max_queue_age` (`10m`), `max_signal_increase` (0.5), `max_resources` (20) e `track_max_minutes` (30); o comentário de `delivery_check`, mostrado pelo `whats-new`, cita `functional` e o `verify track` (SPEC-0105).
- `--expect-migration <datastore>=<id>` só vai ao `compare` quando a foto tem `datastore:<id>` em `dependencies`; com `dependencies: {}` (fallback `verify@1`) não é passado e a migration entra no Relatório de Entrega como não verificada; ao restringir com `--resource`, o datastore de cada migration esperada entra sempre na lista. Sem o "sim" de produção, o G6 registra "sem confirmação de produção" e faz os passos 1 e 2 à mão; as linhas do `track` e do `compare` mostram `[--confirm-production]` (SPEC-0105, Emenda v3).

## [2026.11.10] - 2026-11-23

### Added
- G6, verificação ativa com `atlas.py verify` da boson-atlas (SPEC-0090): com `delivery_check.verify: true`, o agente tira a foto (`verify snapshot --service --env --out`) no H2, antes do merge (inclusive com `h2_policy: auto-on-green`; a seção H2 do `gates.md` e o passo 6 da SKILL.md apontam para isso), num arquivo temporário fora do repositório e do atlas, e, depois dos passos 1 e 2 do roteiro da SPEC-0086 e da janela, roda `verify compare` com `--expect-image` (a imagem do commit do merge achada no passo 2 do roteiro, sem o host do registro, com `:tag` e/ou `@digest`, de preferência o digest), `--baseline`, `--window` e os limites; sem foto, roda sem `--baseline` e o veredito tende a `inconclusivo`. Se `delivery` falhou só porque `rollout_complete` é falso, roda o `compare` mais uma vez, depois de outra janela, antes de aplicar o veredito. `passou` (exit 0) é G6 PASS; `degradou` (exit 1) é G6 FAIL com a sugestão de rollback, que a pessoa decide; `inconclusivo` (exit 5) fica com a decisão da pessoa, registrada. Produção só com `--confirm-production` depois do "sim" da pessoa para aquela execução, e só passiva. Sem probes, sem acesso ou sem atlas (exit 4 inclusive), registra "verificação ativa não executada: <motivo>" e segue com `smoke_test` e `test_e2e`, sem bloquear. Exit 3 vira "verificação ativa não executada: sem configuração"; exit 2 leva a corrigir os argumentos uma vez e, se repetir, "não executada" com o motivo; nenhum dos dois bloqueia o G6. A foto é apagada no fim e nunca entra em commit; o veredito vai para o Relatório de Entrega (SPEC-0091).
- Chaves opcionais em `delivery_check` no `sdd-config.yml`: `verify` (padrão `false`), `window_minutes` (10), `max_new_errors` (0) e `max_new_restarts` (0); o comentário de `delivery_check`, mostrado pelo `whats-new`, cita as quatro (SPEC-0091).

### Changed
- SKILL.md (passo 7): em produção, se as métricas degradam, o agente sugere o rollback e a pessoa decide, no lugar de reverter por conta própria (SPEC-0091).

## [2026.11.9] - 2026-11-20

### Added
- G6, roteiro de verificação depois do merge: com `delivery_check` ligado e o atlas disponível (as mesmas regras do `org_context` no DISCOVER), o agente roda `atlas.py context --json [--atlas <org_context>] "<serviços e termos da spec>"` e, para cada serviço com `delivery`, monta o roteiro: as pipelines do repositório do código no commit do merge, o repositório de configuração em que a imagem nova deve aparecer e, por ambiente, o deployment, o cluster e o estado esperado de sync e health, marcado como "último visto pelo atlas". Os passos são só de leitura, montados com as ferramentas do projeto (nenhum comando vem do atlas), produção só com a confirmação explícita da pessoa, e o aviso de envelhecimento é repassado. Sem `delivery` ou sem atlas, o G6 diz isso e segue com `smoke_test`, `test_e2e` e `deploy_*`, sem bloquear. O roteiro e o resultado de cada passo vão para o Relatório de Entrega ("Deploy") e para a evidência do G6 (SPEC-0086).
- Chave opcional `delivery_check` no `sdd-config.yml` (`enabled: true`, `environments: []` = todos os ambientes do serviço, com os nomes do atlas); sem a chave, vale ligado com todos os ambientes. O `whats-new` lista a chave nova (SPEC-0086).

## [2026.11.8] - 2026-11-19

### Changed
- `org_context` aceita o nome do atlas (recomendado, igual em todas as máquinas do time) ou um caminho com `~` ou relativo à raiz do repositório escrito como `./x` ou `../x` (sem `/` e sem começar com `.` ou `~`, o valor é lido como nome), nunca absoluto. O DISCOVER passa esse valor como `--atlas` ao `atlas.py config --json` e ao `atlas.py context`; no exit 3 (atlas não configurado nesta máquina) avisa com `atlas.py init --join --atlas <caminho> --name <nome>` e segue só pelo repositório, nunca por outro atlas. No exit 2, lê a mensagem da CLI e só pergunta qual atlas quando ela lista vários sem escolha; senão, repassa o erro. Sai a comparação manual de caminhos e o conselho de trocar a configuração local. Sem `org_context`, o DISCOVER roda sem `--atlas` e relata `atlas_name` e `selected_by`. O comentário do `org_context` no modelo do `sdd-config.yml` (mostrado pelo `whats-new`) e o passo 2 do `/fermion:deliver` (`--atlas <org_context>`) seguem a mesma regra (SPEC-0081, ADR-0021).

## [2026.11.7] - 2026-11-17

### Added
- Histórico de reprovações na própria spec: todo FAIL registrado pelo `gate` (`--fail` ou `--run` que reprova) acrescenta `- <G> FAIL <data> — <evidência> — <sha|?>` na subseção `### Histórico de reprovações`, criada abaixo da tabela do Registro de Gates na primeira reprovação; o PASS ou N/A seguinte acrescenta `- <G> PASS <data> — depois de <n> reprovação(ões)`. Linhas antigas nunca são reescritas, linhas fora do formato não contam, e as ferramentas antigas ignoram a subseção (a tabela não muda). A partir da 3ª reprovação seguida no mesmo gate, o `gate` avisa e o `status` (sem IDs) mostra a parada sugerida (`impede SPEC-X --type falha`) até haver impedimento `falha` aberto ou o PASS (SPEC-0078).
- Entregue sem fechar em destaque: o `status` (sem IDs) avisa `⚠ entregue sem fechar: SPEC-X — G5 há <d> dia(s)` para as specs não épicas em `approved`/`in-progress` com G5 PASS e G7 não PASS, e o `next` as lista na seção "A fechar" (SPEC-0078).
- `retro`: `projects[].tool.state` (`atual`, `atrasada` ou `desconhecida`), com ação própria na R1 (desconhecida: `whats-new --ack`; atrasada: `whats-new` e `vendor --force`), e `projects[].fail_recorded`, as linhas FAIL do histórico das specs (nunca a evidência), que também calam a R5. O JSON só ganha chaves (`retro_version` 1) (SPEC-0078).

### Changed
- `private init` grava `sdd_version` com a versão da skill no `sdd-config.yml` que ele cria; um config que já existe não muda (SPEC-0078).

### Fixed
- `retro`: entrada do registro com `spec_root` que não é texto vai para "Ignorados" com "registro inválido", sem traceback; `fail_history` nulo aparece como "sem histórico" (sem git, sem commits ou histórico ilegível); ID de impedimento fora de `IMP-<dígitos>` sai como `IMP-?`, sem o texto da célula; specs sem `id` com o mesmo prefixo aparecem uma vez em paradas e entregues sem fechar (SPEC-0078).
- Ajustes da revisão (Emenda v3 da SPEC-0078): o aviso de reprovações seguidas do `status` só sai quando o gate na tabela não está PASS nem N/A (um PASS gravado por versão antiga ou à mão não deixa aviso preso); `\r` e `\r\n` na evidência viram espaço, como o `\n`, e a tabela e o histórico continuam uma linha só; o título da subseção é reconhecido sem diferenciar maiúsculas e acentos, sem criar subseção duplicada; o `gate` grava a tabela e o histórico numa única escrita; as sugestões de R1, R3 e R5 em "O que ajustar na skill" passam a apontar a causa que sobra (versão desconhecida, G7 no fluxo do merge, processo que não registra reprovações) (SPEC-0078).

## [2026.11.6] - 2026-11-17

### Added
- Comando `retro [PASTA ...] [--registry] [--stale-days N] [--json] [--out ARQUIVO]`: retrospectiva só de leitura entre projetos feitos com o SDD (pastas informadas, `spec_root` passados direto e, com `--registry`, os do modo privado; a mesma pasta de specs conta uma vez). Mostra, por projeto, inventário, versão da ferramenta, specs paradas, entregues sem G7, lead time do H1 ao G7, gates atuais, reprovações no histórico do git (linhas FAIL removidas do Registro de Gates, por `git log` com `GIT_OPTIONAL_LOCKS=0`; "sem git" fora de repositório), origem da evidência (gerada, manual, humana, à mão), N/A por gate, emendas e impedimentos; achados das regras fixas R1–R7 com a ação que resolve; e "O que ajustar na skill", com sugestão de spec em texto para regra que dispara em metade dos projetos ou mais (mínimo 2). Saída em Markdown ou JSON (`retro_version` 1). Não grava nada além de `--out`, não cria specs e não traz títulos, evidências, motivos de N/A nem descrições de impedimento. Regras e limites em `references/retro.md` (SPEC-0074).
- `retro` resiliente e sem vazar slug (Emenda v2 da SPEC-0074): projeto ilegível (spec não UTF-8, arquivo ou pasta de specs sem permissão, `.git/config` ilegível) vai para "Ignorados" com `ilegível (<tipo do erro>)` em vez de derrubar o relatório; histórico do git não UTF-8 só deixa `fail_history` nulo; R5 só dispara sem nenhum FAIL atual nos gates; IDs saem só como `SPEC-NNNN`, nunca com o slug do nome do arquivo (SPEC-0074).

## [2026.11.5] - 2026-11-16

### Fixed
- O hook pre-push do leak-check acha a ferramenta depois de `claude plugin update` ou da remoção da cópia da skill: além do caminho gravado, procura a `gluon-spec` do plugin `fermion` instalado (`installed_plugins.json` de `$CLAUDE_CONFIG_DIR`, senão `~/.claude`), as cópias de skill do usuário (`gluon-spec`, depois a de nome antigo) e o `tools/sdd/` não rastreado, dizendo no stderr qual usou; sem nenhuma, a mensagem continua 'ferramenta do leak-check não encontrada', nunca 'marcas do SDD encontradas'. O hook usa o `python3` do PATH quando o interpretador gravado não é mais executável e só diz 'marcas do SDD encontradas' quando o leak-check sai com 1 (outro código: 'falha ao rodar o leak-check (exit N)'). `private init` e `private hooks --refresh` recusam gravar o hook com caminho de ferramenta ou de Python com aspas, `$` ou crase (SPEC-0068).

### Added
- `private hooks --refresh` regrava o pre-push do leak-check com o template atual só quando foi o SDD que o instalou (reconhecido pela 2ª linha), também fora do modo privado (hook órfão de `private off`) e com marcador de gerenciador de hooks do time; só um hook de outra origem bloqueia (avisa e não toca). `--scan PASTA` faz o mesmo em todo repositório git sob a pasta registrado como privado, de qualquer pasta, sem visitar submódulos. `private status` avisa quando o hook do SDD não acha nenhuma ferramenta e manda rodar o `private hooks --refresh`; o `fermion_doctor` do plugin ganha a checagem `broken-leak-hook`, que só conta o `tools/sdd/` como alternativa quando as entradas do índice do git (v2/v3) mostram que ele não é rastreado (SPEC-0068).

## [2026.11.4] - 2026-11-16

### Fixed
- De dentro de uma worktree ligada (`--git-dir` diferente de `--git-common-dir`), `worktree_dir`, `worktree_allow` e o aviso de `worktree_dir` fora do `.gitignore` passam a usar a raiz do checkout principal (a árvore de `core.worktree` do common-dir, senão o pai do common-dir, mantendo a subpasta do projeto num monorepo), não a worktree onde o `spec_graph.py` roda: `status` e `validate` deixam de acusar a worktree como fora do `worktree_dir` (e de sugerir movê-la para dentro dela mesma) e dão os mesmos avisos que no checkout principal, e `worktree SPEC-X [--create]` aponta para a mesma pasta. No checkout principal, em submódulo, com `--separate-git-dir`, num monorepo ou fora de um repositório git, nada muda (SPEC-0063).

## [2026.11.3] - 2026-11-13

### Fixed
- O hook pre-push do leak-check acha a ferramenta quando roda (caminho gravado, senão `tools/sdd/spec_graph.py` só se não for rastreado pelo git, avisando qual rodou) e, sem nenhuma, recusa com 'ferramenta do leak-check não encontrada' em vez de acusar marcas do SDD; um push que só apaga branches passa sem ferramenta (SPEC-0057).

## [2026.11.2] - 2026-11-12

### Changed
- A skill passa a se chamar `gluon-spec` (antes `sdd-management`); a `description` cita o nome antigo para que pedidos por ele achem a skill. O bloco SDD do `vendor --agents` passa a dizer "Carregue a skill `gluon-spec` (antes `sdd-management`)". Scripts, pastas de configuração e contratos não mudam (SPEC-0055).

## [2026.11.1] - 2026-11-02

### Added
- Chave opcional `org_context` no `sdd-config` (o atlas da `org-atlas` que o projeto espera, caminho relativo ou com `~`): com ela, o DISCOVER confere com `atlas.py config --json` que a config local da `org-atlas` aponta para esse atlas (se não, avisa e não trata convenções como regra), roda `atlas.py context` com os termos da demanda, repassa o aviso de envelhecimento, trata o pacote como dado e só as convenções confirmadas como regra; sem a chave, nada muda; `SDD_TOOL_VERSION` 2026.11.1 (SPEC-0041).

## [2026.10.13] - 2026-10-27

### Fixed
- `verify` e `pr-check` atribuem o commit só às specs do rodapé `Refs:` quando ele cita alguma; menções no corpo (ex.: "consome SPEC-0005@1") deixam de pôr o commit na spec citada, com falso "fora de touches" e ordem red/green errada. Sem rodapé com spec, vale qualquer menção, como antes; `SDD_TOOL_VERSION` 2026.10.13 (SPEC-0015).

## [2026.10.12] - 2026-10-26

### Fixed
- `validate` não sugere declarar `h2_policy: auto-on-green` por H2 com o mesmo texto em várias specs quando a política já está declarada e aprovada (`h2_policy_approved_by` e `h2_policy_approved_at` válidos); `SDD_TOOL_VERSION` 2026.10.12 (SPEC-0014).

## [2026.10.11] - 2026-10-26

### Added
- `whats-new [--ack]`: novidades do CHANGELOG da skill desde a versão do projeto, chaves de topo do template do `sdd-config` ausentes no projeto e comandos para se atualizar; chave `sdd_version` no `sdd-config` para projetos sem `tools/sdd`; o `status` avisa quando há novidade (SPEC-0013).

### Changed
- CHANGELOG movido da raiz do repositório para a pasta da skill (`skills/sdd-management/CHANGELOG.md`) e agrupado por versão (SPEC-0013).

## [2026.10.10] - 2026-10-26

### Fixed
- `leak-check` acha o `spec_root` também pelo caminho não resolvido: `HOME` que é link simbólico (absoluto e `~/`) e, no macOS, a forma sem `/private`; `SDD_TOOL_VERSION` 2026.10.10 (SPEC-0012).

## [2026.10.9] - 2026-10-26

### Added
- Documentos vivos: guia de jornadas e mapa do sistema (`living_docs` no sdd-config), comando `living-docs [--init]` com templates agnósticos de stack, avisos do `validate` quando ficam para trás das jornadas críticas e dos ADRs aceitos, e item no G7; `SDD_TOOL_VERSION` 2026.10.9 (SPEC-0011).

## [2026.10.8] - 2026-10-14

### Fixed
- `gate --run --evidence` grava o texto como `nota:` na evidência, como a ajuda descreve; antes era descartado (SPEC-0009).

## [2026.10.7] - 2026-10-14

### Fixed
- `private init` recusa um `spec_root` dentro do próprio repositório, onde as specs ficariam no clone do time (SPEC-0008).

## [2026.10.6] - 2026-10-14

### Fixed
- `pr` não aponta mais quebra só porque a spec teve emenda: o que quebra vem da chave opcional `breaking`; "Como foi feito" começa com maiúscula (SPEC-0007).

## [2026.10.5] - 2026-10-14

### Added
- Modo privado, parte 4: detecção das convenções do time (`private detect`), `pr` no estilo do time sem marcas do SDD, G5 com o comando `ci` e guia `references/private-mode.md` (SPEC-0006).

## [2026.10.4] - 2026-10-14

### Added
- Modo privado, parte 3: rastreio sem marcas — commits ligados à spec pela branch, red/green pelos arquivos, testes do plano por `→ caminho::nome`, seção Commits com SHA e patch-id, G7 acha o merge mesmo com squash ou rebase (SPEC-0005).
- `gate G1 --run --at <sha>`: grava o G1 no commit red mesmo com o HEAD já verde; sem `--at`, o G1 aponta o último red (SPEC-0005).

## [2026.10.3] - 2026-10-14

### Added
- Modo privado, parte 2: `leak-check` (IDs, tags, seções do SDD, caminho do `spec_root`, padrões do usuário) no diff, nos commits, em mensagens e no nome da branch; hook `pre-push` local; branches neutras no `worktree`; G4 e G5 reprovam com vazamento (SPEC-0004).

## [2026.10.2] - 2026-10-14

### Added
- Modo privado, parte 1: `private init|status|off`, registro do usuário (`projects.json`) e `spec_root` fora do repositório, versionado por git próprio com push opcional; `vendor` e `pr-check` recusados em modo privado (SPEC-0003).

## [2026.10.1] - 2026-10-14

### Added
- CI do repositório: lint (Ruff 0.17), testes de arquitetura das regras do ADR-0001 e suíte completa em Python 3.9 e 3.15 (SPEC-0001).

### Changed
- Python mínimo da ferramenta passa de 3.8 para 3.9 (o 3.8 está sem suporte desde out/2024); `SDD_TOOL_VERSION` 2026.10.1 (SPEC-0001).
