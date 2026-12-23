# Índice de Specs

> Gerado por `spec_graph.py index` em 2026-12-23 — não edite manualmente.

## Saúde

- Validação (G0): **11 erro(s), 30 aviso(s)** — rode `spec_graph.py validate`
- Specs: proposed 10, approved 9, in-progress 2, implemented 104
- Impedimentos: **2 aberto(s)**, 35 resolvido(s)

## Impedimentos Abertos

| Spec | ID | Tipo | Fase/Gate | Responsável | Aberto em | Idade | Descrição |
|---|---|---|---|---|---|---|---|
| SPEC-0073 | IMP-01 | externo | — | thomas (data) | 2026-11-17 | 36d | remoção anunciada: não antes de 2027-03 (três versões mensais depois das SPEC-0069 a 0071, CHANGELOGs da photon-brain 2026.11.8 e da boson-atlas 2026.11.7/2026.11.8) |
| SPEC-0093 | IMP-01 | decisão | — | thomas | 2026-12-01 | 22d | Pausado pelo thomas em 2026-12-01 para priorizar o cofre de credenciais (SPEC-0114); a SPEC-0108 está na worktree sdd/spec-0108 com IMP-01 aberto (decisão da Emenda v4) e a SPEC-0113 não começou |

## Cobertura de Pilares

Perfil: **minimo**

| Pilar | Situação | Detalhe |
|---|---|---|
| Arquitetura e fronteiras | coberto | ADR-0001, ADR-0007, ADR-0008, ADR-0009, ADR-0010, ADR-0011, ADR-0012, ADR-0013, ADR-0014, ADR-0015, ADR-0027, ADR-0028 |
| Estratégia de testes | coberto | ADR-0002 |
| Qualidade de código | coberto | ADR-0003 |
| Entrega contínua e ambientes | dispensado | sem deploy nem ambientes: a skill é usada direto do checkout da main (link simbólico) ou copiada; release, versão e rollback estão no ADR-0005 |
| Fluxo de mudança | coberto | ADR-0005 |
| Segredos e dados sensíveis | coberto | ADR-0028 |

## Plano de Execução

**Em andamento:** SPEC-0125, SPEC-0135  
**Paradas por impedimento:** —  
**Próximo lote:** —

| Onda | Spec | Título | Tier/Tam. | Status | Prontidão | Observação |
|---|---|---|---|---|---|---|
| 1 | SPEC-0125 | gluon-spec: PRs sem conflito de índice e versão | full/M | in-progress | 🔄 em andamento |  |
| 1 | SPEC-0028 | second-brain: padrões de cópia de conflito reais por provedor | lite/S | proposed | ⏳ aguardando aprovação (H1) |  |
| 2 | SPEC-0135 | gluon-spec: propriedades testadas com muitas entradas | full/M | in-progress | 🔄 em andamento | saiu da onda 1: arquivos em comum com SPEC-0125 |
| 2 | SPEC-0143 | CI: suítes em jobs paralelos, para o PR esperar menos | lite/S | proposed | ⏳ aguardando aprovação (H1) |  |
| 3 | SPEC-0073 | Remoção dos nomes técnicos antigos na versão anunciada | lite/S | approved | ⛔ impedimento IMP-01 (externo → thomas (data), 36d) | saiu da onda 1: arquivos em comum com SPEC-0125; saiu da onda 2: arquivos em comum com SPEC-0135 |
| 4 | SPEC-0108 | photon-brain: tipo list para listas de consulta e list add | full/M | approved | ✅ pronta | saiu da onda 1: arquivos em comum com SPEC-0125; saiu da onda 2: arquivos em comum com SPEC-0135; saiu da onda 3: arquivos em comum com SPEC-0073 |
| 5 | SPEC-0113 | photon-brain: inbox que separa ação de conhecimento e listas de tarefas por contexto | full/M | approved | ⛔ aguarda implementação de SPEC-0108 |  |
| 6 | SPEC-0118 | neutrino-vault: fluxo do agente e referência no photon-brain | full/M | approved | ✅ pronta | saiu da onda 1: arquivos em comum com SPEC-0125; saiu da onda 2: arquivos em comum com SPEC-0135; saiu da onda 3: arquivos em comum com SPEC-0073; saiu da onda 4: arquivos em comum com SPEC-0108; saiu da onda 5: arquivos em comum com SPEC-0113 |
| 7 | SPEC-0127 | gluon-spec: mandato e laço, o que fazer agora ou por que parar | full/M | approved | ✅ pronta | saiu da onda 1: arquivos em comum com SPEC-0125; saiu da onda 2: arquivos em comum com SPEC-0135; saiu da onda 3: arquivos em comum com SPEC-0073; saiu da onda 4: arquivos em comum com SPEC-0108; saiu da onda 5: arquivos em comum com SPEC-0113; saiu da onda 6: arquivos em comum com SPEC-0118 |
| 8 | SPEC-0128 | gluon-spec: fila de specs, aprovação em lote e pelo celular | full/M | approved | ⛔ aguarda implementação de SPEC-0127 |  |
| 9 | SPEC-0129 | gluon-spec: relatório de volta e decisões a confirmar | full/S | approved | ⛔ aguarda implementação de SPEC-0127 | saiu da onda 8: arquivos em comum com SPEC-0128 |
| 10 | SPEC-0137 | fermion: máquina ativa, vigiada e com retomada no modo autônomo | full/M | approved | ⛔ aguarda implementação de SPEC-0129 |  |
| 11 | SPEC-0130 | fermion: autopilot e continuação automática no Claude Code | full/S | approved | ⛔ aguarda implementação de SPEC-0137 |  |
| 12 | SPEC-0083 | boson-atlas: coletor de infraestrutura como código (stacks, providers e recursos) | full/M | proposed | ⏳ aguardando aprovação (H1) | saiu da onda 1: touches vazio, não roda em paralelo; saiu da onda 2: touches vazio, não roda em paralelo; saiu da onda 3: touches vazio, não roda em paralelo; saiu da onda 4: touches vazio, não roda em paralelo; saiu da onda 5: touches vazio, não roda em paralelo; saiu da onda 6: touches vazio, não roda em paralelo; saiu da onda 7: touches vazio, não roda em paralelo; saiu da onda 8: touches vazio, não roda em paralelo; saiu da onda 9: touches vazio, não roda em paralelo; saiu da onda 10: touches vazio, não roda em paralelo; saiu da onda 11: touches vazio, não roda em paralelo |
| 13 | SPEC-0085 | boson-atlas: guardar o que o agente descobre (notas propostas e confirmadas) e cobertura do atlas | full/M | proposed | ⏳ aguardando aprovação (H1) | saiu da onda 1: touches vazio, não roda em paralelo; saiu da onda 2: touches vazio, não roda em paralelo; saiu da onda 3: touches vazio, não roda em paralelo; saiu da onda 4: touches vazio, não roda em paralelo; saiu da onda 5: touches vazio, não roda em paralelo; saiu da onda 6: touches vazio, não roda em paralelo; saiu da onda 7: touches vazio, não roda em paralelo; saiu da onda 8: touches vazio, não roda em paralelo; saiu da onda 9: touches vazio, não roda em paralelo; saiu da onda 10: touches vazio, não roda em paralelo; saiu da onda 11: touches vazio, não roda em paralelo; saiu da onda 12: touches vazio, não roda em paralelo |
| 14 | SPEC-0119 | neutrino-vault: store, copy e find recusam nome e termo que começam com hífen | lite/S | proposed | ⏳ aguardando aprovação (H1) | saiu da onda 1: arquivos em comum com SPEC-0125; saiu da onda 2: arquivos em comum com SPEC-0135; saiu da onda 3: arquivos em comum com SPEC-0073; saiu da onda 4: arquivos em comum com SPEC-0108; saiu da onda 5: arquivos em comum com SPEC-0113; saiu da onda 6: arquivos em comum com SPEC-0118; saiu da onda 7: arquivos em comum com SPEC-0127; saiu da onda 8: arquivos em comum com SPEC-0128; saiu da onda 9: arquivos em comum com SPEC-0129; saiu da onda 10: arquivos em comum com SPEC-0137; saiu da onda 11: arquivos em comum com SPEC-0130; saiu da onda 12: arquivos em comum com SPEC-0083; saiu da onda 13: arquivos em comum com SPEC-0085 |
| 15 | SPEC-0120 | photon-brain e neutrino-vault: detector de segredo pega rótulo com valor na linha seguinte e frase | lite/S | proposed | ⏳ aguardando aprovação (H1) | saiu da onda 1: arquivos em comum com SPEC-0125, SPEC-0028; saiu da onda 2: arquivos em comum com SPEC-0135; saiu da onda 3: arquivos em comum com SPEC-0073; saiu da onda 4: arquivos em comum com SPEC-0108; saiu da onda 5: arquivos em comum com SPEC-0113; saiu da onda 6: arquivos em comum com SPEC-0118; saiu da onda 7: arquivos em comum com SPEC-0127; saiu da onda 8: arquivos em comum com SPEC-0128; saiu da onda 9: arquivos em comum com SPEC-0129; saiu da onda 10: arquivos em comum com SPEC-0137; saiu da onda 11: arquivos em comum com SPEC-0130; saiu da onda 12: arquivos em comum com SPEC-0083; saiu da onda 13: arquivos em comum com SPEC-0085; saiu da onda 14: arquivos em comum com SPEC-0119 |
| 16 | SPEC-0136 | gluon-spec: o plano de testes pode citar teste de outra spec | lite/S | proposed | ⏳ aguardando aprovação (H1) | saiu da onda 1: arquivos em comum com SPEC-0125; saiu da onda 2: arquivos em comum com SPEC-0135; saiu da onda 3: arquivos em comum com SPEC-0073; saiu da onda 4: arquivos em comum com SPEC-0108; saiu da onda 5: arquivos em comum com SPEC-0113; saiu da onda 6: arquivos em comum com SPEC-0118; saiu da onda 7: arquivos em comum com SPEC-0127; saiu da onda 8: arquivos em comum com SPEC-0128; saiu da onda 9: arquivos em comum com SPEC-0129; saiu da onda 10: arquivos em comum com SPEC-0137; saiu da onda 11: arquivos em comum com SPEC-0130; saiu da onda 12: arquivos em comum com SPEC-0083; saiu da onda 13: arquivos em comum com SPEC-0085; saiu da onda 14: arquivos em comum com SPEC-0119; saiu da onda 15: arquivos em comum com SPEC-0120 |
| 17 | SPEC-0138 | gluon-spec: gates em projeto que fica numa subpasta do repositório | lite/S | proposed | ⏳ aguardando aprovação (H1) | saiu da onda 1: arquivos em comum com SPEC-0125; saiu da onda 2: arquivos em comum com SPEC-0135; saiu da onda 3: arquivos em comum com SPEC-0073; saiu da onda 4: arquivos em comum com SPEC-0108; saiu da onda 5: arquivos em comum com SPEC-0113; saiu da onda 6: arquivos em comum com SPEC-0118; saiu da onda 7: arquivos em comum com SPEC-0127; saiu da onda 8: arquivos em comum com SPEC-0128; saiu da onda 9: arquivos em comum com SPEC-0129; saiu da onda 10: arquivos em comum com SPEC-0137; saiu da onda 11: arquivos em comum com SPEC-0130; saiu da onda 12: arquivos em comum com SPEC-0083; saiu da onda 13: arquivos em comum com SPEC-0085; saiu da onda 14: arquivos em comum com SPEC-0119; saiu da onda 15: arquivos em comum com SPEC-0120; saiu da onda 16: arquivos em comum com SPEC-0136 |
| 18 | SPEC-0139 | gluon-spec: erro claro na configuração que o leitor não entende | lite/S | proposed | ⏳ aguardando aprovação (H1) | saiu da onda 1: arquivos em comum com SPEC-0125; saiu da onda 2: arquivos em comum com SPEC-0135; saiu da onda 3: arquivos em comum com SPEC-0073; saiu da onda 4: arquivos em comum com SPEC-0108; saiu da onda 5: arquivos em comum com SPEC-0113; saiu da onda 6: arquivos em comum com SPEC-0118; saiu da onda 7: arquivos em comum com SPEC-0127; saiu da onda 8: arquivos em comum com SPEC-0128; saiu da onda 9: arquivos em comum com SPEC-0129; saiu da onda 10: arquivos em comum com SPEC-0137; saiu da onda 11: arquivos em comum com SPEC-0130; saiu da onda 12: arquivos em comum com SPEC-0083; saiu da onda 13: arquivos em comum com SPEC-0085; saiu da onda 14: arquivos em comum com SPEC-0119; saiu da onda 15: arquivos em comum com SPEC-0120; saiu da onda 16: arquivos em comum com SPEC-0136; saiu da onda 17: arquivos em comum com SPEC-0138 |
| 19 | SPEC-0140 | gluon-spec: caminho sensível que não casa ou fica fora dos commits da spec | lite/S | proposed | ⏳ aguardando aprovação (H1) | saiu da onda 1: arquivos em comum com SPEC-0125; saiu da onda 2: arquivos em comum com SPEC-0135; saiu da onda 3: arquivos em comum com SPEC-0073; saiu da onda 4: arquivos em comum com SPEC-0108; saiu da onda 5: arquivos em comum com SPEC-0113; saiu da onda 6: arquivos em comum com SPEC-0118; saiu da onda 7: arquivos em comum com SPEC-0127; saiu da onda 8: arquivos em comum com SPEC-0128; saiu da onda 9: arquivos em comum com SPEC-0129; saiu da onda 10: arquivos em comum com SPEC-0137; saiu da onda 11: arquivos em comum com SPEC-0130; saiu da onda 12: arquivos em comum com SPEC-0083; saiu da onda 13: arquivos em comum com SPEC-0085; saiu da onda 14: arquivos em comum com SPEC-0119; saiu da onda 15: arquivos em comum com SPEC-0120; saiu da onda 16: arquivos em comum com SPEC-0136; saiu da onda 17: arquivos em comum com SPEC-0138; saiu da onda 18: arquivos em comum com SPEC-0139 |

