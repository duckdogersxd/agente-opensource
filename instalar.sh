#!/usr/bin/env bash
# Instala o agente-opensource no Ubuntu (inclusive no Windows, pelo WSL). Pode rodar de novo à vontade.
#
#   1. instala pelo apt o que faltar: git, python3 e bubblewrap (pede a sua senha do Ubuntu);
#   2. instala o OpenCode na versão testada (binário oficial, SHA-256 conferido), o comando `agente`
#      e a pasta de chaves (scripts/instalar.py);
#   3. oferece o passo a passo das contas gratuitas (agente configurar).
#
# Uso: ./instalar.sh
set -euo pipefail
cd "$(dirname "$0")"

if [ "$(uname -s)" != Linux ]; then
  echo "Este instalador é para Ubuntu/Linux (no Windows, rode dentro do Ubuntu do WSL; veja docs/instalacao-windows.md)."
  exit 1
fi

echo "== Instalando o agente-opensource =="
faltam=()
for par in git:git python3:python3 bwrap:bubblewrap; do
  command -v "${par%%:*}" >/dev/null 2>&1 || faltam+=("${par##*:}")
done
if [ ${#faltam[@]} -gt 0 ]; then
  if ! command -v apt-get >/dev/null 2>&1; then
    echo "Instale estes pacotes e rode de novo: ${faltam[*]}"
    exit 1
  fi
  SUDO=""
  if [ "$(id -u)" -ne 0 ]; then
    SUDO=sudo
    echo "Vou instalar: ${faltam[*]}."
    echo "O Ubuntu vai pedir a sua senha (ao digitar, nada aparece na tela; é normal)."
  fi
  $SUDO apt-get update -qq
  $SUDO apt-get install -y -qq "${faltam[@]}"
fi

python3 scripts/instalar.py

# O Ubuntu põe ~/.local/bin no PATH ao abrir o terminal; garante também nos terminais do VS Code.
if ! grep -qs 'agente-opensource' "$HOME/.bashrc"; then
  # shellcheck disable=SC2016 # o $HOME e o $PATH são para o .bashrc expandir, não agora
  printf '\nexport PATH="$HOME/.local/bin:$PATH"  # agente-opensource\n' >>"$HOME/.bashrc"
fi
export PATH="$HOME/.local/bin:$PATH"

echo
if [ -t 0 ] && read -r -p "Configurar agora as contas gratuitas? [S/n] " resposta && [[ ! "$resposta" =~ ^[nN] ]]; then
  python3 scripts/configurar.py
else
  echo "Quando quiser, rode: agente configurar"
fi
echo
echo "Feche e abra o terminal para o comando 'agente' funcionar em qualquer pasta."
