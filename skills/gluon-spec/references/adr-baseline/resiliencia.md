---
id: {{id}}
title: {{title}}
status: proposed
origin: decision
date: {{created}}
pillars: [resiliencia]
baseline: resiliencia@2026.09
decision_makers: []
consulted: []
informed: []
supersedes:
superseded_by:
enforced_by:
---

# {{id}} — {{title}}

<!-- ADR de base do pilar "Resiliência e recuperação" (catálogo SDD 2026.09). Fixa REGRAS verificáveis; a tecnologia é escolha do projeto (campos com chaves duplas). Ajuste as regras ao produto — remover uma regra exige registrar o motivo em Consequências — ou dispense o pilar em sdd-config.yml (pillars.waived). Só vira accepted com aprovação humana (H1). -->

## Contexto e Problema
Backup que nunca foi restaurado não é backup, e falhas de dependências externas derrubam o sistema inteiro quando não há limites. {{Contexto do produto que torna este pilar relevante: porte, usuários, dados, restrições}}

## Direcionadores da Decisão
- {{direcionadores do projeto (enquadramento do produto, orçamento, equipe)}}

## Opções Consideradas
- {{Opção A — ferramenta ou abordagem}}
- {{Opção B}}

## Resultado da Decisão
**Opção escolhida:** {{opção}}, porque {{motivo ligado aos direcionadores}}.

**Regras (verificáveis):**
- Backup automático dos dados com restauração testada a cada {{periodicidade}}.
- RPO (perda máxima de dados) e RTO (tempo máximo de recuperação) definidos: {{valores}}.
- Chamadas externas com timeout e retry com backoff; nunca espera indefinida.
- Operações repetíveis são idempotentes.
- A aplicação limita as chamadas por pessoa ou por origem nas operações caras, confere o limite antes de gastar e recusa com clareza (ex.: 429): {{limites}}.
- A aplicação limita o tamanho do que recebe e do que devolve: requisição, arquivo (também depois de expandido), página e período de consulta.
- O que custa por uso (IA, SMS, e-mail) tem limite de custo por período, com alerta antes de chegar nele: {{valores}}.
- Ataque volumétrico (DDoS) é da infraestrutura, não da aplicação: {{CDN, firewall ou provedor responsável}}. Nenhum teste da aplicação prova essa proteção.
- Falha de dependência não crítica degrada a funcionalidade em vez de derrubar o sistema.

### Consequências
- **Boa**, porque {{o que melhora}}
- **Ruim**, porque {{o que custa ou limita}}

### Confirmação (G3)
Teste de restauração registrado; testes de integração para timeout, idempotência e limites (acima do limite recusa sem gastar; dentro dele funciona).

## Prós e Contras das Opções
{{| Critério (peso) | Opção A | Opção B |}}

## Mais Informações
Referências neutras: Google SRE; AWS/Azure/GCP Well-Architected (pilar de confiabilidade); OWASP Denial of Service Cheat Sheet. {{Fontes oficiais das ferramentas escolhidas, com versão e data da verificação | "não verificado" + motivo}}
