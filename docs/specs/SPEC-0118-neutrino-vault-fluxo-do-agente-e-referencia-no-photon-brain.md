---
id: SPEC-0118
title: "neutrino-vault: fluxo do agente e referência no photon-brain"
tier: full
type: feature
user_facing: false
status: approved
created: 2026-12-01
parent: SPEC-0114
depends_on: [SPEC-0117]
consumes_contract: []
contract_version: 1
touches: [skills/neutrino-vault/SKILL.md, skills/neutrino-vault/CHANGELOG.md, skills/neutrino-vault/tests/test_agent_flow_docs.py, skills/photon-brain/SKILL.md, skills/photon-brain/references/confidential.md, skills/photon-brain/CHANGELOG.md, skills/photon-brain/scripts/brain.py, skills/photon-brain/tests/test_vault_reference_docs.py, tests/plugin/test_vault_photon_flow.py, README.md, .claude-plugin/plugin.json]
adrs: [ADR-0028, ADR-0027]
external: []
size: M
approved_by: thomas
approved_at: 2026-12-03
---

# SPEC-0118 — neutrino-vault: fluxo do agente e referência no photon-brain

<!-- user_facing: false — instruções do agente e documentação; o comportamento das CLIs vem da SPEC-0116 e da SPEC-0117. -->

## 1. Visão Geral
Esta spec ensina o agente a atender "tenho essas credenciais, guarda pra mim" e "me dá a senha do X" com os comandos da `neutrino-vault`:
- monta a entrada sem pedir o valor;
- roda o comando num terminal interativo, quando o agente tiver um, ou entrega o comando para a pessoa rodar;
- grava a `secret-ref` na photon-brain com a referência devolvida pelo `store`;
- se a pessoa colar um segredo no chat, não o repete nem o usa.

A photon-brain passa a indicar a `neutrino-vault` quando ela está configurada.

## 2. Motivação & Escopo
**Motivação:** os comandos existem (SPEC-0116 e SPEC-0117), mas o resultado depende de o agente segui-los do jeito certo. O ADR-0027 diz que integrações são feitas por orientação e configuração. Esta spec escreve essa orientação e prova, de ponta a ponta, que a referência do `store` vira uma `secret-ref` válida.

**Objetivos (dentro do escopo):**
- O `SKILL.md` da `neutrino-vault` ganha as seções:
  - **Guardar:** quais campos perguntar e o que nunca perguntar; um `store` por credencial; `--generate` para senha nova e `--prompt` para senha existente; grupo existente.
  - **Recuperar:** `find` e depois `copy`.
  - **Onde rodar:** na ferramenta de terminal interativo do agente, se ela existir (aba de terminal do app ou equivalente); senão, entregar o comando à pessoa. Nunca rodar no shell não interativo esperando o prompt.
  - **Segredo colado no chat:** não repetir; não passar a nenhum comando; dizer que ele ficou no histórico da conversa; orientar guardar pelo prompt e considerar trocar a senha.
  - **Sem configuração:** sugerir o `init`. Sem a CLI do gerenciador, sugerir a instalação.
  - **Integração com a photon-brain:** depois de um `store` com exit 0, e se a photon-brain estiver configurada, `brain.py new-note --type secret-ref --title <título> --vault-ref <ref> [--context C]`.
- O `references/confidential.md` e o `SKILL.md` da photon-brain mandam usar a `neutrino-vault` quando ela estiver configurada, e o fluxo manual de hoje quando não estiver. `BRAIN_VERSION` e CHANGELOG sobem.
- O `README.md` mostra a jornada.
- Um teste de ponta a ponta das duas CLIs reais, com a CLI do gerenciador falsa.

**Não-objetivos (fora do escopo):**
- Mudar o código da photon-brain além da versão. A `secret-ref` já existe (SPEC-0050).
- Ferramenta MCP.
- Fazer o agente rodar o terminal sozinho em ambientes sem ferramenta de terminal interativo.

## 3. Dependências
- **Implementações necessárias:** SPEC-0117 (e, por ela, SPEC-0116 e SPEC-0115).
- **Contratos consumidos:** N/A.
- **Pré-requisitos externos:** nenhum além dos das outras filhas.

