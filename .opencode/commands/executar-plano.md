---
description: Executa um plano aprovado de .opencode/plans/, tarefa por tarefa, e confere os critérios de aceite
agent: build
---
Execute o plano aprovado: $ARGUMENTS

**Antes de começar**
- Se nenhum plano foi indicado, liste as pastas e arquivos de `.opencode/plans/` (menos `arquivo/`)
  e pergunte qual executar.
- Um plano é uma pasta com `spec.md` e `tarefas.md` (formato atual) ou um único `.md` com passos
  `[ ]` (formato antigo; nele, trate cada passo como uma tarefa e pule a conferência dos critérios).
- Leia a spec e as tarefas inteiras. Rodar este comando é a aprovação do plano **como está
  escrito**: nada fora das tarefas e dos critérios de aceite está aprovado. Mude o `Status:` da spec
  para `em execução`.
- Descubra o comando de verificação do projeto (o que o `AGENTS.md` mandar; aqui é `make check`) e
  rode-o uma vez. Se já estiver falhando antes de você mudar algo, pare e mostre a falha.

**Para cada tarefa marcada com `[ ]`, em ordem**
1. Faça a menor mudança que cumpre a tarefa, seguindo o `AGENTS.md`.
2. Rode a verificação da tarefa e depois o comando de verificação do projeto.
3. Se falhar, corrija a causa e rode de novo. **Até 3 tentativas por passo**; na terceira falha,
   pare e mostre o erro, o que você tentou e a sua hipótese.
4. Com tudo verde, marque a tarefa como `[x]` em `tarefas.md`, com uma nota curta se algo diferiu
   do previsto.

**Depois da última tarefa: critérios de aceite**
- Rode o `Verificar:` de cada critério da spec, um por um, e preencha a seção "Verificação final"
  de `tarefas.md` com uma linha por critério: `CA1 ok — <resumo da saída>` ou `CA1 FALHOU — <por quê>`.
- Critério que falhou volta a ser trabalho: corrija dentro do escopo (as mesmas 3 tentativas) ou
  pare e pergunte. Com todos ok, mude o `Status:` da spec para `concluída`.

**Pare e pergunte, sem tentar contornar, quando**
- a tarefa estiver ambígua, o plano estiver errado ou precisar de uma tarefa que não está nele;
- a mudança precisar de arquivos ou comportamentos fora do escopo do plano;
- for preciso apagar arquivos, instalar dependências, mexer em configuração de segurança,
  migrar dados, usar a rede de forma nova ou tocar em credenciais;
- você já tiver feito 15 passos de ferramenta numa mesma tarefa sem concluí-la.

**Nunca** faça commit, push, merge ou publique nada neste comando; isso é o `/entregar`.

**No fim**, responda com: tarefas concluídas e pendentes, a verificação de cada critério de aceite,
a saída final da verificação do projeto (só o resumo), desvios do plano e riscos. Sugira `/revisar`
e depois `/entregar`.
