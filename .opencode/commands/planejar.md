---
description: Cria um plano de implementação revisável antes de editar código
agent: plan
---
Crie um plano para: $ARGUMENTS

1. Explore o código relevante (use o subagente explore para buscas amplas) e liste o que encontrou.
2. Salve o plano em `.opencode/plans/<nome-curto-da-tarefa>.md` com estas seções:
   - **Objetivo**: o resultado esperado, em uma ou duas frases.
   - **Contexto**: arquivos e funções envolvidos, com caminho:linha.
   - **Passos**: lista numerada de mudanças pequenas, cada uma com o arquivo afetado e
     como verificar (comando ou teste). Marque cada passo com `[ ]`.
   - **Riscos e dúvidas**: o que pode quebrar, decisões que dependem do usuário.
   - **Fora do escopo**: o que não será feito.
3. Não edite nenhum outro arquivo. Termine perguntando se o plano está aprovado.
