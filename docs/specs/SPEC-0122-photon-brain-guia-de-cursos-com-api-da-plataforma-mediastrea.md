---
id: SPEC-0122
title: "photon-brain: guia de cursos com API da plataforma, Mediastream, curso grande e liberação aos poucos"
tier: lite
type: feature
user_facing: false
status: implemented
created: 2026-12-18
parent:
depends_on: []
consumes_contract: []
touches: [skills/photon-brain/references/course-platforms.md, skills/photon-brain/SKILL.md, skills/photon-brain/CHANGELOG.md, skills/photon-brain/tests/test_course_platforms_instructions.py, .claude-plugin/plugin.json]
adrs: [ADR-0007]
external: []
size: S
approved_by: thomas
approved_at: 2026-12-18
---

# SPEC-0122 — photon-brain: guia de cursos com API da plataforma, Mediastream, curso grande e liberação aos poucos

<!-- Tier lite: bug fix ou mudança pequena, um módulo, sem mudança de contrato público, tamanho S. type: fix | feature | refactor. user_facing: true se o defeito aparece numa jornada do usuário (o teste de regressão deveria ser E2E). Se qualquer condição falhar, use o tier full. Substitua todos os marcadores com chaves duplas. -->

## 1. Problema
O guia `references/course-platforms.md` (SPEC-0121) foi escrito com dois cursos pequenos: 114 e 48 aulas, nas plataformas Cademi e Hotmart Club. Em 2026-12-17 e 18, o thomas guardou com ele uma pós-graduação inteira: a "Engenharia de Software em IA Aplicada", da UNIPDS/Anhanguera, no AVA da Platos com o player Mediastream, com 376 aulas, 43 materiais, cerca de 91 GB e 1.645 cartões. O guia não cobria o caminho, que foi descoberto de novo na conversa, por tentativa:

- **Mapeamento pela API da plataforma.** O AVA lista disciplinas, aulas e arquivos por uma API JSON que a própria página chama com os cookies da sessão. Chamar essa API de dentro da página logada é mais rápido e mais completo do que abrir aula por aula.
- **Player Mediastream** (`mdstrm.com/embed/<id>`). O `yt-dlp` tem extrator próprio para ele e só precisa do `--referer` do site do curso. Num item, a mídia não estava disponível na origem (403 no manifesto, 404 nos segmentos); como havia transcrição oficial em PDF, a nota foi feita dela.
- **Transcrição degenerada.** Com `condition_on_previous_text=True` (o padrão do `faster-whisper`), 37 aulas longas saíram com uma palavra por linha e trechos repetidos. Com `False`, saíram limpas. Foi preciso detectar as degeneradas, transcrevê-las de novo a partir do vídeo já guardado e reescrever a nota de fonte e a nota de aula.
- **Curso grande.**
  - 91 GB não cabem de uma vez na pasta temporária. O caminho foi:
    - baixar, transcrever e guardar em fila, cada etapa no seu passo;
    - pôr um limite de tamanho na pasta temporária;
    - rodar em processos que sobrevivem ao fim da sessão (`setsid nohup`), com marcadores para retomar.
  - Como havia vários scripts chamando o `brain.py`, que não tem trava própria, as chamadas foram serializadas com `flock`.
  - Um resumo por aula (`digest`) alimentou a visão geral e o guia, sem reler 376 notas.
- **Anki.** Texto com código, por exemplo `Omit<Customer, "_id">`, vira tag HTML no cartão se não for escapado. Também é preciso esperar o processo do Anki terminar de fato antes de abrir a coleção.
- **Envio ao provedor.** O sync automático do vault (`rclone bisync`) exclui `files/` pelo filtro. Os 91 GB só chegaram ao Drive com um `rclone copy` explícito, conferido depois com `rclone check --one-way`. O Passo 7 do guia manda só "conferir".
- **Liberação aos poucos.** A pós libera disciplinas por calendário até 2027-04; em 2026-12-18, duas disciplinas ainda não tinham conteúdo. O guia não diz como registrar o que falta, nem como retomar só com o que é novo.