## Épicos

| Épico | Título | Status | Progresso |
|---|---|---|---|
| SPEC-0002 | Modo privado: SDD fora do repositório do time | implemented | 4/4 implementadas |
| SPEC-0016 | Second brain: skill de segundo cérebro no Obsidian | implemented | 11/11 implementadas |
| SPEC-0029 | org-atlas: mapa da organização para agentes | implemented | 10/10 implementadas |
| SPEC-0030 | boson-atlas: probes — consultas ao vivo na infraestrutura | implemented | 2/2 implementadas |
| SPEC-0031 | Distribuição do ai-dev-brain: plugin, servidor MCP, marca e manutenção | implemented | 8/8 implementadas |
| SPEC-0065 | gluon-spec: segurança como parte da spec e dos gates | approved | 3/4 implementadas |
| SPEC-0066 | Dogfooding: o Fermion valida e melhora o próprio repositório | implemented | 2/2 implementadas |
| SPEC-0067 | Aposentar os nomes técnicos antigos (second-brain, org-atlas) sem quebrar instalações | approved | 4/5 implementadas |
| SPEC-0075 | boson-atlas: mapa de acesso, observabilidade e validação por ambiente e serviço | implemented | 3/3 implementadas |
| SPEC-0077 | boson-atlas: mais de uma organização por máquina | implemented | 3/3 implementadas |
| SPEC-0084 | boson-atlas: contas de nuvem, operação, fornecedores e ciclo de vida no modelo | proposed | 0/0 implementadas |
| SPEC-0093 | photon-brain: uso pelo conector e em sessão na nuvem (listas, achar o vault, fuso e sessão sem a pasta) | in-progress | 5/7 implementadas |
| SPEC-0095 | boson-atlas: verificação completa depois do deploy — dependências, sinais e funcional | implemented | 11/11 implementadas |
| SPEC-0114 | neutrino-vault: cofre de credenciais pelo agente, agnóstico de gerenciador | approved | 3/5 implementadas |
| SPEC-0124 | gluon-spec: modo autônomo, o trabalho segue dentro de um mandato enquanto a pessoa está fora | approved | 2/8 implementadas |
| SPEC-0141 | fermion: skills que se lembram umas das outras, consultar e guardar o que se aprende no trabalho | proposed | 0/0 implementadas |
| SPEC-0142 | fermion: automelhoria com base no uso real e em pesquisa de mercado | proposed | 0/0 implementadas |

## Grafo de Dependências

Seta contínua: depende da implementação. Seta tracejada: consome contrato.

