#!/usr/bin/env bash
# Mostra quais chaves de API estão preenchidas em ~/.config/agente-chaves/.env, sem exibir valores
# e sem chamadas de rede. Para testar as chaves de verdade: python3 scripts/testar_provedores.py
# Limites dos planos gratuitos e modelos usados: README.md.
# Uso: ./scripts/verificar_chaves.sh
set -euo pipefail
cd "$(dirname "$0")/.."

CHAVES_DIR="${AGENTE_CHAVES_DIR:-$HOME/.config/agente-chaves}"
ARQUIVO="$CHAVES_DIR/.env"
if [ ! -f "$ARQUIVO" ]; then
  echo "Arquivo $ARQUIVO não existe. Copie o modelo: cp .env.example $ARQUIVO"
  exit 1
fi

# Lê o arquivo num subshell para não exportar nada; imprime só o nome e o estado de cada chave.
(
  set -a
  # shellcheck disable=SC1090
  . "$ARQUIVO"
  set +a
  total=0
  preenchidas=0
  while read -r chave; do
    total=$((total + 1))
    if [ -n "${!chave:-}" ]; then
      preenchidas=$((preenchidas + 1))
      printf '  [OK] %s\n' "$chave"
    else
      printf '  [  ] %s\n' "$chave"
    fi
  done < <(grep -oE '^[A-Z_]+_API_KEY' .env.example | sort -u)
  echo
  echo "$preenchidas de $total chaves preenchidas em $ARQUIVO"
)
