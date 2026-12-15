---
description: Revisa as mudanças atuais (ou o alvo indicado) buscando bugs e falhas de segurança
agent: revisor
subagent: true
---
Revise $ARGUMENTS. Se nada foi indicado, revise as mudanças atuais (`git diff` e `git diff --staged`;
se não for um repositório git, os arquivos alterados mais recentemente).

Para cada problema real, informe: gravidade (alta/média/baixa), arquivo:linha, o cenário concreto
que quebra e a correção sugerida. Verifique também:
- segredos ou chaves no código, em logs ou em mensagens;
- entrada externa usada sem validação (comandos de shell, caminhos, URLs);
- tratamento de erros ausente e casos de borda;
- violações das regras do AGENTS.md.
Não edite arquivos. Se não houver problemas, diga isso em uma linha.