**Esperado:** o guia cobre esses casos. Assim, o próximo curso, seja grande, em outra plataforma ou liberado aos poucos, segue o passo a passo, sem redescobrir nada (pedido do thomas em 2026-12-18: "o que for de importante e novo nesses approaches não esqueça de sempre armazenar no photon-brain").

## 2. Causa Raiz
Falta documentação. O guia da SPEC-0121 descreve dois players e um curso que cabe numa rodada. Não trata:
- plataforma com API JSON;
- o player Mediastream;
- o defeito conhecido do `faster-whisper` em aulas longas;
- volume de dezenas de GB;
- `files/` fora do sync;
- curso que continua sendo liberado depois.

O `brain.py` não tem defeito: `ingest`, `new-note`, `relate`, `index` e `lint` bastaram.

## 3. Mudança Proposta
Muda só a documentação da skill. O `brain.py` e a `BRAIN_VERSION` não mudam (ADR-0007).

1. **`references/course-platforms.md`** ganha:
   - **Passo 1, mapear:** uma subseção "Plataforma com API JSON". Ao abrir a área do curso, veja nas requisições da página se ela lista disciplinas, aulas e arquivos por uma API. Se listar:
     - chame a mesma API de dentro da página logada (`fetch` com os cookies da pessoa, sem copiar cookie para fora);
     - grave o manifesto por download de arquivo (Blob), como já está no guia;
     - o manifesto bruto pode trazer dados da pessoa (por exemplo a matrícula), então fica com `chmod 600`, fora do vault, e é apagado no fim.

     Exemplo conferido: AVA da Platos (UNIPDS/Anhanguera, `infoprod.platosedu.io`).
   - **Passo 2, baixar:** a seção "Player Mediastream (AVA da Platos)":
     - o embed `mdstrm.com/embed/<id>` é baixado direto pelo `yt-dlp`, com `--referer https://<site-do-curso>/`;
     - mídia indisponível na origem é registrada como fora; se houver transcrição oficial em PDF, a nota vem dela, sem marcas de tempo.
   - **Passo 3, transcrever:**
     - usar `condition_on_previous_text=False`;
     - detectar saída degenerada, com muitas linhas de uma ou duas palavras ou linhas repetidas em sequência;
     - transcrever de novo a partir do vídeo já guardado e reescrever o texto extraído da nota de fonte e o corpo da nota de aula;
     - conferir com `ffprobe` que a transcrição cobre a duração do vídeo antes de chamá-la de cortada.
   - **Curso grande** (seção nova, entre o Passo 3 e o Passo 4):
     - medir o espaço em disco antes;
     - baixar, transcrever e guardar em fila, com um limite de tamanho para a pasta temporária (o download espera);
     - processos longos com `setsid nohup ... < /dev/null` e arquivos de marcação para retomar;
     - chamadas do `brain.py` em série com `flock` quando mais de um script as faz;
     - um resumo curto por aula (`digest`) para os subagentes da síntese.
   - **Passo 5, síntese:**
     - o guia registra contradições entre documentos oficiais (por exemplo, o regulamento diz uma coisa e o manual outra) em vez de escolher uma;
     - segredos ditos ou mostrados em aula (chave de API, senha de demonstração) viram `[removido]`;
     - nomes de alunos e de outras pessoas que aparecem nas aulas são omitidos.
   - **Passo 6, Anki:**
     - escapar o texto dos campos com `html.escape`;
     - reaproveitar o modelo (o CSS) de um baralho que a pessoa já usa;
     - antes de abrir a coleção, esperar até não haver processo do Anki (`pgrep`) e conferir com `pragma quick_check`.
   - **Passo 7, conferir e limpar:**
     - se o sync automático do vault exclui `files/` (por exemplo, pelo filtro do `rclone bisync`), enviar `files/<contexto>` com `rclone copy` antes do `rclone check --one-way`;
     - contar as notas no remoto;
     - `missing-file` do `lint` em notas antigas cujos arquivos estão só no provedor não é defeito do curso novo.
   - **Curso liberado aos poucos** (seção nova, no fim):
     - registrar na visão geral o calendário das disciplinas e o que já foi guardado;
     - criar lembretes nas datas de liberação, no gerenciador de tarefas que a pessoa usa e com a autorização dela;
     - na rodada seguinte, listar de novo e guardar só os ids que ainda não estão em `files/<contexto>/` (o id da plataforma vai no começo do nome do arquivo);
     - por fim, atualizar a visão geral, o guia e o baralho, que não duplica porque o guid é estável.
   - **Abertura:** o "Conferido em" passa a citar o terceiro curso (AVA da Platos com o player Mediastream, 376 aulas).