```mermaid
flowchart LR
  S0028["SPEC-0028<br/>second-brain: padrões de cópia de confl…"]:::proposed
  S0083["SPEC-0083<br/>boson-atlas: coletor de infraestrutura …"]:::proposed
  S0085["SPEC-0085<br/>boson-atlas: guardar o que o agente des…"]:::proposed
  S0120["SPEC-0120<br/>photon-brain e neutrino-vault: detector…"]:::proposed
  S0136["SPEC-0136<br/>gluon-spec: o plano de testes pode cita…"]:::proposed
  S0138["SPEC-0138<br/>gluon-spec: gates em projeto que fica n…"]:::proposed
  S0139["SPEC-0139<br/>gluon-spec: erro claro na configuração …"]:::proposed
  S0140["SPEC-0140<br/>gluon-spec: caminho sensível que não ca…"]:::proposed
  S0143["SPEC-0143<br/>CI: suítes em jobs paralelos, para o PR…"]:::proposed
  subgraph E0016["SPEC-0016 · Second brain: skill de segundo cérebro no Obsidian"]
    S0023["SPEC-0023<br/>second-brain: manutenção do vault (lint)"]:::implemented
  end
  subgraph E0065["SPEC-0065 · gluon-spec: segurança como parte da spec e dos gates"]
    S0132["SPEC-0132<br/>gluon-spec: casos de abuso na spec, por…"]:::implemented
    S0133["SPEC-0133<br/>gluon-spec: varreduras de segurança por…"]:::implemented
    S0134["SPEC-0134<br/>gluon-spec: gatilho de segurança confer…"]:::implemented
    S0135["SPEC-0135<br/>gluon-spec: propriedades testadas com m…"]:::inprogress
  end
  subgraph E0067["SPEC-0067 · Aposentar os nomes técnicos antigos (second-brain, org-atlas) sem quebrar instalações"]
    S0069["SPEC-0069<br/>photon-brain: configuração, mensagens e…"]:::implemented
    S0070["SPEC-0070<br/>boson-atlas: configuração, pasta .boson…"]:::implemented
    S0071["SPEC-0071<br/>boson-atlas: contrato do coletor com o …"]:::implemented
    S0072["SPEC-0072<br/>fermion_doctor e guarda de nomes cobrem…"]:::implemented
    S0073["SPEC-0073<br/>Remoção dos nomes técnicos antigos na v…"]:::approved
  end
  subgraph E0093["SPEC-0093 · photon-brain: uso pelo conector e em sessão na nuvem (listas, achar o vault, fuso e sessão sem a pasta)"]
    S0107["SPEC-0107<br/>photon-brain: acrescentar a notas exist…"]:::implemented
    S0108["SPEC-0108<br/>photon-brain: tipo list para listas de …"]:::approved
    S0113["SPEC-0113<br/>photon-brain: inbox que separa ação de …"]:::approved
  end
  subgraph E0114["SPEC-0114 · neutrino-vault: cofre de credenciais pelo agente, agnóstico de gerenciador"]
    S0116["SPEC-0116<br/>neutrino-vault: store guarda credencial…"]:::implemented
    S0117["SPEC-0117<br/>neutrino-vault: copy e find, recuperar …"]:::implemented
    S0118["SPEC-0118<br/>neutrino-vault: fluxo do agente e refer…"]:::approved
    S0119["SPEC-0119<br/>neutrino-vault: store, copy e find recu…"]:::proposed
  end
  subgraph E0124["SPEC-0124 · gluon-spec: modo autônomo, o trabalho segue dentro de um mandato enquanto a pessoa está fora"]
    S0125["SPEC-0125<br/>gluon-spec: PRs sem conflito de índice …"]:::inprogress
    S0127["SPEC-0127<br/>gluon-spec: mandato e laço, o que fazer…"]:::approved
    S0128["SPEC-0128<br/>gluon-spec: fila de specs, aprovação em…"]:::approved
    S0129["SPEC-0129<br/>gluon-spec: relatório de volta e decisõ…"]:::approved
    S0130["SPEC-0130<br/>fermion: autopilot e continuação automá…"]:::approved
    S0131["SPEC-0131<br/>gluon-spec: achado grave ou repetido vi…"]:::implemented
    S0137["SPEC-0137<br/>fermion: máquina ativa, vigiada e com r…"]:::approved
  end
  S0023 --> S0028
  S0070 --> S0071
  S0069 --> S0072
  S0070 --> S0072
  S0071 --> S0072
  S0069 --> S0073
  S0070 --> S0073
  S0071 --> S0073
  S0072 --> S0073
  S0107 --> S0108
  S0108 --> S0113
  S0116 --> S0117
  S0117 --> S0118
  S0116 --> S0119
  S0117 --> S0119
  S0131 --> S0127
  S0127 --> S0128
  S0127 --> S0129
  S0137 --> S0130
  S0127 -. contrato v2 .-> S0130
  S0131 --> S0132
  S0132 --> S0133
  S0131 --> S0134
  S0132 --> S0134
  S0132 --> S0135
  S0131 --> S0136
  S0129 --> S0137
  S0131 --> S0138
  S0133 --> S0139
  S0134 --> S0140
  S0125 --> S0143
  classDef proposed fill:#fef3c7,stroke:#d97706,color:#111
  classDef approved fill:#dbeafe,stroke:#2563eb,color:#111
  classDef inprogress fill:#ede9fe,stroke:#7c3aed,color:#111
  classDef implemented fill:#dcfce7,stroke:#16a34a,color:#111
  classDef deprecated fill:#f3f4f6,stroke:#9ca3af,color:#6b7280
```

## Todas as Specs