## 4. Decisão Arquitetural
**Contexto:**
- **Padrão de referência:** a orientação ao agente em `SKILL.md` e nas referências, com testes que conferem o texto. É o padrão do ADR-0027, usado nas SPEC-0110 e SPEC-0113 da photon-brain (`test_*_docs`).
- **A nota de destino:** a `secret-ref` da photon-brain valida o formato `<esquema>://<caminho>` (SPEC-0050).

**Decisão:**
- A integração é só por texto. O agente lê a linha `ref:`, ou o `--json` do `store`, e chama o `brain.py`. Nenhuma skill importa ou chama a outra por código (ADR-0028, regra 6).
- O teste de ponta a ponta fica em `tests/plugin/`, que já testa o plugin como um todo.

**Justificativa:** ADR-0027 e ADR-0028.

**Desvio do padrão existente:** nenhum.

**Alternativas descartadas:** o `store` chamar o `brain.py` direto. Isso acoplaria as skills e quebraria quem usa a `neutrino-vault` sem a photon-brain.

**ADRs:** ADR-0028 e ADR-0027.

## 5. Requisitos Não-Funcionais
- **Desempenho e escala:** N/A.
- **Segurança:** as instruções proíbem pedir, repetir ou passar o valor (UT-01, UT-02). O IT prova que nenhum valor de segredo chega à nota.
- **Privacidade e dados pessoais:** a nota guarda só título, referência e contexto. A orientação manda não pôr dado pessoal sensível nas notas da entrada.
- **Disponibilidade e resiliência:** sem `neutrino-vault` configurada, o fluxo da photon-brain de hoje segue igual (UT-03).
- **Acessibilidade (UI):** N/A.
- **Custo:** N/A.

## 6. Artefato A — Contrato
**Interface:** instruções ao agente e a integração por texto

```text
SKILL.md da neutrino-vault — seções obrigatórias (títulos exatos):
  ## Guardar uma credencial
  ## Recuperar uma credencial
  ## Onde rodar (terminal interativo ou comando para a pessoa)
  ## Segredo colado no chat
  ## Com a photon-brain
regras que o texto precisa conter:
  - nunca pedir, repetir, copiar ou passar a um comando o valor de um segredo
  - um store por credencial; --generate para senha nova, --prompt para senha existente
  - rodar store, copy e find só num terminal interativo; sem um, entregar o comando (o próprio vault.py o imprime com exit 3)
  - nunca usar comandos que mostram valores do gerenciador
  - depois de store com exit 0: brain.py new-note --type secret-ref --title <título> --vault-ref <ref>, se a photon-brain estiver configurada

photon-brain:
  references/confidential.md — seção "Guardar e copiar com a neutrino-vault": quando a neutrino-vault está configurada
    (vault.py config sai com 0), o agente usa store/copy e grava a secret-ref com a ref devolvida; sem ela, o fluxo de hoje
  SKILL.md, seção "Itens confidenciais e segredos": uma linha apontando para a neutrino-vault
  BRAIN_VERSION + CHANGELOG

Integração por texto:
  vault.py store ... --json  →  {"ref": "keepass://Trabalho/Sistema X", ...}
  brain.py new-note --type secret-ref --title "Sistema X" --vault-ref "keepass://Trabalho/Sistema X" --json
     → nota com confidential: true e vault_ref igual à ref
```

**Design:** N/A.

**Arquivos/módulos afetados:**
- Os dois `SKILL.md`, o `confidential.md` e os dois `CHANGELOG`.
- `brain.py`: só `BRAIN_VERSION`.
- `README.md`.
- Os testes de documentação e o teste de ponta a ponta.

### 6.1 Mapa de Comportamentos
| Cenário | Condição / Entrada | Resultado esperado | Testes |
|---|---|---|---|
| Instruções de guardar e recuperar | `SKILL.md` da neutrino-vault | seções e regras do contrato presentes | UT-01 |
| Segredo colado e onde rodar | `SKILL.md` | as regras de não repetir, de terminal interativo e de entregar o comando | UT-02 |
| Photon-brain aponta para a skill | `confidential.md` e `SKILL.md` da photon-brain | seção nova e linha nova, com o fluxo de hoje mantido sem a skill | UT-03 |
| Ponta a ponta | `store` (pty, CLI falsa) e depois `new-note --type secret-ref` com a `ref` | nota com `vault_ref` igual, `confidential: true`, sem valor de segredo | IT-01 |
| Documentação raiz | `README.md` | jornada "guardar e copiar credenciais" com a `neutrino-vault` | UT-04 |

