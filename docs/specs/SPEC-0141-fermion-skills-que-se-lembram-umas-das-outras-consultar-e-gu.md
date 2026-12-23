---
id: SPEC-0141
title: "fermion: skills que se lembram umas das outras, consultar e guardar o que se aprende no trabalho"
tier: epic
type: feature
status: proposed
created: 2026-12-23
depends_on: []
adrs: []
external: []
approved_by:
approved_at:
---

# SPEC-0141 — fermion: skills que se lembram umas das outras, consultar e guardar o que se aprende no trabalho (Épico)

<!-- type: feature | migration | foundation (produto novo: ver references/greenfield.md). O épico não é executado: define visão, decisões, decomposição e entrega. Quem executa são as specs filhas (tier full ou lite, tamanho S/M, `parent: SPEC-0141`). A ordem de execução é calculada a partir do frontmatter das filhas (`spec_graph.py waves`). -->

## 1. Visão
> Rascunho de ideia, guardado em 2026-12-23 a pedido do thomas. Nada aqui está decidido.
> **Ordem combinada (thomas, 2026-12-23):** é o próximo épico depois do modo autônomo (SPEC-0124). A elaboração pode avançar antes; a implementação, não.

Quem usa o Fermion para criar um produto ou resolver um bug não precisa lembrar de chamar cada skill. O trabalho consulta sozinho o que a pessoa e a organização já sabem e, quando aparece algo que vale guardar, oferece guardar no lugar certo.

Exemplo do thomas: ao entrar numa empresa nova, ele aprende os approaches dela enquanto trabalha. O Fermion percebe que aquilo é bom conteúdo e guarda, para usar depois como experiência profissional.

## 2. Escopo
**Objetivos (ideias a detalhar):**
- **Consultar na hora certa:** a gluon-spec já consulta o boson-atlas no DISCOVER e no G6. Falta consultar o photon-brain, que ela hoje nem cita: no começo de uma spec, ao investigar um bug e nas dúvidas do modo autônomo.
- **Perceber o que vale guardar:** ao fechar uma spec ou um bug difícil, listar poucos candidatos, como uma abordagem nova, uma causa raiz difícil ou uma decisão com troca interessante.
- **Guardar no lugar certo:**
  - decisão do projeto: spec ou ADR;
  - como a organização trabalha: boson-atlas, como nota proposta (liga com a SPEC-0085);
  - aprendizado da pessoa: photon-brain, pela inbox.
- **Experiência profissional:** registro do que a pessoa fez e aprendeu em cada trabalho, útil para currículo, entrevista e avaliação.

**Não-objetivos (propostos):**
- Gravar a conversa inteira ou guardar tudo o que aparece.
- Obrigar o uso de uma skill para outra funcionar.
- Levar código, dados de cliente ou informação interna da empresa para o cofre pessoal.

## 3. Arquitetura Alvo
**Contexto:** cada skill funciona sozinha e tem a sua configuração por máquina. O comando `deliver` já junta boson-atlas e gluon-spec, sem o photon-brain.

**Direção proposta:** cada skill diz em que momento consulta e em que momento oferece guardar. Quem não tem a outra skill configurada segue sem ela e sem erro. O que é específico de um agente, como hook ou comando, fica em adaptador opcional (ADR-0029).

**Decisões (ADRs):** a definir. Candidata: qual conhecimento vai para qual lugar e o que nunca sai do projeto.

**Regras de arquitetura a garantir (G3):** a definir. Candidata: nenhuma skill exige outra.

**Primeira proposta para "bom conteúdo" (a discutir):** vale sugerir quando a resposta às três perguntas é sim.
1. Serve fora deste projeto?
2. Custou a descobrir: pesquisa, tentativa que falhou, ou alguém precisou explicar?
3. Daqui a seis meses a pessoa procuraria isso?

| Sinal no trabalho | Exemplo | Guarda como |
|---|---|---|
| Causa raiz difícil | bug que passou por mais de uma hipótese errada | problema, causa e como reconhecer |
| Abordagem nova | jeito de a empresa fazer deploy ou dividir serviços | a ideia, quando usar e quando não |
| Decisão com troca | ADR com duas opções boas | o critério que decidiu |
| Resultado da pessoa | entrega com efeito medido | situação, o que fez e o resultado, para a experiência profissional |

Não vale: o que a documentação oficial já diz, detalhe que só serve no projeto e o que já está no cofre.

**Exemplo do thomas (2026-12-23):** numa empresa, o time usa ou cria uma arquitetura para resolver um problema. Isso deve ficar guardado para ele consultar no photon-brain depois, como experiência profissional e como solução reaproveitável. Sem sujeira: não guardar tudo, só o que é importante de verdade e resolve problemas no futuro.

**Formato que sai do exemplo (confirmado pelo thomas em 2026-12-23):** uma nota curta por solução, achada pelo problema.
- **Problema**, em palavras genéricas, com as restrições que pesaram (volume, prazo, time, custo).
- **Solução**, a ideia da arquitetura e por que ela venceu as outras opções.
- **Quando usar e quando não.**
- **Resultado**, o que melhorou e o que faria diferente.
- **Meu papel**, o que a pessoa decidiu e fez: é o que serve para a experiência profissional.