2. **`SKILL.md`:** o ponteiro do guia passa a citar a Platos: "(Hotmart Club, Cademi, AVA da Platos)".
3. **`CHANGELOG.md` da skill:** entrada `Changed` em `[Unreleased]` citando SPEC-0122.
4. **`.claude-plugin/plugin.json`:** `version` maior que a da `main` (SPEC-0056).

**Não muda:**
- `brain.py`, processadores, `brain-config.yml`;
- nenhum comando novo;
- o guia continua sem script de download e sem automatizar nada.

**Padrão seguido:** `references/course-platforms.md` e o teste `tests/test_course_platforms_instructions.py` (SPEC-0121), que conferem por texto o que o guia precisa ter.

**Rollback:** revert do commit.

**Depois do merge:** atualizar o plugin `fermion` na conta do thomas (`claude plugin marketplace update fermion-lab` + `claude plugin update fermion@fermion-lab`).

**Outras ocorrências:** Nenhuma.

## 4. Plano de Testes (TDD)
- Caracterização: N/A — os testes da SPEC-0121 no mesmo arquivo já fixam o conteúdo atual do guia e continuam passando.
- **UT-04** — Dado `references/course-platforms.md`, quando o teste lê o arquivo, então encontra:
  - uma seção cujo título cita Mediastream e cujo corpo cita `mdstrm` e `--referer`;
  - um item sobre mapear pela API JSON da plataforma de dentro da página logada.
- **UT-05** — Dado o mesmo arquivo, quando o teste procura a transcrição, então encontra:
  - `condition_on_previous_text=False`;
  - um item sobre detectar saída degenerada e transcrever de novo.
- **UT-06** — Dado o mesmo arquivo, quando o teste procura curso grande, então encontra:
  - uma seção cujo título cita curso grande e cujo corpo cita `setsid`, `flock` e o limite da pasta temporária.
- **UT-07** — Dado o mesmo arquivo, quando o teste procura Anki e envio ao provedor, então encontra:
  - `html.escape`;
  - um item com `rclone copy` antes de `rclone check`, para quando `files/` fica fora do sync.
- **UT-08** — Dado o mesmo arquivo, quando o teste procura curso liberado aos poucos, então encontra uma seção cujo título cita liberação e cujo corpo cita lembrete e guardar só os ids que faltam.
- **UT-09** — Dado o `SKILL.md`, quando o teste lê o ponteiro do guia, então ele cita Platos.
- Integração/E2E: N/A — não há comportamento executável novo; a versão do plugin é conferida pela CI (`check_plugin_version.py`, SPEC-0056).

## 5. Questões em Aberto
Nenhuma.

## 6. Aprovação (H1)
Registrada no frontmatter (`approved_by`, `approved_at`) somente depois que o humano responder "Aprovado".