## 7. Artefato B — Plano de Testes (TDD)

### 7.1 Testes de Caracterização
- **CH-01** — O fluxo da `secret-ref` de hoje continua: `brain.py new-note --type secret-ref --title Banco --vault-ref keepass://Pessoal/Banco --json` cria a nota com `confidential: true` e `vault_ref`. O teste passa antes da mudança.

### 7.2 Testes Unitários
- **UT-01** — O `SKILL.md` da `neutrino-vault` tem as cinco seções com os títulos exatos do contrato e as frases que dizem para:
  - nunca pedir ou repetir o valor;
  - fazer um `store` por credencial;
  - usar `--generate` ou `--prompt`;
  - fazer `find` e depois `copy`;
  - nunca usar os comandos que mostram valores.
- **UT-02** — O `SKILL.md` diz para:
  - rodar `store`, `copy` e `find` só num terminal interativo;
  - sem um, entregar o comando impresso pelo exit 3;
  - com segredo colado no chat, não repetir nem usar o valor, avisar do histórico e orientar trocar a senha.
- **UT-03** — O `references/confidential.md` da photon-brain tem a seção "Guardar e copiar com a neutrino-vault" com a condição `vault.py config` (exit 0) e o `new-note --type secret-ref --vault-ref <ref>`. O fluxo manual de hoje continua descrito, e o `SKILL.md` da photon-brain cita a `neutrino-vault` na seção de itens confidenciais.
- **UT-04** — O `README.md` tem a jornada de guardar e copiar credenciais com a `neutrino-vault` e cita o KeePassXC como o primeiro adaptador, sem dizer que é o único gerenciador possível.

### 7.3 Testes de Integração
- **IT-01** — Dados um vault da photon-brain criado pelo `init` numa pasta temporária, a configuração da `neutrino-vault` em `VAULT_CONFIG_HOME` temporário e o `keepassxc-cli` falso no `PATH`:
  1. o `store --group Trabalho --title "Sistema X" --username u --prompt --json` roda num pseudo-terminal (POSIX);
  2. a `ref` lida do JSON é passada ao `brain.py new-note --type secret-ref --title "Sistema X" --vault-ref <ref> --json`;
  3. a nota criada tem `vault_ref: keepass://Trabalho/Sistema X` e `confidential: true`;
  4. nenhum texto marcado como segredo pelo teste aparece na nota nem nas saídas.

### 7.4 Testes de Contrato
- N/A: a integração entre as skills é por texto e fica provada no IT-01.

### 7.5 Testes E2E
- N/A — CLI de uso do agente (`user_facing: false`): nenhuma interface gráfica nem API pública de usuário muda; a jornada da pessoa passa pelo agente e fica coberta pelos IT.

### 7.6 Outros
- N/A.

**Dublês e dados de teste:**
- A CLI falsa de `skills/neutrino-vault/tests/fakes.py`, copiada para o teste do plugin (sem import entre pastas de skills).
- `HOME`, `XDG_CONFIG_HOME`, `BRAIN_CONFIG_HOME` e `VAULT_CONFIG_HOME` temporários.
- Nunca o vault real, o cofre real ou o `~/.config` real.

**Ambiente de execução:** local e CI. O IT só em POSIX.

## 8. Plano de Rollout
- **Estratégia:** deploy direto pelo plugin, com a versão subida.
- **Dados/schema:** N/A.
- **Compatibilidade:** sem a `neutrino-vault` configurada, a photon-brain se comporta como hoje.
- **Observabilidade:** N/A.
- **Rollback:** reverter o merge.

## 9. Questões em Aberto
Nenhuma.

## 10. Aprovação (H1)
Registrada no frontmatter (`approved_by`, `approved_at`) somente depois que o humano responder "Aprovado". O arquiteto nunca aprova a própria spec.

## 11. Checklist de Implementação
<!-- Preenchido na fase PLAN, após a aprovação. Cada fase começa pelos testes. -->
**Fase 1: Contrato e implementação**
- [ ] Red: CH-01, UT-01, UT-02, UT-03, UT-04, IT-01 com a tag `SPEC-0118:<ID>`, falhando pelo motivo certo (CH passando)
- [ ] Green: implementar o mínimo para passar, seguindo o padrão de referência da seção 4
- [ ] Refactor mantendo tudo verde
- [ ] Validar: suíte completa + lint + arquitetura (G2/G3)

