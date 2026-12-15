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

Os testes não usam rede nem chaves reais. Testes que dependem de provedores ou do Kaggle ficam em
`scripts/` e `bench/` e são rodados à mão.

## Pull requests

1. Crie um *branch* a partir de `main` (`feat/…`, `fix/…`, `docs/…`).
2. Faça commits pequenos no padrão [Conventional Commits](https://www.conventionalcommits.org/pt-br/)
   (`feat:`, `fix:`, `docs:`, `test:`, `refactor:`, `chore:`).
3. Rode `make check` e registre mudanças visíveis no [`CHANGELOG.md`](CHANGELOG.md), em "Não lançado".
4. Preencha o modelo do PR: o que mudou, por quê e como foi testado.

## Mudanças em modelos e provedores

Os modelos padrão do `iniciar.sh` vêm do benchmark em `bench/`. Ao trocar um modelo:

- confirme que o ID existe com `opencode models`;
- rode `python3 bench/benchmark_modelos.py --modelos <trecho-do-id>` e anexe o resultado ao PR;
- atualize `tests/test_iniciar.py` e a tabela de camadas do README.

## Código de conduta

Este projeto segue o [Código de Conduta](CODE_OF_CONDUCT.md). Ao participar, você concorda com ele.
