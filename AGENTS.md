<!-- sdd:start -->
## Processo de desenvolvimento (SDD)

Este projeto usa Spec-Driven Development. Vale para qualquer mudança de comportamento (feature, bug, refactor, migração), qualquer agente e qualquer modelo:

1. **Carregue a skill `gluon-spec` (antes `sdd-management`) antes de agir.** Sem ela disponível, siga `docs/specs/INDEX.md` e as regras abaixo.
2. **Não dependa da memória da conversa.** Antes de cada passo rode `python3 tools/sdd/spec_graph.py status` (ou `status SPEC-NNNN`) e execute o próximo passo indicado.
3. **Nada é implementado sem spec aprovada pelo humano (H1).** Dúvidas vão para "Questões em Aberto"; paradas, para o "Registro de Impedimentos" (`impede` / `resolve`).
4. **Testes antes do código.** Commit `test(...)` antes de `feat|fix|refactor(...)`. Mensagens em Conventional Commits com rodapé `Refs: SPEC-NNNN`.
5. **Arquitetura, padrões e bibliotecas existentes são mantidos.** Desvio só com spec `type: migration` ou ADR aprovado.
6. **Só o Architect edita `docs/specs/` e `docs/adr/`.** Subagentes reportam; não editam specs.
7. **PRs:** corpo gerado por `spec_graph.py pr SPEC-NNNN`; o CI roda `pr-check` e bloqueia o merge se algo faltar.
8. **Board:** definido em `tracker` no `docs/specs/sdd-config.yml` (`none` = só o repositório).
<!-- sdd:end -->

## Princípios do Fermion

Valem para todas as skills e para qualquer mudança neste repositório:

1. **Agnóstico:** o núcleo é Markdown e scripts Python só com a biblioteca padrão. Recurso de uma ferramenta específica entra só como adaptador opcional.
2. **A pessoa decide:** o agente propõe e executa; aprovação e produção são humanas.
3. **O estado fica nos arquivos,** não na conversa.
4. **Evidência acima de afirmação:** teste antes do código e prova em cada gate.
5. **Script no que é determinístico,** agente no que exige julgamento.
6. **Segredo nunca passa pelo agente.**

Mudança que fere um destes princípios precisa de ADR aprovado.

## Versão do plugin

O PR comum não muda `docs/specs/INDEX.md`, CHANGELOG nem versão (`index_policy: release`, ADR-0031): assim, PRs abertos ao mesmo tempo não conflitam. Também não mexa no `.claude-plugin/plugin.json` fora do PR de versão, porque o último commit que o mudou marca a última versão.

No fim de cada leva, numa branch nova a partir da `main` atualizada, rode `python3 skills/gluon-spec/scripts/spec_graph.py release` e abra o PR de versão só com o que ele mudou. Quem usa o plugin recebe as mudanças quando esse PR entra. A CI confere a regra com `python3 tests/plugin/check_plugin_version.py --base origin/main` (SPEC-0056, SPEC-0125).
