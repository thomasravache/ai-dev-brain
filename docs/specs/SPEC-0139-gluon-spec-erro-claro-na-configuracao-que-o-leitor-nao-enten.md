---
id: SPEC-0139
title: "gluon-spec: erro claro na configuração que o leitor não entende"
tier: lite
type: fix
user_facing: false
security: none
status: proposed
created: 2026-12-23
parent:
depends_on: [SPEC-0133]
consumes_contract: []
touches: [skills/gluon-spec/scripts/spec_graph.py, skills/gluon-spec/tests/**, skills/gluon-spec/references/security.md, skills/gluon-spec/CHANGELOG.md, .claude-plugin/plugin.json]
adrs: [ADR-0001]
external: []
size: S
approved_by:
approved_at:
---

# SPEC-0139 — gluon-spec: erro claro na configuração que o leitor não entende

<!-- Tier lite: bug fix ou mudança pequena, um módulo, sem mudança de contrato público, tamanho S. type: fix | feature | refactor. user_facing: true se o defeito aparece numa jornada do usuário (o teste de regressão deveria ser E2E). Se qualquer condição falhar, use o tier full. Substitua todos os marcadores com chaves duplas. -->

## 1. Problema
O `sdd-config.yml` é lido por um leitor próprio de YAML, que aceita só parte do formato. A SPEC-0133 passou a recusar o que ele perde dentro de `security`. A segunda revisão dela achou três restos raros:
- **Some sem erro:** `scans:` na raiz do arquivo, fora de `security`; `Security:` com maiúscula; e a chave escrita com `?`, `&nome` ou `!!str`. Com `security_scan` preenchido, o G5 passa sem aviso.
- **Recusa o que é válido:** uma linha `security: ...` dentro do texto de outra chave, ou de uma lista de mapas, é acusada como chave não lida.
- **Cai sem explicar:** barra invertida entre aspas duplas, como `secrets: "grep \d"`, derruba a ferramenta com um traceback. Isso vale para qualquer chave e já existia antes.
- **Cai pelo idioma da máquina:** com um idioma que não é UTF-8 (Windows antigo, `LC_ALL=C`), a ferramenta cai com `UnicodeEncodeError` ao imprimir um travessão. Achado nos testes da SPEC-0134; também já existia.

O esperado é recusar com a linha e a chave o que não dá para ler, e aceitar o que não é do bloco `security`.

**Reprodução:** o revisor da SPEC-0133 reproduziu os três em 6c4743f. Contorno: aspas simples no comando e `scans` dentro de `security`.

## 2. Causa Raiz
A conferência de `security` procura a chave linha a linha, sem saber se a linha está dentro do texto de outra chave e sem conhecer essas outras formas. O leitor usa `json.loads` nas aspas duplas e não trata a falha. A saída usa a codificação da máquina, sem alternativa para o caractere que falta nela.

## 3. Mudança Proposta
- `scans` na raiz, `security` com maiúscula e a chave com `?`, `&` ou `!!` viram erro no `validate`, no G0, no G5, no G6 e no `pr-check`, com a linha.
- Linha dentro do texto de outra chave (`|` ou `>`) ou de uma lista de mapas não é conferida, nem em `security` nem em `properties` (SPEC-0135).
- Barra invertida inválida entre aspas duplas vira erro com o arquivo, a linha e a sugestão de usar aspas simples, também no frontmatter das specs.
- Caractere que a máquina não consegue imprimir é trocado, em vez de derrubar a ferramenta; o código de saída não muda.
- Não muda: o que o leitor aceita hoje e o valor que ele devolve.

**Padrão seguido:** `security_block_problems`, da SPEC-0133.

**Rollback:** reverter o merge.

**Outras ocorrências:** Nenhuma conhecida.

### Casos de Abuso
N/A — muda só as mensagens e a recusa de uma configuração que o próprio projeto escreve.

## 4. Plano de Testes (TDD)
<!-- Mínimo: um teste de regressão que reproduz o problema e FALHA antes da correção, no nível em que o defeito aparece (IT para fronteiras de I/O, E2E para jornadas de usuário). Código sem cobertura: primeiro CH-xx fixando o comportamento atual. Tag no código: `SPEC-0139:<ID>`. Modo privado: sem tag no código; aponte o teste no fim da linha com `→ caminho::nome` (ex.: `→ tests/test_soma.py::test_soma`). Categoria sem teste: "N/A — motivo" SEM ID. -->
- Caracterização: N/A — os testes da SPEC-0133 já fixam os formatos aceitos e recusados.
- **UT-01** — Dada cada forma que some sem erro, quando rodam `validate` e o G5, então há erro com a linha e o gate não passa, com e sem `security_scan`.
- **UT-02** — Dada uma linha `security: ...` dentro do texto de outra chave ou de uma lista de mapas, quando `validate` roda, então não há erro.
- **UT-03** — Dada uma barra invertida inválida entre aspas duplas, na configuração ou no frontmatter, quando a ferramenta roda, então sai com erro que diz o arquivo e a linha, sem traceback.
- **UT-04** — Dada uma máquina com idioma que não é UTF-8, quando `validate` e `verify` rodam, então não há traceback e o código de saída é o mesmo.
- Integração e E2E: N/A — os testes acima já usam a CLI num repositório git temporário.

## 5. Questões em Aberto
<!-- Dúvidas que impedem fechar a spec, respondidas ANTES do H1. Aberta: `- [ ] pergunta (quem responde)`. Respondida: `- [x] pergunta — resposta (quem, data)`. Com alguma aberta o G0 reprova. Sem dúvidas: escreva "Nenhuma". Dúvida que surge depois da aprovação vira impedimento (seção Registro de Impedimentos). -->
Nenhuma

## 6. Aprovação (H1)
Registrada no frontmatter (`approved_by`, `approved_at`) somente depois que o humano responder "Aprovado".

## 7. Checklist de Implementação
<!-- Preenchido na fase PLAN, após a aprovação. -->

## 8. Registro de Gates
<!-- Status: PENDING | PASS | FAIL | N/A. PASS e N/A exigem evidência. -->
| Gate | Status | Evidência | Data |
|---|---|---|---|
| G0 Spec | PASS | validate: 0 erro(s) — 760c7b9 | 2026-12-23 |
| G1 Red | PENDING | | |
| G2 Green | PENDING | | |
| G3 Arquitetura | PENDING | | |
| G4 Review | PENDING | | |
| G5 Integração & CI | PENDING | | |
| H2 Integração aprovada | PENDING | | |
| G6 Deploy | PENDING | | |
| G7 Pronto & Docs | PENDING | | |

## 9. Registro de Impedimentos
<!-- Toda parada é registrada pelo Architect com `spec_graph.py impede` e fechada com `resolve` — não edite à mão. Tipos: spec (spec errada/incompleta → resolve com Emenda) | decisão (só o humano decide → resposta ou ADR) | trabalho (falta algo que exige código → SPEC-NNNN nova) | externo (acesso, ambiente, terceiro → ação tomada) | falha (3 FAILs seguidos no mesmo gate → diagnóstico e decisão). Com impedimento aberto a spec aparece como parada no INDEX e não pode ser fechada. -->
| ID | Aberto em | Fase/Gate | Tipo | Descrição | Tentativas | Responsável | Resolução | Fechado em |
|---|---|---|---|---|---|---|---|---|

## 10. Relatório de Entrega
<!-- Preenchido no CLOSE (G7). Para status implemented o validate exige tudo preenchido, todo teste do plano com PASS + evidência e a Definição de Pronto marcada. -->

### O que foi entregue

### Como foi feito

### Prova de Correção
<!-- type fix: teste de regressão falhou antes (commit red + saída) e passa depois (commit green + execução). Outros tipos: "N/A". -->

### Verificação
| Teste | Comportamento | Resultado | Evidência |
|---|---|---|---|

### Definição de Pronto
- [ ] Teste de regressão falhou antes e passa depois da correção
- [ ] Suíte completa, arquitetura e CI verdes (G2, G3, G5)
- [ ] Review independente sem achados blocker/major (G4)
- [ ] Padrão existente mantido
- [ ] Disponível no ambiente-alvo via pipeline (G6)
- [ ] Documentação/CHANGELOG atualizados quando aplicável (G7)
- [ ] Outras ocorrências registradas como novas specs (ou nenhuma)

### Deploy

### Pendências

## 11. Emendas
<!-- Mudança em spec aprovada: uma linha por emenda, aprovada pelo humano. -->
| Versão | Data | Mudança | Motivo | Specs impactadas | Aprovado por |
|---|---|---|---|---|---|
