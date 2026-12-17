---
description: Cria a spec (critérios de aceite) e as tarefas de uma mudança antes de editar código
agent: planejador
---
Planeje: $ARGUMENTS

1. Explore o código relevante (use o subagente `explore` para buscas amplas, vários na mesma
   resposta) e liste o que encontrou, com caminho:linha.
2. Escolha um nome curto em minúsculas com hífens (ex.: `exportar-csv`) e crie a pasta
   `.opencode/plans/<nome>/` com dois arquivos:

   **`spec.md`** — o quê e como saber que ficou pronto:
   ```markdown
   # <título>
   Status: proposta
   ## Objetivo
   <o resultado esperado, em uma ou duas frases, do ponto de vista de quem usa>
   ## Critérios de aceite
   - **CA1** <comportamento observável>. Verificar: `<comando ou teste que prova>`
   - **CA2** ...
   ## Contexto
   <arquivos e funções envolvidos, com caminho:linha; decisões e restrições que valem>
   ## Fora do escopo
   ## Dúvidas
   <decisões que dependem do usuário; se houver, pergunte antes de seguir>
   ```

   **`tarefas.md`** — como fazer, em passos pequenos:
   ```markdown
   # Tarefas: <título>
   - [ ] **T1** <mudança> — arquivos: `<caminho>` — atende: CA1 — verificar: `<comando>`
   - [ ] **T2** ...
   ## Verificação final
   <preenchida pelo /executar-plano>
   ```

3. Regras: todo critério tem um comando de verificação que roda sem intervenção (teste, script,
   `make check`, `grep`); toda tarefa atende a pelo menos um critério; tarefas em ordem de
   dependência, cada uma pequena o bastante para um passo de verificação; inclua as tarefas de
   teste e de documentação (e o `CHANGELOG.md`, se o projeto tiver um).
4. Não edite nenhum arquivo fora de `.opencode/plans/<nome>/`. Termine mostrando os critérios de
   aceite e perguntando se a spec está aprovada. Se aprovada, mude o `Status:` para `aprovada`.
   O usuário executa com `/executar-plano <nome>`.