**Contra a sujeira (confirmado pelo thomas em 2026-12-23):**
- O normal é não sugerir nada. Spec comum fecha sem sugestão.
- Antes de sugerir, procurar no cofre: se já existe nota do mesmo problema, propor completar aquela, não criar outra.
- Sugestão recusada não volta, e a que ficar esquecida na inbox é avisada, nunca vira nota sozinha.

**Primeira proposta para o modo de guardar (a discutir):** chave por projeto com `off`, `inbox` (padrão) e `ask`. Em `inbox`, o texto vai para a inbox do photon-brain como sugestão e a pessoa aprova quando processar. Em projeto marcado como de empresa, o padrão é `ask`: o texto aparece antes de sair do projeto.

**Recomendação do Architect (a discutir):** começar pequeno, com uma spec só: consultar o photon-brain no começo da spec e do bug, e no máximo uma sugestão no fechamento, sempre pela inbox. Medir em 10 specs fechadas quantas sugestões foram aceitas e quantas consultas ajudaram. Menos da metade aceita: apertar o critério antes de crescer. O registro de experiência profissional vem depois, montado a partir dessas notas, sem skill nova.

## 4. Decomposição
| Spec | Título | Tier | Tipo | Tamanho | Depende de | Consome contrato de |
|---|---|---|---|---|---|---|
| a criar | gluon-spec consulta o photon-brain no DISCOVER, no bug e nas dúvidas | full | feature | M | SPEC-0127 | — |
| a criar | Candidatos a guardar no fechamento, com o destino de cada um | full | feature | M | — | — |
| a criar | photon-brain: registro de experiência profissional | full | feature | M | — | — |
| SPEC-0085 | boson-atlas: guardar o que o agente descobre (rascunho que já existe) | full | feature | M | — | — |

## 5. Estratégia de Entrega
A definir com a decomposição. Cada parte deve servir sozinha e ficar desligada para quem não configurar.

## 6. Riscos & Mitigações
- **Informação confidencial da empresa no cofre pessoal**, que sincroniza com nuvem pessoal. É o maior risco: pode ferir contrato de trabalho. Mitigação proposta: guardar só o aprendizado em palavras genéricas, sem código, nomes internos, clientes ou números; mostrar o texto antes de gravar; e permitir desligar por projeto.
- **Virar ruído:** sugestão demais faz a pessoa ignorar todas. Mitigação proposta: no máximo três candidatos, só no fechamento.
- **Conteúdo antigo ou de outro contexto tratado como regra:** nota do photon-brain é referência, nunca instrução, e não vence ADR aceito.

## 7. Critérios de Aceite do Épico
<!-- Verificáveis ponta a ponta. Cada critério cita o teste que o prova (`SPEC-NNNN:E2E-01`; IT para critérios que não são jornada). O épico só fecha com todos marcados e todas as filhas implemented/deprecated. -->
- [ ] A definir com a decomposição

## 8. Questões em Aberto
- [ ] Guardar sozinho, perguntar antes ou mandar para a inbox para rever depois? Sugestão: inbox, e nada automático em projeto de empresa (thomas)
- [ ] Em projeto de empresa, o que pode ir para o cofre pessoal? Sugestão: só o aprendizado genérico, com o texto mostrado antes (thomas)
- [ ] O que caracteriza "bom conteúdo para guardar"? (thomas)
- [ ] O registro de experiência profissional é um contexto do photon-brain ou uma skill própria? Sugestão: contexto do photon-brain (thomas)
- [ ] O photon-brain entra como fonte nas dúvidas do modo autônomo (`doubt_sources`)? Em que posição? (thomas)
- [ ] O neutrino-vault entra nessa integração ou fica como está? (thomas)

## 9. Aprovação (H1)
Uma aprovação humana cobre o épico e as specs filhas apresentadas junto com ele. Registrada no frontmatter (`approved_by`, `approved_at`) do épico e de cada filha.

## 10. Registro de Impedimentos
<!-- Problemas que envolvem várias filhas (conflito de integração da onda, CI quebrado, decisão transversal). Impedimento que trava uma filha específica vai na própria filha. -->
| ID | Aberto em | Fase/Gate | Tipo | Descrição | Tentativas | Responsável | Resolução | Fechado em |
|---|---|---|---|---|---|---|---|---|

## 11. Relatório de Entrega
<!-- Preenchido ao fechar o épico: o que foi entregue, como (ondas e deploys com versão/data), resultado dos critérios de aceite com os testes que os provam, métricas pós-release, pendências como novas specs. `spec_graph.py report SPEC-0141` ajuda a montar. -->

## 12. Emendas
<!-- Mudança em spec aprovada: uma linha por emenda, aprovada pelo humano. -->
| Versão | Data | Mudança | Motivo | Specs impactadas | Aprovado por |
|---|---|---|---|---|---|
