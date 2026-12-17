---
description: Prepara a entrega: verifica, revisa, resume o diff e propõe commit e PR (só faz commit com aprovação)
agent: build
---
Prepare a entrega das mudanças atuais. $ARGUMENTS

1. **Estado.** Rode `git status --short` e `git diff --stat` (inclua `--staged`). Se não houver
   mudanças, diga isso e pare. Se o branch atual for `main` (ou o branch padrão), avise: o
   commit deve ir para um branch novo (`feat/…`, `fix/…`, `docs/…`), e só crie esse branch se o
   usuário aprovar.
2. **Verificação.** Rode o comando de verificação do projeto (o que o `AGENTS.md` mandar; aqui é
   `make check`). Se falhar, pare e mostre o resumo da falha; não entregue código vermelho.
3. **Revisão.** Chame o subagente `revisor` sobre o diff atual. Se ele apontar problema de
   gravidade alta, pare e mostre-o antes de seguir.
4. **Conferências rápidas**, mostrando o resultado:
   - nenhum arquivo `.env`, chave, token ou senha no diff (procure padrões como `sk-`, `nvapi-`,
     `gsk_`, `API_KEY=` ou cabeçalhos de chave privada `-----BEGIN …`), e nenhum arquivo grande ou gerado sem querer;
   - mudança visível ao usuário registrada no `CHANGELOG.md` (seção "Não lançado"), se o projeto
     tiver um;
   - documentação atualizada se a mudança alterar comandos, configuração ou comportamento.
5. **Plano.** Se a mudança veio de um plano em `.opencode/plans/<nome>/`, confira que todas as
   tarefas estão `[x]` e que a "Verificação final" tem todos os critérios de aceite ok; se não,
   pare e mostre o que falta (sugira `/executar-plano <nome>`).
6. **Proposta**, sem executar nada ainda:
   - mensagem de commit no padrão Conventional Commits (`tipo: descrição curta`, corpo explicando
     o porquê);
   - descrição de PR: o que mudou, por quê, como foi verificado (comandos e resultado) e riscos;
     com plano, liste os critérios de aceite e o resultado de cada um;
   - com plano, arquivar junto com o commit: mudar o `Status:` da spec para `entregue` e mover a
     pasta para `.opencode/plans/arquivo/<AAAA-MM-DD>-<nome>/` (com `git mv`, se já estiver no git).
7. **Aprovação.** Pergunte se pode fazer o commit com essa mensagem (e o arquivamento). Só rode
   `git add`, `git mv` e `git commit` depois de um "sim" explícito. **Push e abertura de PR são uma
   segunda pergunta**, separada; nunca faça push para `main` nem force-push.
