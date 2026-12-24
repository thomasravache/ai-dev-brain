---
description: Trabalha sozinho nas specs aprovadas até a hora marcada, dentro de um mandato que a pessoa confere e autoriza.
argument-hint: '"<objetivo>" até <hora>'
disable-model-invocation: true
---

Trabalhe sem a pessoa por perto, dentro de um mandato, nesta ordem. Carregue antes a skill `gluon-spec`: a seção *Modo autônomo* vale inteira, e o `spec_graph.py` e o `machine.py` citados aqui estão na pasta `scripts/` dela. Este comando não muda permissão nem configuração.

1. **Pedido:** `$ARGUMENTS`. Sem objetivo, escopo (quais specs ou épico) ou prazo, pergunte; não complete por conta própria. O prazo vai até 24 h à frente. Mostre à pessoa e pare aqui até ela responder "sim":
   - **objetivo**, com as palavras dela, e o nome de quem autoriza;
   - **escopo:** cada spec, dizendo quais já têm o H1. Sem ele, a spec não é implementada;
   - **prazo:** data, hora e fuso;
   - **limites:** o mandato nunca libera H1, produção, gastos, apagar dados nem credenciais. Merge, só se ela liberar agora;
   - **dúvidas:** as que dão para desfazer, você decide e anota, e ela confere na volta; as outras esperam por ela;
   - **como encerrar antes:** `mandate stop --by <nome>`.

   O "sim" vale só para o que foi mostrado. Mudou escopo, prazo ou limite, mostre e pergunte de novo.
2. **Checagem de saída:** confira e mostre o que pode parar o trabalho, com o jeito de resolver:
   - **permissões:** liste os comandos do `docs/specs/sdd-config.yml` que o trabalho vai usar e os que enviam algo para fora (push, abrir PR), para a pessoa ver quais podem pedir resposta. Se a `gluon-spec` instalada tiver o `mandate rehearse` (veja em `mandate --help`), use-o;
   - **conta do git:** `git config user.name`, `git config user.email` e a conta que vai fazer o push e abrir o PR;
   - **árvore limpa:** `git status --short` sem nada;
   - **máquina:** `machine.py check` mede memória, swap, disco e energia (saída 1 = atenção, 2 = crítico).

   Achou algo que pode parar o trabalho? Espere a pessoa resolver ou mandar seguir assim mesmo.
3. **Comece o mandato**, na worktree em que as specs são atualizadas, e guarde em commit o arquivo criado: `mandate start --by <nome> --until <ISO 8601 com fuso> --objective "<palavras da pessoa>" --scope <specs>`. Use `--allow merge` só se ela liberou o merge no passo 1. Se o comando recusar, mostre o erro e pare.
   Logo depois, na mesma pasta, marque a worktree com o ID que ele criou: `python3 "${CLAUDE_PLUGIN_ROOT}/hooks/stop.py" --arm <MAND-NNNN>`. É a marca que liga a continuação automática, só nesta worktree. Se ela não puder ser gravada, conte à pessoa: o mandato vale, mas o trabalho pode parar no fim de um turno.
4. **Máquina ligada:** rode em segundo plano `machine.py keep-awake --until <o mesmo prazo> --mandate <MAND-NNNN>`. Saída 4 é um aviso: não dá para impedir a suspensão nesta máquina. Conte à pessoa e continue.
5. **Trabalhe:** rode `mandate next` antes de cada passo e siga só a resposta dele. Quando ele mandar parar, rode `mandate report` e entregue a saída à pessoa. Os limites da continuação automática estão em `references/autonomy.md`, da skill.
