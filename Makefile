VENV ?= .venv
PY := $(VENV)/bin/python

.PHONY: help venv install uninstall atualizar-opencode catalogo lint format test check diagnostico acompanhar resiliencia memorias uso-csv

help: ## Mostra os comandos
	@grep -E '^[a-z-]+:.*## ' $(MAKEFILE_LIST) | awk -F':.*## ' '{printf "  %-19s %s\n", $$1, $$2}'

venv: ## Cria o ambiente de desenvolvimento
	python3 -m venv $(VENV)
	$(PY) -m pip install -q pytest ruff pre-commit shellcheck-py

install: venv ## Instala o comando `agente` (~/.local/bin) e prepara a pasta de chaves
	python3 scripts/instalar.py

uninstall: ## Tira o comando `agente` (as chaves ficam)
	python3 scripts/instalar.py --remover

atualizar-opencode: ## Instala a versão testada do OpenCode, com cópia do banco (feche as sessões antes)
	python3 scripts/instalar.py --atualizar-opencode

lint: ## Lint de Python e shell
	$(VENV)/bin/ruff check .
	$(VENV)/bin/ruff format --check .
	$(VENV)/bin/shellcheck iniciar.sh scripts/*.sh scripts/agente .opencode/bin/isolar

format: ## Formata o código Python
	$(VENV)/bin/ruff format .
	$(VENV)/bin/ruff check --fix .

test: ## Roda os testes (Python e plugins do OpenCode; os plugins pedem Node 22.18+)
	$(PY) -m pytest -q
	node --test 'tests/plugins/*.test.ts'

check: lint test ## Lint + testes (o mesmo que a CI)

diagnostico: ## Relatório para investigar erros, sem segredos (SESSAO=<id> de `opencode session list`)
	python3 scripts/diagnosticar.py $(if $(SESSAO),--sessao $(SESSAO))

resiliencia: ## Testa 429 e compactação no OpenCode real com um provedor falso (sem rede, ~2 min)
	python3 bench/resiliencia.py

catalogo: ## Lista os modelos gratuitos do catálogo, marcando os novos e os das camadas
	@AGENTE_CATALOGO=1 AGENTE_SO_MOSTRAR=1 ./iniciar.sh

uso-csv: ## Exporta o registro de uso em CSV (make uso-csv > uso.csv)
	@python3 scripts/uso_csv.py

memorias: ## Lista em Markdown o que o agente lembra (plugin memoria)
	python3 scripts/memorias.py

acompanhar: ## Mostra ao vivo contexto, resumos, trocas de modelo e limites (SESSAO=<id> opcional)
	python3 scripts/acompanhar.py $(if $(SESSAO),--sessao $(SESSAO))