| ID | Título | Tier | Tipo | Status | Criada | Épico | Depende de | Consome contrato |
|---|---|---|---|---|---|---|---|---|
| [SPEC-0001](SPEC-0001-ci-da-skill.md) | CI da skill: testes, lint e arquitetura | full | foundation | implemented | 2026-10-14 | — | — | — |
| [SPEC-0002](SPEC-0002-modo-privado.md) | Modo privado: SDD fora do repositório do time | epic | feature | implemented | 2026-10-14 | — | — | — |
| [SPEC-0003](SPEC-0003-registro-e-spec-root.md) | Registro do usuário e spec_root | full | feature | implemented | 2026-10-14 | SPEC-0002 | — | — |
| [SPEC-0004](SPEC-0004-leak-check.md) | Checagem de vazamento | full | feature | implemented | 2026-10-14 | SPEC-0002 | — | SPEC-0003@1 |
| [SPEC-0005](SPEC-0005-rastreio-sem-marcas.md) | Rastreio sem marcas no repositório | full | feature | implemented | 2026-10-14 | SPEC-0002 | — | SPEC-0003@1 |
| [SPEC-0006](SPEC-0006-pr-neutro-e-convencoes.md) | PR neutro, convenções do time e documentação do modo privado | full | feature | implemented | 2026-10-14 | SPEC-0002 | SPEC-0004, SPEC-0005 | SPEC-0003@1 |
| [SPEC-0007](SPEC-0007-pr-breaking-e-maiuscula.md) | PR do modo completo: breaking changes falso e texto em minúscula | lite | fix | implemented | 2026-10-14 | — | — | — |
| [SPEC-0008](SPEC-0008-spec-root-fora-do-repo.md) | Recusar spec_root dentro do repositório | lite | fix | implemented | 2026-10-14 | — | — | — |
| [SPEC-0009](SPEC-0009-gate-evidence-complemento.md) | gate --run grava o complemento de --evidence | lite | fix | implemented | 2026-10-14 | — | — | — |
| [SPEC-0010](SPEC-0010-isolamento-do-registro-nos-testes.md) | Testes antigos isolados do registro do usuário | lite | fix | implemented | 2026-10-14 | — | — | — |
| [SPEC-0011](SPEC-0011-documentos-vivos-guia-de-jornadas-e-mapa-do-sistema.md) | Documentos vivos: guia de jornadas e mapa do sistema | full | feature | implemented | 2026-10-26 | — | — | SPEC-0003@1 |
| [SPEC-0012](SPEC-0012-leak-check-acha-o-spec-root-tambem-pelo-caminho-nao-resolvid.md) | leak-check acha o spec_root também pelo caminho não resolvido | lite | fix | implemented | 2026-10-26 | — | SPEC-0011 | — |
| [SPEC-0013](SPEC-0013-novidades-da-skill-para-os-projetos-whats-new.md) | Novidades da skill para os projetos (whats-new) | full | feature | implemented | 2026-10-26 | — | — | SPEC-0003@1 |
| [SPEC-0014](SPEC-0014-validate-nao-sugere-a-politica-de-h2-ja-declarada.md) | validate não sugere a política de H2 já declarada | lite | fix | implemented | 2026-10-26 | — | — | — |
| [SPEC-0015](SPEC-0015-rodape-refs-decide-a-spec-do-commit.md) | Rodapé Refs decide a spec do commit | lite | fix | implemented | 2026-10-27 | — | — | — |
| [SPEC-0016](SPEC-0016-second-brain-skill-de-segundo-cerebro-no-obsidian.md) | Second brain: skill de segundo cérebro no Obsidian | epic | feature | implemented | 2026-10-30 | — | — | — |
| [SPEC-0017](SPEC-0017-second-brain-esqueleto-configuracao-em-duas-camadas-onboardi.md) | second-brain: esqueleto, configuração em duas camadas, onboarding e doctor | full | feature | implemented | 2026-10-30 | SPEC-0016 | — | — |
| [SPEC-0018](SPEC-0018-second-brain-busca-e-relacoes-entre-notas.md) | second-brain: busca e relações entre notas | full | feature | implemented | 2026-10-30 | SPEC-0016 | SPEC-0017 | — |
| [SPEC-0019](SPEC-0019-second-brain-fluxo-de-guardar.md) | second-brain: fluxo de guardar | full | feature | implemented | 2026-10-30 | SPEC-0016 | SPEC-0018 | — |
| [SPEC-0020](SPEC-0020-second-brain-fluxo-de-consultar.md) | second-brain: fluxo de consultar | full | feature | implemented | 2026-10-30 | SPEC-0016 | SPEC-0019 | — |
| [SPEC-0021](SPEC-0021-second-brain-inbox-e-captura-pelo-celular.md) | second-brain: inbox e captura pelo celular | full | feature | implemented | 2026-10-30 | SPEC-0016 | SPEC-0019 | — |
| [SPEC-0022](SPEC-0022-second-brain-processadores-de-video-e-documento.md) | second-brain: processadores de vídeo e documento | full | feature | implemented | 2026-10-30 | SPEC-0016 | SPEC-0021 | — |
| [SPEC-0023](SPEC-0023-second-brain-manutencao-do-vault-lint.md) | second-brain: manutenção do vault (lint) | full | feature | implemented | 2026-10-30 | SPEC-0016 | SPEC-0021 | — |
| [SPEC-0024](SPEC-0024-second-brain-exportacao-para-o-notebooklm.md) | second-brain: exportação para o NotebookLM | lite | feature | implemented | 2026-10-30 | SPEC-0016 | SPEC-0020 | — |
| [SPEC-0025](SPEC-0025-second-brain-vault-recem-criado-pelo-obsidian-recebe-a-estru.md) | second-brain: vault recém-criado pelo Obsidian recebe a estrutura padrão | lite | fix | implemented | 2026-10-30 | SPEC-0016 | SPEC-0017 | — |
| [SPEC-0026](SPEC-0026-second-brain-ajustes-da-busca-apontados-na-revisao-da-spec-0.md) | second-brain: ajustes da busca apontados nas revisões das SPEC-0018 e SPEC-0020 | lite | fix | implemented | 2026-10-30 | SPEC-0016 | SPEC-0020 | — |
| [SPEC-0027](SPEC-0027-second-brain-padroes-de-conflito-reais-e-ajustes-do-lint.md) | second-brain: ajustes do lint, da busca e da exportação | lite | fix | implemented | 2026-10-30 | SPEC-0016 | SPEC-0023, SPEC-0024, SPEC-0026 | — |
| [SPEC-0028](SPEC-0028-second-brain-padroes-de-copia-de-conflito-reais-por-provedor.md) | second-brain: padrões de cópia de conflito reais por provedor | lite | feature | proposed | 2026-10-30 | — | SPEC-0023 | — |
| [SPEC-0029](SPEC-0029-org-atlas-mapa-da-organizacao-para-agentes.md) | org-atlas: mapa da organização para agentes | epic | feature | implemented | 2026-10-30 | — | — | — |
| [SPEC-0030](SPEC-0030-org-atlas-probes-consultas-ao-vivo-na-infraestrutura.md) | boson-atlas: probes — consultas ao vivo na infraestrutura | epic | feature | implemented | 2026-10-30 | — | SPEC-0029 | — |
| [SPEC-0031](SPEC-0031-distribuicao-plugin-mcp-marca-e-manutencao.md) | Distribuição do ai-dev-brain: plugin, servidor MCP, marca e manutenção | epic | feature | implemented | 2026-10-30 | — | SPEC-0029 | — |
| [SPEC-0032](SPEC-0032-org-atlas-esqueleto-configuracao-init-e-doctor.md) | org-atlas: esqueleto, configuração em duas camadas, init e doctor | full | feature | implemented | 2026-10-30 | SPEC-0029 | — | — |
| [SPEC-0033](SPEC-0033-org-atlas-scan-contrato-snapshots-diff-redaction.md) | org-atlas: scan com contrato dos coletores, snapshots, diff e redaction | full | feature | implemented | 2026-10-30 | SPEC-0029 | SPEC-0032 | — |
| [SPEC-0034](SPEC-0034-org-atlas-coletores-generic-e-github.md) | org-atlas: coletores generic e GitHub | full | feature | implemented | 2026-10-30 | SPEC-0029 | SPEC-0032 | SPEC-0033@1 |
| [SPEC-0035](SPEC-0035-org-atlas-coletor-argo-cd.md) | org-atlas: coletor Argo CD | full | feature | implemented | 2026-10-30 | SPEC-0029 | SPEC-0032 | SPEC-0033@1 |
| [SPEC-0036](SPEC-0036-org-atlas-cruzamento-grafo-e-paginas.md) | org-atlas: cruzamento de fontes, grafo e páginas geradas | full | feature | implemented | 2026-10-30 | SPEC-0029 | SPEC-0033 | — |
| [SPEC-0037](SPEC-0037-org-atlas-curadoria-de-convencoes.md) | org-atlas: curadoria de convenções | full | feature | implemented | 2026-10-30 | SPEC-0029 | SPEC-0036 | — |
| [SPEC-0038](SPEC-0038-org-atlas-context-com-aviso-de-envelhecimento.md) | org-atlas: context com aviso de envelhecimento | full | feature | implemented | 2026-10-30 | SPEC-0029 | SPEC-0036 | SPEC-0037@2 |
| [SPEC-0039](SPEC-0039-org-atlas-lint.md) | org-atlas: lint do atlas | full | feature | implemented | 2026-10-30 | SPEC-0029 | SPEC-0036 | SPEC-0037@2 |
| [SPEC-0040](SPEC-0040-org-atlas-modo-repositorio-e-modo-local.md) | org-atlas: modo repositório com scan agendado e modo local | full | feature | implemented | 2026-10-30 | SPEC-0029 | SPEC-0039 | — |
| [SPEC-0041](SPEC-0041-sdd-management-org-context-no-discover.md) | sdd-management: org_context no DISCOVER | lite | feature | implemented | 2026-10-30 | SPEC-0029 | SPEC-0038 | — |
| [SPEC-0042](SPEC-0042-second-brain-pastas-sempre-em-kebab-case.md) | second-brain: pastas sempre em kebab-case | lite | feature | implemented | 2026-10-30 | — | SPEC-0016 | — |
| [SPEC-0043](SPEC-0043-second-brain-description-do-skill-md-dentro-do-limite-de-102.md) | second-brain: description do SKILL.md dentro do limite de 1024 caracteres | lite | fix | implemented | 2026-11-02 | — | — | — |
| [SPEC-0044](SPEC-0044-second-brain-captura-e-leitura-pelo-conector-do-provedor.md) | second-brain: captura e leitura pelo conector do provedor | full | feature | implemented | 2026-11-02 | — | SPEC-0021 | — |
| [SPEC-0045](SPEC-0045-sdd-management-teste-de-tempo-do-leak-check-tolerante-a-carg.md) | sdd-management: teste de tempo do leak-check tolerante à carga | lite | fix | implemented | 2026-11-02 | — | — | — |
| [SPEC-0046](SPEC-0046-org-atlas-testes-do-endurecimento-e-regra-de-processo.md) | org-atlas: testes do endurecimento do init e do doctor e regra de processo com alias | lite | fix | implemented | 2026-10-30 | — | SPEC-0033 | — |
| [SPEC-0047](SPEC-0047-org-atlas-ids-de-repositorio-sem-diferenca-de-caixa-entre-co.md) | org-atlas: ids de repositório sem diferença de caixa entre coletores | lite | fix | implemented | 2026-11-02 | — | SPEC-0034, SPEC-0035 | — |
| [SPEC-0048](SPEC-0048-org-atlas-endurecimento-da-curadoria-e-alcance-da-rejeicao.md) | org-atlas: endurecimento da curadoria, do context e do lint, e alcance da rejeição | lite | fix | implemented | 2026-11-02 | — | SPEC-0037, SPEC-0038, SPEC-0039, SPEC-0040 | — |
| [SPEC-0050](SPEC-0050-second-brain-itens-confidenciais-e-cofre-de-senhas.md) | second-brain: itens confidenciais e cofre de senhas | full | feature | implemented | 2026-11-02 | — | SPEC-0023, SPEC-0024, SPEC-0044 | — |
| [SPEC-0051](SPEC-0051-second-brain-versionamento-e-backup-do-vault.md) | second-brain: versionamento e backup do vault | full | feature | implemented | 2026-11-02 | — | SPEC-0017 | — |
| [SPEC-0052](SPEC-0052-second-brain-localizar-o-vault-pelo-conector-em-sessao-sem-c.md) | second-brain: localizar o vault pelo conector em sessão sem configuração | lite | fix | implemented | 2026-11-02 | — | SPEC-0044 | — |
| [SPEC-0053](SPEC-0053-plugin-fermion-e-marketplace-fermion-lab-com-as-skills.md) | Plugin fermion e marketplace fermion-lab com as skills | full | feature | implemented | 2026-11-12 | SPEC-0031 | SPEC-0055 | — |
| [SPEC-0054](SPEC-0054-servidor-mcp-local-do-plugin-com-as-tools-atlas.md) | Servidor MCP local do plugin com as tools atlas | full | feature | implemented | 2026-11-12 | SPEC-0031 | SPEC-0053, SPEC-0055 | — |
| [SPEC-0055](SPEC-0055-renomear-as-skills-para-gluon-spec-photon-brain-e-boson-atla.md) | Renomear as skills para gluon-spec, photon-brain e boson-atlas | full | migration | implemented | 2026-11-12 | SPEC-0031 | SPEC-0029 | — |
| [SPEC-0056](SPEC-0056-fermion-versao-do-plugin-sobe-quando-as-skills-mudam.md) | fermion: versão do plugin sobe quando as skills mudam | lite | feature | implemented | 2026-11-13 | SPEC-0031 | SPEC-0053 | — |
| [SPEC-0057](SPEC-0057-gluon-spec-hook-do-leak-check-sem-caminho-absoluto-da-instal.md) | gluon-spec: hook do leak-check sem caminho absoluto da instalação | lite | fix | implemented | 2026-11-13 | — | SPEC-0053 | — |
| [SPEC-0058](SPEC-0058-hook-de-inicio-de-sessao-e-comando-de-entrada-unica-do-plugi.md) | Hook de início de sessão e comando de entrada única do plugin | full | feature | implemented | 2026-11-13 | SPEC-0031 | SPEC-0053, SPEC-0054 | — |
| [SPEC-0059](SPEC-0059-servidor-mcp-tools-brain-de-leitura-do-segundo-cerebro.md) | Servidor MCP: tools brain de leitura do segundo cérebro | full | feature | implemented | 2026-11-13 | SPEC-0031 | SPEC-0054, SPEC-0058 | — |
| [SPEC-0060](SPEC-0060-servidor-mcp-tools-sdd-de-leitura-do-processo.md) | Servidor MCP: tools sdd de leitura do processo | full | feature | implemented | 2026-11-13 | SPEC-0031 | SPEC-0054, SPEC-0059 | — |
| [SPEC-0061](SPEC-0061-auto-melhoria-aviso-de-instalacao-antiga-com-o-comando-de-at.md) | Auto-melhoria: aviso de instalação antiga com o comando de atualização | full | feature | implemented | 2026-11-13 | SPEC-0031 | SPEC-0058, SPEC-0060 | — |
| [SPEC-0062](SPEC-0062-photon-brain-regra-de-processo-com-alias-e-imports-de-nomes.md) | photon-brain: regra de processo com alias e imports de nomes | lite | fix | implemented | 2026-11-15 | — | SPEC-0046 | — |
| [SPEC-0063](SPEC-0063-gluon-spec-worktree-dir-calculado-a-partir-do-checkout-princ.md) | gluon-spec: worktree_dir calculado a partir do checkout principal | lite | fix | implemented | 2026-11-16 | — | — | — |
| [SPEC-0064](SPEC-0064-photon-brain-titulo-de-nota-confidencial-fora-do-log-md-na-b.md) | photon-brain: título de nota confidencial fora do log.md na busca e no contexto | lite | fix | implemented | 2026-11-16 | — | — | — |
| [SPEC-0065](SPEC-0065-gluon-spec-seguranca-como-parte-da-spec-e-dos-gates.md) | gluon-spec: segurança como parte da spec e dos gates | epic | feature | approved | 2026-11-16 | — | — | — |
| [SPEC-0066](SPEC-0066-dogfooding-o-fermion-valida-e-melhora-o-proprio-repositorio.md) | Dogfooding: o Fermion valida e melhora o próprio repositório | epic | feature | implemented | 2026-11-16 | — | — | — |
| [SPEC-0067](SPEC-0067-aposentar-os-nomes-tecnicos-antigos-second-brain-org-atlas-s.md) | Aposentar os nomes técnicos antigos (second-brain, org-atlas) sem quebrar instalações | epic | migration | approved | 2026-11-16 | — | — | — |
| [SPEC-0068](SPEC-0068-gluon-spec-hook-do-leak-check-acha-a-ferramenta-depois-de-up.md) | gluon-spec: hook do leak-check acha a ferramenta depois de update do plugin ou remoção da cópia | lite | fix | implemented | 2026-11-16 | — | — | — |
| [SPEC-0069](SPEC-0069-photon-brain-configuracao-mensagens-e-backups-com-o-nome-nov.md) | photon-brain: configuração, mensagens e backups com o nome novo e leitura dupla | full | migration | implemented | 2026-11-16 | SPEC-0067 | — | — |
| [SPEC-0070](SPEC-0070-boson-atlas-configuracao-pasta-boson-atlas-e-mensagens-com-o.md) | boson-atlas: configuração, pasta .boson-atlas e mensagens com o nome novo e leitura dupla | full | migration | implemented | 2026-11-16 | SPEC-0067 | — | — |
| [SPEC-0071](SPEC-0071-boson-atlas-contrato-do-coletor-com-o-nome-boson-atlas-org-a.md) | boson-atlas: contrato do coletor com o nome boson-atlas, org-atlas aceito | full | migration | implemented | 2026-11-16 | SPEC-0067 | SPEC-0070 | — |
| [SPEC-0072](SPEC-0072-fermion-doctor-e-guarda-de-nomes-cobrem-os-nomes-tecnicos-an.md) | fermion_doctor e guarda de nomes cobrem os nomes técnicos antigos | lite | feature | implemented | 2026-11-16 | SPEC-0067 | SPEC-0069, SPEC-0070, SPEC-0071 | — |
| [SPEC-0073](SPEC-0073-remocao-dos-nomes-tecnicos-antigos-na-versao-anunciada.md) | Remoção dos nomes técnicos antigos na versão anunciada | lite | refactor | approved | 2026-11-16 | SPEC-0067 | SPEC-0069, SPEC-0070, SPEC-0071, SPEC-0072 | — |
| [SPEC-0074](SPEC-0074-gluon-spec-retrospectiva-entre-projetos-spec-graph-py-retro.md) | gluon-spec: retrospectiva entre projetos (spec_graph.py retro) | full | feature | implemented | 2026-11-17 | SPEC-0066 | — | — |
| [SPEC-0075](SPEC-0075-boson-atlas-mapa-de-acesso-observabilidade-e-validacao-por-a.md) | boson-atlas: mapa de acesso, observabilidade e validação por ambiente e serviço | epic | feature | implemented | 2026-11-17 | — | — | — |
| [SPEC-0076](SPEC-0076-boson-atlas-coletor-argocd-reconhece-nome-do-servico-sufixos.md) | boson-atlas: coletor argocd reconhece nome do serviço, sufixos .NET, filas e tópicos | lite | fix | implemented | 2026-11-17 | — | — | — |
| [SPEC-0077](SPEC-0077-boson-atlas-mais-de-uma-organizacao-por-maquina.md) | boson-atlas: mais de uma organização por máquina | epic | feature | implemented | 2026-11-17 | — | — | — |
| [SPEC-0078](SPEC-0078-gluon-spec-ajustes-do-processo-apontados-pela-primeira-retro.md) | gluon-spec: ajustes do processo apontados pela primeira retrospectiva | full | feature | implemented | 2026-11-17 | SPEC-0066 | SPEC-0074 | — |
| [SPEC-0079](SPEC-0079-boson-atlas-varios-atlas-na-configuracao-local-e-escolha-por.md) | boson-atlas: vários atlas na configuração local e escolha por --atlas | full | feature | implemented | 2026-11-18 | SPEC-0077 | — | — |
| [SPEC-0080](SPEC-0080-boson-atlas-atlas-escolhido-pelo-remote-do-projeto-nas-tools.md) | boson-atlas: atlas escolhido pelo remote do projeto, nas tools MCP e no início da sessão | full | feature | implemented | 2026-11-18 | SPEC-0077 | SPEC-0079 | SPEC-0079@1 |
| [SPEC-0081](SPEC-0081-gluon-spec-org-context-escolhe-o-atlas-no-discover.md) | gluon-spec: org_context escolhe o atlas no DISCOVER | lite | feature | implemented | 2026-11-18 | SPEC-0077 | — | SPEC-0079@1 |
| [SPEC-0082](SPEC-0082-boson-atlas-servico-ligado-ao-repositorio-do-codigo-pela-ima.md) | boson-atlas: serviço ligado ao repositório do código pela imagem e caminho de entrega no build | full | feature | implemented | 2026-11-19 | — | — | — |
| [SPEC-0083](SPEC-0083-boson-atlas-coletor-de-infraestrutura-como-codigo-stacks-pro.md) | boson-atlas: coletor de infraestrutura como código (stacks, providers e recursos) | full | feature | proposed | 2026-11-19 | — | — | — |
| [SPEC-0084](SPEC-0084-boson-atlas-contas-de-nuvem-operacao-fornecedores-e-ciclo-de.md) | boson-atlas: contas de nuvem, operação, fornecedores e ciclo de vida no modelo | epic | feature | proposed | 2026-11-19 | — | — | — |
| [SPEC-0085](SPEC-0085-boson-atlas-guardar-o-que-o-agente-descobre-notas-propostas.md) | boson-atlas: guardar o que o agente descobre (notas propostas e confirmadas) e cobertura do atlas | full | feature | proposed | 2026-11-19 | — | — | — |
| [SPEC-0086](SPEC-0086-boson-atlas-e-gluon-spec-caminho-de-entrega-no-context-e-rot.md) | boson-atlas e gluon-spec: caminho de entrega no context e roteiro de verificação depois do merge | full | feature | implemented | 2026-11-20 | — | — | — |
| [SPEC-0087](SPEC-0087-boson-atlas-mapa-de-acesso-ambientes-marcados-workloads-e-ac.md) | boson-atlas: mapa de acesso — ambientes marcados, workloads e acesso local por cluster | full | feature | implemented | 2026-11-22 | SPEC-0075 | — | — |
| [SPEC-0088](SPEC-0088-boson-atlas-nucleo-do-probe-contrato-de-adaptador-verbos-per.md) | boson-atlas: núcleo do probe — contrato de adaptador, verbos permitidos, ambientes e registro local | full | feature | implemented | 2026-11-22 | SPEC-0030 | — | SPEC-0087@3 |
| [SPEC-0089](SPEC-0089-boson-atlas-adaptador-de-probe-de-runtime-kubernetes-estado.md) | boson-atlas: adaptador de probe de runtime (Kubernetes: estado, eventos e logs) | full | feature | implemented | 2026-11-22 | SPEC-0030 | SPEC-0088 | — |
| [SPEC-0090](SPEC-0090-boson-atlas-verify-foto-antes-do-merge-comparacao-depois-do.md) | boson-atlas: verify — foto antes do merge, comparação depois do deploy e veredito | full | feature | implemented | 2026-11-22 | SPEC-0075 | SPEC-0088, SPEC-0089 | — |
| [SPEC-0091](SPEC-0091-gluon-spec-verificacao-ativa-no-g6-com-atlas-py-verify.md) | gluon-spec: verificação ativa no G6 com atlas.py verify | full | feature | implemented | 2026-11-22 | SPEC-0075 | SPEC-0090 | — |
| [SPEC-0092](SPEC-0092-boson-atlas-mascara-de-segredos-robusta-padroes-separados-e.md) | boson-atlas: máscara de segredos robusta (padrões separados e tempo limitado) | lite | fix | implemented | 2026-11-23 | — | — | — |
| [SPEC-0093](SPEC-0093-photon-brain-uso-pelo-conector-e-em-sessao-na-nuvem-listas-a.md) | photon-brain: uso pelo conector e em sessão na nuvem (listas, achar o vault, fuso e sessão sem a pasta) | epic | feature | in-progress | 2026-11-23 | — | — | — |
| [SPEC-0094](SPEC-0094-boson-atlas-teste-da-ordem-fina-dos-logs-instavel-o-kubectl.md) | boson-atlas: teste da ordem fina dos logs instável (o kubectl falso recalcula o agora a cada chamada) | lite | fix | implemented | 2026-11-23 | — | — | — |
| [SPEC-0095](SPEC-0095-boson-atlas-verificacao-completa-depois-do-deploy-dependenci.md) | boson-atlas: verificação completa depois do deploy — dependências, sinais e funcional | epic | feature | implemented | 2026-11-24 | — | SPEC-0075 | — |
| [SPEC-0096](SPEC-0096-boson-atlas-probe-2-recursos-do-grafo-como-alvo-e-acesso-loc.md) | boson-atlas: probe@2 — recursos do grafo como alvo e acesso local à nuvem e ao banco | full | feature | implemented | 2026-11-24 | SPEC-0095 | — | — |
| [SPEC-0097](SPEC-0097-boson-atlas-coletor-aws-oficial-bancos-caches-filas-topicos.md) | boson-atlas: coletor aws oficial — bancos, caches, filas, tópicos e assinaturas | full | feature | implemented | 2026-11-24 | SPEC-0095 | — | — |
| [SPEC-0098](SPEC-0098-boson-atlas-adaptador-de-mensageria-aws-filas-dlq-e-assinatu.md) | boson-atlas: adaptador de mensageria aws — filas, DLQ e assinaturas | full | feature | implemented | 2026-11-24 | SPEC-0095 | SPEC-0096 | — |
| [SPEC-0099](SPEC-0099-boson-atlas-adaptador-postgres-so-de-leitura-migrations-e-ta.md) | boson-atlas: adaptador postgres só de leitura — migrations e tabelas | full | feature | implemented | 2026-11-24 | SPEC-0095 | SPEC-0096 | — |
| [SPEC-0100](SPEC-0100-boson-atlas-adaptador-cloudwatch-sinais-das-dependencias.md) | boson-atlas: adaptador cloudwatch — sinais das dependências | full | feature | implemented | 2026-11-24 | SPEC-0095 | SPEC-0096 | — |
| [SPEC-0101](SPEC-0101-boson-atlas-adaptador-de-simulacao-de-iam-permissao-do-workl.md) | boson-atlas: adaptador de simulação de IAM — permissão do workload no recurso | full | feature | implemented | 2026-11-24 | SPEC-0095 | SPEC-0096 | — |
| [SPEC-0102](SPEC-0102-boson-atlas-verify-2-dependencias-e-sinais-na-foto-e-na-comp.md) | boson-atlas: verify@2 — dependências e sinais na foto e na comparação | full | feature | implemented | 2026-11-24 | SPEC-0095 | SPEC-0096 | — |
| [SPEC-0103](SPEC-0103-boson-atlas-validacao-funcional-em-teste-jornadas-e-suites-c.md) | boson-atlas: validação funcional em teste — jornadas e suítes curadas | full | feature | implemented | 2026-11-24 | SPEC-0095 | SPEC-0102, SPEC-0104 | — |
| [SPEC-0104](SPEC-0104-boson-atlas-onboarding-do-acesso-e-metricas-de-uso-das-probe.md) | boson-atlas: onboarding do acesso e métricas de uso das probes | full | feature | implemented | 2026-11-24 | SPEC-0095 | SPEC-0096 | — |
| [SPEC-0105](SPEC-0105-gluon-spec-g6-com-verify-2-e-validacao-funcional.md) | gluon-spec: G6 com verify@2, acompanhamento da entrega e validação funcional | full | feature | implemented | 2026-11-24 | SPEC-0095 | SPEC-0102, SPEC-0103, SPEC-0106 | — |
| [SPEC-0106](SPEC-0106-boson-atlas-acompanhar-a-entrega-de-um-commit-pipeline-image.md) | boson-atlas: acompanhar a entrega de um commit — pipeline, imagem, GitOps e rollout | full | feature | implemented | 2026-11-24 | SPEC-0095 | SPEC-0096 | — |
| [SPEC-0107](SPEC-0107-photon-brain-acrescentar-a-notas-existentes-append-e-new-not.md) | photon-brain: acrescentar a notas existentes (append e new-note --body-file) | full | feature | implemented | 2026-11-26 | SPEC-0093 | — | — |
| [SPEC-0108](SPEC-0108-photon-brain-tipo-list-para-listas-de-consulta-e-list-add.md) | photon-brain: tipo list para listas de consulta e list add | full | feature | approved | 2026-11-26 | SPEC-0093 | SPEC-0107 | — |
| [SPEC-0109](SPEC-0109-photon-brain-fuso-horario-nas-datas-das-capturas-e-do-log.md) | photon-brain: fuso horário nas datas das capturas e do log | full | feature | implemented | 2026-11-26 | SPEC-0093 | — | — |
| [SPEC-0110](SPEC-0110-photon-brain-conector-e-sessao-na-nuvem-achar-o-vault-ler-a.md) | photon-brain: conector e sessão na nuvem — achar o vault, ler a config e conectar só a pasta | full | feature | implemented | 2026-11-26 | SPEC-0093 | — | — |
| [SPEC-0111](SPEC-0111-photon-brain-brain-py-sem-assets-quando-o-vault-ja-tem-a-con.md) | photon-brain: brain.py sem assets/ quando o vault já tem a configuração | full | feature | implemented | 2026-11-26 | SPEC-0093 | — | — |
| [SPEC-0112](SPEC-0112-photon-brain-segredo-na-inbox-lint-e-inbox-list-avisam-sem-m.md) | photon-brain: segredo na inbox — lint e inbox list avisam sem mostrar o valor | full | feature | implemented | 2026-11-26 | SPEC-0093 | — | — |
| [SPEC-0113](SPEC-0113-photon-brain-inbox-que-separa-acao-de-conhecimento-e-listas.md) | photon-brain: inbox que separa ação de conhecimento e listas de tarefas por contexto | full | feature | approved | 2026-11-26 | SPEC-0093 | SPEC-0108 | — |
| [SPEC-0114](SPEC-0114-neutrino-vault-cofre-de-credenciais-pelo-agente-agnostico-de.md) | neutrino-vault: cofre de credenciais pelo agente, agnóstico de gerenciador | epic | feature | approved | 2026-12-01 | — | — | — |
| [SPEC-0115](SPEC-0115-neutrino-vault-fundacao-da-skill-configuracao-local-doctor-e.md) | neutrino-vault: fundação da skill (configuração local, doctor e registro no plugin) | full | feature | implemented | 2026-12-01 | SPEC-0114 | — | — |
| [SPEC-0116](SPEC-0116-neutrino-vault-store-guarda-credencial-pelo-prompt-do-gerenc.md) | neutrino-vault: store guarda credencial pelo prompt do gerenciador | full | feature | implemented | 2026-12-01 | SPEC-0114 | SPEC-0115 | — |
| [SPEC-0117](SPEC-0117-neutrino-vault-copy-e-find-recuperar-sem-mostrar.md) | neutrino-vault: copy e find, recuperar sem mostrar | full | feature | implemented | 2026-12-01 | SPEC-0114 | SPEC-0116 | — |
| [SPEC-0118](SPEC-0118-neutrino-vault-fluxo-do-agente-e-referencia-no-photon-brain.md) | neutrino-vault: fluxo do agente e referência no photon-brain | full | feature | approved | 2026-12-01 | SPEC-0114 | SPEC-0117 | — |
| [SPEC-0119](SPEC-0119-neutrino-vault-store-recusa-titulo-e-grupo-que-comecam-com-h.md) | neutrino-vault: store, copy e find recusam nome e termo que começam com hífen | lite | fix | proposed | 2026-12-11 | SPEC-0114 | SPEC-0116, SPEC-0117 | — |
| [SPEC-0120](SPEC-0120-photon-brain-e-neutrino-vault-detector-de-segredo-pega-rotul.md) | photon-brain e neutrino-vault: detector de segredo pega rótulo com valor na linha seguinte e frase | lite | fix | proposed | 2026-12-11 | — | — | — |
| [SPEC-0121](SPEC-0121-photon-brain-guia-cursos-de-plataformas-de-membros.md) | photon-brain: guia para guardar cursos de plataformas de membros | lite | feature | implemented | 2026-12-17 | — | — | — |
| [SPEC-0122](SPEC-0122-photon-brain-guia-de-cursos-com-api-da-plataforma-mediastrea.md) | photon-brain: guia de cursos com API da plataforma, Mediastream, curso grande e liberação aos poucos | lite | feature | implemented | 2026-12-18 | — | — | — |
| [SPEC-0123](SPEC-0123-fermion-o-que-e-o-conjunto-e-seus-principios-com-agnostico-e.md) | Fermion: o que é o conjunto e seus princípios, com agnóstico em primeiro | lite | feature | implemented | 2026-12-23 | — | — | — |
| [SPEC-0124](SPEC-0124-gluon-spec-modo-autonomo-o-trabalho-segue-dentro-de-um-manda.md) | gluon-spec: modo autônomo, o trabalho segue dentro de um mandato enquanto a pessoa está fora | epic | feature | approved | 2026-12-23 | — | — | — |
| [SPEC-0125](SPEC-0125-gluon-spec-prs-sem-conflito-de-indice-e-versao.md) | gluon-spec: PRs sem conflito de índice e versão | full | feature | in-progress | 2026-12-23 | SPEC-0124 | — | — |
| [SPEC-0126](SPEC-0126-gluon-spec-so-os-testes-afetados-ate-o-g5.md) | gluon-spec: só os testes afetados até o G5 | full | feature | implemented | 2026-12-23 | SPEC-0124 | — | — |
| [SPEC-0127](SPEC-0127-gluon-spec-mandato-e-laco-o-que-fazer-agora-ou-por-que-parar.md) | gluon-spec: mandato e laço, o que fazer agora ou por que parar | full | feature | approved | 2026-12-23 | SPEC-0124 | SPEC-0131 | — |
| [SPEC-0128](SPEC-0128-gluon-spec-fila-de-specs-aprovacao-em-lote-e-pelo-celular.md) | gluon-spec: fila de specs, aprovação em lote e pelo celular | full | feature | approved | 2026-12-23 | SPEC-0124 | SPEC-0127 | — |
| [SPEC-0129](SPEC-0129-gluon-spec-relatorio-de-volta-e-decisoes-a-confirmar.md) | gluon-spec: relatório de volta e decisões a confirmar | full | feature | approved | 2026-12-23 | SPEC-0124 | SPEC-0127 | — |
| [SPEC-0130](SPEC-0130-fermion-autopilot-e-continuacao-automatica-no-claude-code.md) | fermion: autopilot e continuação automática no Claude Code | full | feature | approved | 2026-12-23 | SPEC-0124 | SPEC-0137 | SPEC-0127@2 |
| [SPEC-0131](SPEC-0131-gluon-spec-achado-grave-ou-repetido-vira-protecao-automatica.md) | gluon-spec: achado grave ou repetido vira proteção automática | full | feature | implemented | 2026-12-23 | SPEC-0124 | — | — |
| [SPEC-0132](SPEC-0132-gluon-spec-casos-de-abuso-na-spec-por-tipo-de-mudanca.md) | gluon-spec: casos de abuso na spec, por tipo de mudança | full | feature | implemented | 2026-12-23 | SPEC-0065 | SPEC-0131 | — |
| [SPEC-0133](SPEC-0133-gluon-spec-varreduras-de-seguranca-por-camada-com-ausencia-v.md) | gluon-spec: varreduras de segurança por camada, com ausência visível | full | feature | implemented | 2026-12-23 | SPEC-0065 | SPEC-0132 | — |
| [SPEC-0134](SPEC-0134-gluon-spec-gatilho-de-seguranca-conferido-pelos-arquivos-e-r.md) | gluon-spec: gatilho de segurança conferido pelos arquivos e roteiro do revisor | full | feature | implemented | 2026-12-23 | SPEC-0065 | SPEC-0131, SPEC-0132 | — |
| [SPEC-0135](SPEC-0135-gluon-spec-propriedades-testadas-com-muitas-entradas.md) | gluon-spec: propriedades testadas com muitas entradas | full | feature | in-progress | 2026-12-23 | SPEC-0065 | SPEC-0132 | — |
| [SPEC-0136](SPEC-0136-gluon-spec-o-plano-de-testes-pode-citar-teste-de-outra-spec.md) | gluon-spec: o plano de testes pode citar teste de outra spec | lite | fix | proposed | 2026-12-23 | — | SPEC-0131 | — |
| [SPEC-0137](SPEC-0137-fermion-maquina-ativa-vigiada-e-com-retomada-no-modo-autonom.md) | fermion: máquina ativa, vigiada e com retomada no modo autônomo | full | feature | approved | 2026-12-23 | SPEC-0124 | SPEC-0129 | — |
| [SPEC-0138](SPEC-0138-gluon-spec-gates-em-projeto-que-fica-numa-subpasta-do-reposi.md) | gluon-spec: gates em projeto que fica numa subpasta do repositório | lite | fix | proposed | 2026-12-23 | — | SPEC-0131 | — |
| [SPEC-0139](SPEC-0139-gluon-spec-erro-claro-na-configuracao-que-o-leitor-nao-enten.md) | gluon-spec: erro claro na configuração que o leitor não entende | lite | fix | proposed | 2026-12-23 | — | SPEC-0133 | — |
| [SPEC-0140](SPEC-0140-gluon-spec-caminho-sensivel-que-nao-casa-ou-fica-fora-dos-co.md) | gluon-spec: caminho sensível que não casa ou fica fora dos commits da spec | lite | fix | proposed | 2026-12-23 | — | SPEC-0134 | — |
| [SPEC-0141](SPEC-0141-fermion-skills-que-se-lembram-umas-das-outras-consultar-e-gu.md) | fermion: skills que se lembram umas das outras, consultar e guardar o que se aprende no trabalho | epic | feature | proposed | 2026-12-23 | — | — | — |
| [SPEC-0142](SPEC-0142-fermion-automelhoria-com-base-no-uso-real-e-em-pesquisa-de-m.md) | fermion: automelhoria com base no uso real e em pesquisa de mercado | epic | feature | proposed | 2026-12-23 | — | — | — |
| [SPEC-0143](SPEC-0143-ci-suites-em-jobs-paralelos-para-o-pr-esperar-menos.md) | CI: suítes em jobs paralelos, para o PR esperar menos | lite | feature | proposed | 2026-12-23 | — | SPEC-0125 | — |