## 7. Checklist de Implementação
<!-- Preenchido na fase PLAN, após a aprovação. -->
**Fase 1: Guia**
- [x] Red: escrever UT-04 a UT-09 em `tests/test_course_platforms_instructions.py` com a tag `SPEC-0122:<ID>` e confirmar que falham (guia sem as seções novas)
- [x] Green: seções novas em `references/course-platforms.md`, ponteiro no `SKILL.md`, CHANGELOG `[Unreleased]` e `version` do plugin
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
| G0 Spec | PASS | validate: 0 erro(s) — 541360e | 2026-12-18 |
| G1 Red | PASS | verify G1: PASS; `python3 -m unittest discover -s skills/gluon-spec/tests && python3 -m unittest discover -s skills/photon-brain/tests && python3 -m unittest discover -s skills/boson-atlas/tests && python3 -m unittest discover -s skills/neutrino-vault/tests && python3 -m unittest discover -s tests/plugin && python3 -m unittest discover -s mcp/tests` exit 1 (red: FAILED (failures=9, skipped=1)) — 35c748b | 2026-12-18 |
| G2 Green | PASS | test exit 0 (OK); lint exit 0 (All checks passed!) — 97ddb5d | 2026-12-18 |
| G3 Arquitetura | PASS | arch_test exit 0 (OK) — 89868c0 | 2026-12-18 |
| G4 Review | PASS | verify G1+G4: PASS; revisão: APPROVED (Reviewer independente, 2ª rodada: 1 major + 5 minors + 6 nits da 1ª rodada corrigidos em 22b16c6 e 4e11c48; minor e nits da 2ª em 65d6345) — bc2e974 | 2026-12-18 |
| G5 Integração & CI | PASS | test exit 0 (OK); arch_test exit 0 (OK) — 42eabbc | 2026-12-18 |
| H2 Integração aprovada | PASS | aprovado por thomas — aprovado por thomas no chat em 2026-12-18; G5 PASS; CI do PR #98 verde | 2026-12-18 |
| G6 Deploy | N/A | skills distribuídas pelo plugin, sem deploy — mesmo critério da SPEC-0115 | 2026-12-18 |
| G7 Pronto & Docs | PASS | Relatório de Entrega e Definição de Pronto: ok — 36a6d27 | 2026-12-18 |

### Histórico de reprovações
- G1 FAIL 2026-12-18 — verify G1: FAIL — testes do plano sem tag no código versionado: SPEC-0122:UT-01, SPEC-01 — 35c748b
- G1 FAIL 2026-12-18 — verify G1: PASS; `python3 -m unittest discover -s skills/gluon-spec/tests && python3 -m unittest discover -s skills/photon-brain/tests && python3 -m unittest discover -s skills/boson-atlas/tests && python3 -m unittest discover -s skills/neutrino-vault/tests && python3 -m unittest discover -s tests/plugin && python3 -m unittest discover -s mcp/tests` exit 0 (verde: OK); HEAD já verde: rode com --at 4e11c48 (último commit red) — 4a5cf80
- G1 PASS 2026-12-18 — depois de 2 reprovação(ões)

## 9. Registro de Impedimentos
<!-- Toda parada é registrada pelo Architect com `spec_graph.py impede` e fechada com `resolve` — não edite à mão. Tipos: spec (spec errada/incompleta → resolve com Emenda) | decisão (só o humano decide → resposta ou ADR) | trabalho (falta algo que exige código → SPEC-NNNN nova) | externo (acesso, ambiente, terceiro → ação tomada) | falha (3 FAILs seguidos no mesmo gate → diagnóstico e decisão). Com impedimento aberto a spec aparece como parada no INDEX e não pode ser fechada. -->
| ID | Aberto em | Fase/Gate | Tipo | Descrição | Tentativas | Responsável | Resolução | Fechado em |
|---|---|---|---|---|---|---|---|---|
| IMP-01 | 2026-12-18 | G1 | spec | a linha de Caracterização do plano cita 'UT-01 a UT-03 da SPEC-0121'; o verify lê UT-01 e UT-03 como testes desta spec e exige a tag SPEC-0122 neles | verify G1 em 35c748b | thomas | Emenda v2 — Caracterização sem os IDs dos testes da SPEC-0121 (aprovada por thomas em 2026-12-18) | 2026-12-18 |

## 10. Relatório de Entrega
<!-- Preenchido no CLOSE (G7). Para status implemented o validate exige tudo preenchido, todo teste do plano com PASS + evidência e a Definição de Pronto marcada. -->

### O que foi entregue
O guia de plataformas de curso da photon-brain (`references/course-platforms.md`) passou a cobrir o que apareceu ao guardar a pós da UNIPDS no AVA da Platos:
- mapear o curso pela API JSON da plataforma de dentro da página logada, sem copiar ou exportar cookie e sem levar o JSON ao chat;
- baixar vídeo do player Mediastream com `yt-dlp --referer`;
- transcrição sem `condition_on_previous_text`, detecção de saída degenerada e retranscrição editando a nota existente;
- seção "Curso grande": espaço em disco, fila com limite da pasta temporária, `setsid nohup`, `flock` e resumo para os subagentes de síntese;
- Anki com `html.escape` (guid sobre o texto sem escape), modelo reaproveitado, Anki fechado e cópia de segurança antes de importar;
- envio com `rclone copy` antes do `rclone check --one-way` quando `files/` fica fora do sync;
- seção "Curso liberado aos poucos": lembretes por liberação e guardar só os ids que faltam.

