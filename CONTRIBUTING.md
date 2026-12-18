# Como contribuir

Obrigado pelo interesse! Este projeto é pequeno e pessoal, então contribuições objetivas são as
mais fáceis de aceitar.

## Antes de começar

- Para mudanças grandes, abra uma *issue* primeiro e descreva o problema e a proposta.
- Leia o [`AGENTS.md`](AGENTS.md): ele resume as convenções do projeto (a menor mudança completa,
  só biblioteca padrão nos scripts Python, segredos sempre fora do repositório).
- Nunca inclua chaves de API, tokens ou URLs com chave em código, issues, logs ou commits.

## Ambiente de desenvolvimento

```bash
python3 -m venv .venv
.venv/bin/pip install pytest ruff pre-commit shellcheck-py
.venv/bin/pre-commit install      # roda lint, formatação e varredura de segredos a cada commit
make check                        # lint + testes (o mesmo que a CI roda)
```

Os testes não usam rede nem chaves reais. Testes que dependem de provedores ficam em
`scripts/` e `bench/` e são rodados à mão.

## Pull requests

A branch `main` é protegida: **ninguém envia commits direto para ela**, nem o mantenedor. Toda
mudança entra por pull request, que só pode ser integrado com a CI passando (lint e testes em Python
3.10 e 3.13 e varredura de segredos) e com as conversas resolvidas. Os PRs são integrados com
*squash*, e o branch é apagado depois.

1. Faça um **fork** do repositório (botão *Fork* no GitHub) e clone o seu fork.
2. Crie um *branch* a partir de `main` (`feat/…`, `fix/…`, `docs/…`).
3. Faça commits pequenos no padrão [Conventional Commits](https://www.conventionalcommits.org/pt-br/)
   (`feat:`, `fix:`, `docs:`, `test:`, `refactor:`, `chore:`).
4. Rode `make check` e registre mudanças visíveis no [`CHANGELOG.md`](CHANGELOG.md), em "Não lançado".
5. Envie o branch para o **seu fork** e abra o PR contra `main` deste repositório, preenchendo o
   modelo: o que mudou, por quê e como foi testado.
6. Responda aos comentários da revisão; um novo envio descarta aprovações anteriores.

Para manter o fork atualizado: `git remote add upstream https://github.com/duckdogersxd/agente-opensource.git`
e depois `git fetch upstream && git rebase upstream/main`.

## Mudanças em modelos e provedores

Os modelos padrão do `iniciar.sh` vêm de testes registrados em `docs/modelos.md`. Ao trocar um modelo:

- confirme que o ID existe com `make catalogo`;
- teste o modelo numa tarefa real pelo agente (`agente run --model <id> "..."`) e descreva no PR;
- atualize `tests/test_iniciar.py`, `scripts/configurar.py` (se mudar o modelo de teste) e `docs/modelos.md`.

## Código de conduta

Este projeto segue o [Código de Conduta](CODE_OF_CONDUCT.md). Ao participar, você concorda com ele.