## ADRs

| ID | Título | Status | Garantido por (G3) |
|---|---|---|---|
| [ADR-0001](../adr/ADR-0001-arquitetura-e-fronteiras.md) | Arquitetura e fronteiras | accepted | SPEC-0001 |
| [ADR-0002](../adr/ADR-0002-estrategia-de-testes.md) | Estratégia de testes | accepted | SPEC-0001 |
| [ADR-0003](../adr/ADR-0003-qualidade-de-codigo.md) | Qualidade de código | accepted | SPEC-0001 |
| [ADR-0005](../adr/ADR-0005-fluxo-de-mudanca.md) | Fluxo de mudança e versionamento da skill | accepted | N/A — repositório privado no plano gratuito do GitHub não tem proteção de branch; `validate` aponta commits diretos e merges fora de PR |
| [ADR-0006](../adr/ADR-0006-modo-privado.md) | Modo privado: estado do SDD fora do repositório | accepted | SPEC-0003 |
| [ADR-0007](../adr/ADR-0007-fronteiras-da-skill-second-brain.md) | Fronteiras da skill second-brain | accepted | SPEC-0017 |
| [ADR-0008](../adr/ADR-0008-armazenamento-do-vault-e-sincronizacao-entre-dispositivos.md) | Armazenamento do vault e sincronização entre dispositivos | accepted | SPEC-0017 |
| [ADR-0009](../adr/ADR-0009-processadores-externos-de-arquivos.md) | Processadores externos de arquivos | accepted | SPEC-0022 |
| [ADR-0010](../adr/ADR-0010-fronteiras-da-skill-org-atlas.md) | Fronteiras da skill org-atlas | accepted | SPEC-0029 |
| [ADR-0011](../adr/ADR-0011-modelo-neutro-do-atlas-e-contrato-dos-coletores.md) | Modelo neutro do atlas e contrato dos coletores | accepted | SPEC-0033 |
| [ADR-0012](../adr/ADR-0012-curadoria-de-convencoes-do-atlas.md) | Curadoria de convenções do atlas | accepted | SPEC-0037 |
| [ADR-0013](../adr/ADR-0013-conector-do-provedor-como-canal-de-captura-e-leitura.md) | Conector do provedor como canal de captura e leitura | accepted | SPEC-0044 |
| [ADR-0014](../adr/ADR-0014-itens-confidenciais-referencia-ao-cofre-e-opacidade.md) | Itens confidenciais: referência ao cofre e opacidade | accepted | SPEC-0050 |
| [ADR-0015](../adr/ADR-0015-rotacao-de-backups-como-unica-remocao-do-brain-py.md) | Rotação de backups como única remoção do brain.py | accepted | SPEC-0051 |
| [ADR-0016](../adr/ADR-0016-o-repositorio-e-o-plugin-fermion.md) | O repositório é o plugin fermion | accepted | tests/plugin/test_plugin.py (SPEC-0053:UT-01, UT-02, UT-05, IT-01) |
| [ADR-0017](../adr/ADR-0017-servidor-mcp-local-como-camada-fina-sobre-as-clis.md) | Servidor MCP local como camada fina sobre as CLIs | accepted | mcp/tests/test_architecture.py (SPEC-0054:UT-07) |
| [ADR-0018](../adr/ADR-0018-nomes-das-skills-gluon-spec-photon-brain-e-boson-atlas.md) | Nomes das skills: gluon-spec, photon-brain e boson-atlas | accepted | tests/plugin/test_skill_names.py (SPEC-0055:UT-01 a UT-04) |
| [ADR-0019](../adr/ADR-0019-auto-melhoria-do-plugin-so-le-e-avisa-nunca-atualiza-sozinha.md) | Auto-melhoria do plugin só lê e avisa, nunca atualiza sozinha | accepted | tests/plugin/test_fermion_doctor.py (SPEC-0061:UT-06) e mcp/tests/test_architecture.py |
| [ADR-0020](../adr/ADR-0020-nomes-tecnicos-novos-com-leitura-dupla-e-remocao-anunciada.md) | Nomes técnicos novos com leitura dupla e remoção anunciada | accepted | — |
| [ADR-0021](../adr/ADR-0021-varios-atlas-por-maquina-e-ordem-de-escolha.md) | Vários atlas por máquina e ordem de escolha | accepted | testes das SPEC-0079 e SPEC-0080 (CH-01, IT-01, IT-02, CT-01) e tests/test_architecture.py |
| [ADR-0022](../adr/ADR-0022-servico-ligado-ao-repositorio-do-codigo-pela-imagem-sem-kind.md) | Serviço ligado ao repositório do código pela imagem, sem kind novo | proposed | testes da SPEC-0082 (CH-01, CT-01, UT-04 a UT-07) |
| [ADR-0023](../adr/ADR-0023-probes-so-de-leitura-por-adaptador-com-verbos-permitidos-pro.md) | Probes só de leitura por adaptador, com verbos permitidos, produção confirmada e registro local | accepted | testes da SPEC-0088 (UT-02 a UT-06, CT-01) e da SPEC-0089 (UT-01, UT-05) |
| [ADR-0024](../adr/ADR-0024-verificacao-depois-do-deploy-por-foto-e-comparacao-com-vered.md) | Verificação depois do deploy por foto e comparação, com veredito e nada guardado no atlas | accepted | testes da SPEC-0090 (UT-03 a UT-06, IT-01) e da SPEC-0091 (UT-01) |
| [ADR-0025](../adr/ADR-0025-probes-de-dependencias-alvo-do-grafo-acesso-local-a-nuvem-e.md) | Probes de dependências: alvo do grafo, acesso local à nuvem e ao banco e contrato probe@2 | accepted | testes da SPEC-0096 (alvo, acesso e máscara) e dos adaptadores SPEC-0098 a SPEC-0101, SPEC-0103 (`suite`) e SPEC-0106 (`github-actions`, `argocd`), que só usam verbos de leitura e nunca shell |
| [ADR-0026](../adr/ADR-0026-verify-2-dependencias-sinais-e-validacao-funcional-so-em-tes.md) | verify@2: dependências, sinais e validação funcional só em teste | accepted | testes da SPEC-0102 (verify@2 sem escrita no atlas, verify@1 aceito, não verificado com motivo) e da SPEC-0103 (funcional só em tier test) |
| [ADR-0027](../adr/ADR-0027-integracoes-do-agente-no-photon-brain-por-orientacao-e-confi.md) | Integrações do agente no photon-brain por orientação e configuração, nunca pelo brain.py | accepted | skills/photon-brain/tests/test_architecture.py (sem módulo de rede no brain.py, ADR-0007) |
| [ADR-0028](../adr/ADR-0028-segredos-numa-skill-propria-pelo-prompt-do-gerenciador-e-so.md) | Segredos numa skill própria, pelo prompt do gerenciador e só por cópia | accepted | skills/neutrino-vault/tests/test_architecture.py (regras em skills/neutrino-vault/tests/vault_architecture_rules.py) |
| [ADR-0029](../adr/ADR-0029-autonomia-por-mandato-em-arquivo-com-nucleo-agnostico-e-adap.md) | Autonomia por mandato em arquivo, com núcleo agnóstico e adaptadores opcionais | accepted | skills/gluon-spec/tests/test_architecture.py (SPEC-0130:UT-04) |
| [ADR-0030](../adr/ADR-0030-seguranca-por-casos-de-abuso-na-spec-com-requisito-asvs-cita.md) | Segurança por casos de abuso na spec, com requisito ASVS citado por versão; varredura complementa | accepted | SPEC-0132:UT-11 (catálogo cobre todos os gatilhos) |
| [ADR-0031](../adr/ADR-0031-indice-changelog-e-versao-mudam-so-num-pr-de-versao.md) | Índice, CHANGELOG e versão mudam só num PR de versão | accepted | SPEC-0125:UT-01 e SPEC-0125:IT-02 |
