---
id: SPEC-0121
title: "photon-brain: guia para guardar cursos de plataformas de membros"
tier: lite
type: feature
user_facing: false
status: implemented
created: 2026-12-17
parent:
depends_on: []
consumes_contract: []
touches: [skills/photon-brain/references/course-platforms.md, skills/photon-brain/SKILL.md, skills/photon-brain/CHANGELOG.md, skills/photon-brain/tests/test_course_platforms_instructions.py, .claude-plugin/plugin.json]
adrs: [ADR-0007]
external: []
size: S
approved_by: thomas
approved_at: 2026-12-17
---

# SPEC-0121 — photon-brain: guia para guardar cursos de plataformas de membros

<!-- Tier lite: bug fix ou mudança pequena, um módulo, sem mudança de contrato público, tamanho S. type: feature | feature | refactor. user_facing: true se o defeito aparece numa jornada do usuário (o teste de regressão deveria ser E2E). Se qualquer condição falhar, use o tier full. Substitua todos os marcadores com chaves duplas. -->

## 1. Problema
A photon-brain guarda vídeo do YouTube, vídeo local, áudio e PDF (`references/processors.md`, `references/store-flow.md`), mas não diz como guardar um **curso comprado numa plataforma de membros**. Nessas plataformas o vídeo fica atrás do login, num player com link assinado. Em 2026-12 o thomas guardou dois cursos assim:
- "Cozinha de Panela Só", na Cademi com o player ScaleUp: 114 aulas, 8 PDFs e 655 cartões no Anki;
- "Pilotagem Urbana", no Hotmart Club com o player da Hotmart: 48 aulas e 188 cartões.

O caminho foi descoberto na conversa, por tentativa. Hoje, a cada curso novo, o agente precisa redescobrir:
- onde está o link do vídeo em cada player;
- que referer o download exige;
- como transcrever sem estourar a GPU;
- quais regras de segurança valem: login, links assinados e dados pessoais nos PDFs.

**Esperado:** a skill traz um guia com o passo a passo e as regras. O agente segue o guia, e o resultado é o mesmo em qualquer máquina e sessão.

## 2. Causa Raiz
Falta documentação. As referências da skill cobrem só fontes abertas: o YouTube por legenda, e arquivo local por Whisper ou pdftotext. Não há orientação para:
- conteúdo autenticado;
- player embutido com HLS assinado;
- curso inteiro, com dezenas de aulas e notas em lote.

Nenhum código do `brain.py` está errado: o `ingest --text-file`, o `new-note --type lecture`, o `relate` e o `index` já bastam.

## 3. Mudança Proposta
Muda só a documentação da skill. O `brain.py` não muda, nem a `BRAIN_VERSION` (ADR-0007: mudança só de documentação não sobe a versão do script).