**Fase final: Integração, entrega e documentação**
- [ ] Review independente (G4)
- [ ] Integração + CI verde (G5) e H2
- [ ] Deploy (G6): N/A — skills distribuídas pelo plugin
- [ ] Relatório de Entrega, CHANGELOG e versão do plugin (G7)

## 12. Registro de Gates
<!-- Status: PENDING | PASS | FAIL | N/A. PASS e N/A exigem evidência (comando + resultado, SHA, execução de CI, veredito). -->
| Gate | Status | Evidência | Data |
|---|---|---|---|
| G0 Spec | PASS | validate: 0 erro(s) — db0be7a (árvore suja) | 2026-12-01 |
| G1 Red | PENDING | | |
| G2 Green | PENDING | | |
| G3 Arquitetura | PENDING | | |
| G4 Review | PENDING | | |
| G5 Integração & CI | PENDING | | |
| H2 Integração aprovada | PENDING | | |
| G6 Deploy | PENDING | | |
| G7 Pronto & Docs | PENDING | | |

## 13. Registro de Impedimentos
<!-- Toda parada é registrada pelo Architect com `spec_graph.py impede` e fechada com `resolve` — não edite à mão. Tipos: spec (spec errada/incompleta → resolve com Emenda) | decisão (só o humano decide → resposta ou ADR) | trabalho (falta algo que exige código → SPEC-NNNN nova) | externo (acesso, ambiente, terceiro → ação tomada) | falha (3 FAILs seguidos no mesmo gate → diagnóstico e decisão). Com impedimento aberto a spec aparece como parada no INDEX e não pode ser fechada. -->
| ID | Aberto em | Fase/Gate | Tipo | Descrição | Tentativas | Responsável | Resolução | Fechado em |
|---|---|---|---|---|---|---|---|---|

## 14. Relatório de Entrega
<!-- Preenchido no CLOSE (G7). Diz o que foi feito, como, e prova que foi resolvido. Para status implemented o validate exige todas as subseções preenchidas, todo teste do plano com PASS + evidência e a Definição de Pronto toda marcada. -->

### O que foi entregue
<!-- comportamento entregue do ponto de vista do usuário/sistema -->

### Como foi feito
<!-- decisões de implementação, módulos/arquivos principais, desvios e emendas (com versão), dívidas assumidas -->

### Prova de Correção
<!-- type fix: o teste de regressão falhou antes da correção (commit red + saída) e passa depois (commit green + execução). Outros tipos: "N/A". -->

### Verificação
<!-- Uma linha por teste do plano (todos os IDs da seção 7). Resultado: PASS. Evidência: execução de CI, commit ou relatório. -->
| Teste | Comportamento | Resultado | Evidência |
|---|---|---|---|

### Definição de Pronto
- [ ] Todos os testes do plano passando e listados na Verificação
- [ ] Todo comportamento do Mapa de Comportamentos coberto e verificado
- [ ] Suíte completa, arquitetura e CI verdes no resultado integrado (G5)
- [ ] Review independente sem achados blocker/major (G4)
- [ ] Padrão arquitetural existente mantido, ou desvio coberto por ADR aprovado
- [ ] Requisitos não-funcionais medidos com evidência (ou N/A justificado)
- [ ] Disponível no ambiente-alvo via pipeline, com smoke/E2E passando no ambiente (G6)
- [ ] Observabilidade e rollback prontos conforme o Plano de Rollout
- [ ] Documentação raiz e CHANGELOG atualizados (G7)
- [ ] Guia de jornadas e mapa do sistema atualizados quando a entrega muda uma jornada ou um componente (G7)
- [ ] Pendências registradas como novas specs (ou nenhuma)

### Deploy
<!-- ambiente(s), versão/tag, data, estratégia, estado da feature flag, execução do pipeline -->

### Pendências
<!-- specs criadas para o que ficou de fora, ou "Nenhuma" -->

## 15. Emendas
<!-- Mudança em spec aprovada: uma linha por emenda. Mudou o contrato? Incremente `contract_version` e rode `spec_graph.py impacted SPEC-0118`. -->
| Versão do contrato | Data | Mudança | Motivo | Specs impactadas | Aprovado por |
|---|---|---|---|---|---|
