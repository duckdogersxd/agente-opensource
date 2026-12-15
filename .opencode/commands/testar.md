---
description: Escreve e roda testes para o código indicado
agent: testador
subagent: true
---
Escreva testes automatizados para $ARGUMENTS.

- Use `pytest` em `tests/` para Python (crie a pasta se não existir) e siga o estilo dos testes existentes.
- Cubra o caminho feliz, os casos de borda e pelo menos um caso de erro.
- Não use rede, chaves reais nem arquivos `.env`; simule chamadas externas.
- Rode os testes e relate o que passou e o que falhou, com a saída relevante.
- Se um teste revelar um bug no código, descreva o bug; não altere o código testado sem pedir.