1. **Novo `skills/photon-brain/references/course-platforms.md`**, um guia de "guardar um curso de plataforma de membros". Seções:
   - **Quando usar e limites:** só cursos que a pessoa comprou, para estudo pessoal; nada é redistribuído. O vault e os arquivos ficam no provedor dela.
   - **Regras de segurança:**
     - o login é sempre feito pela própria pessoa, no navegador dela; o agente nunca digita senha;
     - pegar os links do player só com autorização explícita da pessoa no chat;
     - link assinado e token nunca aparecem no chat nem em nota; ficam num arquivo de trabalho com permissão 600, apagado no fim;
     - CPF, e-mail e outros dados pessoais impressos nos PDFs (marca d'água) são removidos do texto extraído antes de entrar no vault;
     - senha padrão que a plataforma envia por e-mail não é repetida; o agente sugere à pessoa trocá-la.
   - **Passo 1, mapear as aulas:** no navegador da pessoa já logada, listar módulos e aulas, com título, ordem, página e o embed do player. A saída vai para um manifesto. Quando a ferramenta do navegador bloqueia saída com token, os dados saem por download de arquivo (Blob). O Chrome permite um único download automático por site; os seguintes pedem um clique real.
   - **Passo 2, baixar, por player:**
     - **ScaleUp (Cademi):** a página do embed, pedida com o Referer do site do curso, traz `<meta id="hls-prefetch-url">` com o `.m3u8`.
     - **Hotmart (Hotmart Club):** a página do embed `cf-embed.play.hotmart.com`, pedida com Referer `https://hotmart.com/`, traz `__NEXT_DATA__` com `mediaAssets[].url`.
     - Nos dois, o `yt-dlp` baixa com `--referer` do player, até 1080p.
     - Os vídeos vão para uma pasta temporária fora de `/tmp` (por exemplo `~/.cache/<curso>-staging`), apagada no fim.
     - Anexos em PDF: baixados pelo clique da pessoa, ou por um clique real do agente.
     - Aula sem vídeo é registrada como vazia, sem nota.
   - **Passo 3, transcrever:**
     - modelo de comando do `faster-whisper` na GPU: `large-v3`, `int8_float16`, VAD, idioma do curso;
     - instalação sem tocar no sistema, via `uv` com as bibliotecas CUDA;
     - áudio passado como array (wav 16 kHz mono do `ffmpeg`);
     - saída com `[mm:ss]`, rodando em segundo plano, um vídeo por vez.
   - **Passo 4, notas por aula:**
     - subagentes escrevem os corpos a partir de um brief: Summary, pontos-chave com `[mm:ss]`, prática e Questions;
     - o agente principal roda o `ingest --kind video --no-process --text-file` e o `new-note --type lecture --source`, em série;
     - wikilink para título com `:` ou `?` usa `[[arquivo|título]]`, porque o nome do arquivo perde esses caracteres.
   - **Passo 5, síntese:** nota de visão geral do curso, um guia prático em passo a passo e `relate` com as notas que já existem. Depois rodar `index` e `lint --only broken-link`.
   - **Passo 6, Anki (opcional):**
     - baralho gerado das seções Questions com `genanki` (guid estável por curso, aula e pergunta);
     - importar com o Anki fechado, sem agendamento;
     - reabrir para sincronizar e conferir no AnkiWeb;
     - o `.apkg` é guardado pelo `ingest`.
   - **Passo 7, conferir e limpar:**
     - `rclone check` dos arquivos e do vault no provedor;
     - apagar a pasta temporária e os arquivos com links assinados;
     - fechar as abas abertas pelo agente.
2. **`SKILL.md`:** na lista de referências, uma frase apontando `references/course-platforms.md` para "curso de plataforma de membros (Hotmart, Cademi)".
3. **`CHANGELOG.md` da skill:** entrada `Added` em `[Unreleased]` citando SPEC-0121.
4. **`.claude-plugin/plugin.json`:** `version` maior que a da `main` (SPEC-0056), para o `claude plugin update` trazer o guia.

**Não muda:**
- `brain.py`, os processadores e o `brain-config.yml`; nenhum comando novo.
- O guia não traz script de download nem o automatiza: são orientações e modelos de comando, como em `processors.md`.

**Padrão seguido:** `references/processors.md` (modelos de comando com a versão e a data da conferência) e o teste `tests/test_processors_instructions.py` (SPEC-0022), que confere por texto o que a referência precisa conter.

**Rollback:** revert do commit.

**Depois do merge:** atualizar o plugin `fermion` na conta do thomas (`claude plugin marketplace update fermion-lab` + `claude plugin update fermion@fermion-lab`) e conferir que o cache instalado traz `references/course-platforms.md` (pedido do thomas em 2026-12-17).

**Outras ocorrências:** Nenhuma.

## 4. Plano de Testes (TDD)
- Caracterização: N/A — só arquivos novos de documentação; o restante da suíte já cobre o `SKILL.md` e o CHANGELOG.
- **UT-01** — Dado `references/course-platforms.md`, quando o teste lê o arquivo, então ele tem:
  - as seções dos dois players: ScaleUp com `hls-prefetch-url` e Hotmart com `__NEXT_DATA__`/`mediaAssets`;
  - `yt-dlp` com `--referer`;
  - o modelo do `faster-whisper`, com versão e data da conferência (AAAA-MM-DD);
  - `ingest` com `--text-file` e `new-note --type lecture`.
- **UT-02** — Dado o mesmo arquivo, quando o teste procura as regras de segurança, então encontra cada uma:
  - login feito pela pessoa;
  - autorização explícita antes de pegar os links;
  - link assinado nunca no chat e apagado no fim;
  - só conteúdo comprado pela pessoa;
  - remoção de CPF e dados pessoais do texto extraído.
- **UT-03** — Dado o `SKILL.md`, quando o teste procura a lista de referências, então ela cita `references/course-platforms.md`.
- Integração/E2E: N/A — não há comportamento executável novo; o guia descreve o uso de comandos já cobertos (SPEC-0022, SPEC-0016). A versão do plugin é conferida pela CI (`check_plugin_version.py`, SPEC-0056).

## 5. Questões em Aberto
Nenhuma.

## 6. Aprovação (H1)
Registrada no frontmatter (`approved_by`, `approved_at`) somente depois que o humano responder "Aprovado".

## 7. Checklist de Implementação
**Fase 1: Guia**
- [x] Red: escrever UT-01, UT-02, UT-03 em `tests/test_course_platforms_instructions.py` com a tag `SPEC-0121:<ID>` e confirmar que falham (guia e ponteiro inexistentes)
- [x] Green: `references/course-platforms.md`, ponteiro no `SKILL.md`, CHANGELOG `[Unreleased]` e `version` do plugin
- [x] Validar: suíte da photon-brain + arquitetura (G2/G3)

**Fase final: Integração, entrega e documentação**
- [x] Review independente (G4)
- [x] PR + CI verde (G5) e aprovação (H2)
- [x] Deploy: N/A (skill distribuída pelo plugin) — atualizar o plugin na conta do thomas depois do merge
- [x] Relatório de Entrega e CHANGELOG (G7)

## 8. Registro de Gates
<!-- Status: PENDING | PASS | FAIL | N/A. PASS e N/A exigem evidência. -->
| Gate | Status | Evidência | Data |
|---|---|---|---|
| G0 Spec | PASS | validate: 0 erro(s) — 247f4a3 | 2026-12-17 |
| G1 Red | PASS | verify G1: PASS; `python3 -m unittest discover -s skills/gluon-spec/tests && python3 -m unittest discover -s skills/photon-brain/tests && python3 -m unittest discover -s skills/boson-atlas/tests && python3 -m unittest discover -s skills/neutrino-vault/tests && python3 -m unittest discover -s tests/plugin && python3 -m unittest discover -s mcp/tests` exit 1 (red: FAILED (failures=3, skipped=1)) — 0de4d9e | 2026-12-17 |
| G2 Green | PASS | test exit 0 (OK); lint exit 0 (All checks passed!) — ce0baef | 2026-12-17 |
| G3 Arquitetura | PASS | arch_test exit 0 (OK) — 3e19d1c | 2026-12-17 |
| G4 Review | PASS | verify G1+G4: PASS; revisão: APPROVED (Reviewer independente, 2ª rodada: 2 major + 2 minor + 3 nit corrigidos em be5ec2e, 2d82894; nit do CPF em 49a4a05) — 51446a2 | 2026-12-17 |
| G5 Integração & CI | PASS | test exit 0 (OK); arch_test exit 0 (OK) — 1f07b69 | 2026-12-17 |
| H2 Integração aprovada | PASS | aprovado por thomas | 2026-12-17 |
| G6 Deploy | N/A | skills distribuídas por cópia e pelo plugin, sem deploy — mesmo critério da SPEC-0017; atualização do plugin na conta do thomas depois do merge | 2026-12-17 |
| G7 Pronto & Docs | PASS | Relatório de Entrega e Definição de Pronto: ok — 5d2ff40 | 2026-12-17 |

### Histórico de reprovações
- G2 FAIL 2026-12-17 — test exit 0 (OK); lint exit 1 (4 unsafe fixes available with `--fix --unsafe-fixes`.) — 49a4a05
- G2 PASS 2026-12-17 — depois de 1 reprovação(ões)

## 9. Registro de Impedimentos
<!-- Toda parada é registrada pelo Architect com `spec_graph.py impede` e fechada com `resolve` — não edite à mão. Tipos: spec (spec errada/incompleta → resolve com Emenda) | decisão (só o humano decide → resposta ou ADR) | trabalho (falta algo que exige código → SPEC-NNNN nova) | externo (acesso, ambiente, terceiro → ação tomada) | falha (3 FAILs seguidos no mesmo gate → diagnóstico e decisão). Com impedimento aberto a spec aparece como parada no INDEX e não pode ser fechada. -->
| ID | Aberto em | Fase/Gate | Tipo | Descrição | Tentativas | Responsável | Resolução | Fechado em |
|---|---|---|---|---|---|---|---|---|

## 10. Relatório de Entrega
<!-- Preenchido no CLOSE (G7). Para status implemented o validate exige tudo preenchido, todo teste do plano com PASS + evidência e a Definição de Pronto marcada. -->

### O que foi entregue
Guia `references/course-platforms.md` na photon-brain. Ele ensina a guardar um curso comprado numa plataforma de membros (Cademi com o player ScaleUp, Hotmart Club com o player da Hotmart) em 7 passos:
1. mapear as aulas no navegador da pessoa;
2. baixar o HLS com `yt-dlp --referer`;
3. transcrever com `faster-whisper` na GPU;
4. criar as notas por aula com `ingest --text-file` e `new-note --type lecture`;
5. fazer a síntese: visão geral e guia prático;
6. montar o Anki;
7. conferir e limpar.

O guia traz as regras de segurança:
- o login é feito pela pessoa;
- os links do player só são pegos com autorização explícita;
- link assinado nunca aparece no chat nem na linha de comando, e é apagado no fim;
- só conteúdo comprado;
- CPF e e-mail são removidos do texto extraído.

O `SKILL.md` aponta o guia.

### Como foi feito
- **Documentação:**
  - `references/course-platforms.md` novo, no padrão de `processors.md`: versão e data da conferência de yt-dlp 2026.12.06, faster-whisper 1.2.1 e genanki 0.13.1;
  - ponteiro no `SKILL.md`;
  - CHANGELOG da skill em `[Unreleased]`;
  - plugin 2026.12.4. O `brain.py` e a `BRAIN_VERSION` não mudam (ADR-0007).
- **Testes:** `tests/test_course_platforms_instructions.py` (UT-01 a UT-03), escritos por outro agente antes do guia. O UT-02 exige a negação antes do verbo e reprova textos com as regras invertidas.
- **Review (G4):** na 1ª rodada, CHANGES_REQUESTED. Os achados foram:
  - teste aceitava regra invertida;
  - clique injetado para liberar downloads;
  - URL assinada no argv;
  - limpeza de dados pessoais incompleta;
  - 3 nits.

  Tudo foi corrigido em be5ec2e, 2d82894 e 49a4a05, e a 2ª rodada deu APPROVED. O G2 reprovou uma vez no lint (ruff ISC004 no teste), corrigido em ce0baef.

### Prova de Correção
N/A — `type: feature`. Red em 0de4d9e (G1), green em 35a5e7c e seguintes (G2).

### Verificação
| Teste | Comportamento | Resultado | Evidência |
|---|---|---|---|
| UT-01 | guia com os dois players, yt-dlp --referer, faster-whisper com versão e data, ingest --text-file e new-note --type lecture | PASS | `test_course_platforms_instructions.py`; G2 PASS em ce0baef; G5 PASS em 1f07b69; G4 `verify` 3/3 |
| UT-02 | guia com as cinco regras de segurança; texto com as regras invertidas reprova | PASS | `test_course_platforms_instructions.py`; G2 PASS em ce0baef; G5 PASS em 1f07b69; G4 `verify` 3/3 |
| UT-03 | SKILL.md aponta references/course-platforms.md | PASS | `test_course_platforms_instructions.py`; G2 PASS em ce0baef; G5 PASS em 1f07b69; G4 `verify` 3/3 |

### Definição de Pronto
- [x] Teste de regressão falhou antes e passa depois da correção
- [x] Suíte completa, arquitetura e CI verdes (G2, G3, G5)
- [x] Review independente sem achados blocker/major (G4)
- [x] Padrão existente mantido
- [x] Disponível no ambiente-alvo via pipeline (G6)
- [x] Documentação/CHANGELOG atualizados quando aplicável (G7)
- [x] Outras ocorrências registradas como novas specs (ou nenhuma)

### Deploy
Sem deploy: a skill chega pelo plugin `fermion` 2026.12.4 depois do merge. Na mesma sessão, o plugin é atualizado na conta do thomas com `claude plugin marketplace update fermion-lab` e `claude plugin update fermion@fermion-lab`.

### Pendências
Nenhuma.

## 11. Emendas
<!-- Mudança em spec aprovada: uma linha por emenda, aprovada pelo humano. -->
| Versão | Data | Mudança | Motivo | Specs impactadas | Aprovado por |
|---|---|---|---|---|---|