O `SKILL.md` cita o AVA da Platos no ponteiro do guia; CHANGELOG `[Unreleased]` e plugin 2026.12.5.

### Como foi feito
TDD com separação de papéis: o Test-writer escreveu UT-04 a UT-09 em `skills/photon-brain/tests/test_course_platforms_instructions.py` (red em 35c748b), o Implementer escreveu o guia (b24b528) e um Reviewer independente revisou em duas rodadas (correções em 22b16c6, 4e11c48 e 65d6345). A Emenda v2 tirou da linha de Caracterização os IDs dos testes da SPEC-0121, que o `verify` lia como testes desta spec (IMP-01).

### Prova de Correção
N/A — type feature.

### Verificação
| Teste | Comportamento | Resultado | Evidência |
|---|---|---|---|
| UT-04 | Seção do player Mediastream (`mdstrm`, `--referer`) e mapeamento pela API JSON de dentro da página logada, sem exportar cookie | PASS | `test_mediastream_player_and_platform_api, test_api_rule_rejects_exported_cookie` em 35c748b (red) → 97ddb5d (green); G5 em 42eabbc |
| UT-05 | `condition_on_previous_text=False` e refazer transcrição degenerada | PASS | `test_transcription_without_previous_text_and_degenerate_output` em 35c748b (red) → 97ddb5d (green); G5 em 42eabbc |
| UT-06 | Seção de curso grande com `setsid`, `flock` e limite da pasta temporária | PASS | `test_large_course_section` em 35c748b (red) → 97ddb5d (green); G5 em 42eabbc |
| UT-07 | `html.escape` no Anki e `rclone copy` antes do `rclone check` quando `files/` fica fora do sync | PASS | `test_anki_escape_and_upload_outside_sync` em 35c748b (red) → 97ddb5d (green); G5 em 42eabbc |
| UT-08 | Seção de curso liberado aos poucos com lembrete e só os ids que faltam | PASS | `test_gradual_release_section` em 35c748b (red) → 97ddb5d (green); G5 em 42eabbc |
| UT-09 | Ponteiro do `SKILL.md` cita a Platos | PASS | `test_skill_md_pointer_cites_platos` em 35c748b (red) → 97ddb5d (green); G5 em 42eabbc |

### Definição de Pronto
- [x] Teste de regressão falhou antes e passa depois da correção
- [x] Suíte completa, arquitetura e CI verdes (G2, G3, G5)
- [x] Review independente sem achados blocker/major (G4)
- [x] Padrão existente mantido
- [x] Disponível no ambiente-alvo via pipeline (G6)
- [x] Documentação/CHANGELOG atualizados quando aplicável (G7)
- [x] Outras ocorrências registradas como novas specs (ou nenhuma)

### Deploy
Sem deploy: o guia chega pelo plugin `fermion` 2026.12.5 depois do merge do PR #98. G5 PASS em 42eabbc (suíte completa e arquitetura); CI do PR verde (ci 3.9 e 3.15, sdd).

### Pendências
Nenhuma. A versão 2026.12.5 também está na branch `sdd/spec-0116`; quem entrar na `main` depois sobe a versão.

## 11. Emendas
<!-- Mudança em spec aprovada: uma linha por emenda, aprovada pelo humano. -->
| Versão | Data | Mudança | Motivo | Specs impactadas | Aprovado por |
|---|---|---|---|---|---|
| v2 | 2026-12-18 | Linha de Caracterização do plano de testes deixa de citar os IDs dos testes da SPEC-0121 | O `verify` lia esses IDs como testes desta spec (IMP-01); só redação, o plano e os contratos não mudam | Nenhuma | thomas (2026-12-18) |
