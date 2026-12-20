#!/usr/bin/env bash
# Abre o OpenCode com as chaves de ~/.config/agente-chaves/ e o servidor do Kaggle, se estiver no ar.
#
# Escolhe um modelo por camada de tarefa (veja bench/resultados/ e o README):
#   ADVISOR  – raciocínio difícil: plan, revisor, raciocinio, /pensar  -> OPENCODE_STRONG_MODEL
#   EXECUÇÃO – trabalho normal: build, testador                        -> OPENCODE_MODEL
#   RÁPIDO   – tarefas simples e já decididas: rapido                  -> OPENCODE_FAST_MODEL
#   AUXILIAR – buscas: explore (Kaggle quando no ar)                   -> OPENCODE_AUX_MODEL
#   TÍTULOS  – títulos de sessão                                       -> OPENCODE_SMALL_MODEL
#   RESUMOS  – compactação da conversa (contexto grande)              -> OPENCODE_COMPACTION_MODEL
#
# A primeira chave preenchida (na ordem da lista abaixo) define as camadas. AIHubMix e Vercel ficam de
# fora da escolha automática (um exige depósito, o outro cartão): fixe-os pelas variáveis de camada. Não há troca
# automática de provedor durante a sessão: se um provedor falhar, use /models no OpenCode.
# Para fixar um modelo, defina a variável da camada em ~/.config/agente-chaves/.env
# (OPENCODE_ADVISOR_MODEL e OPENCODE_EXEC_MODEL também são aceitos como sinônimos).
#
# Uso: ./iniciar.sh [pasta-do-projeto] | ./iniciar.sh run "<mensagem>"
#      AGENTE_SO_MOSTRAR=1 ./iniciar.sh   # só mostra a escolha dos modelos e sai
set -euo pipefail
cd "$(dirname "$0")"
RAIZ="$PWD"
# Ferramentas de desenvolvimento do projeto (ruff, pytest) para o formatador e os testes do agente.
if [ -d .venv/bin ]; then PATH="$PWD/.venv/bin:$PATH"; export PATH; fi

# Segredos ficam fora do projeto, onde as ferramentas do agente (grep, read) não alcançam.
CHAVES_DIR="${AGENTE_CHAVES_DIR:-$HOME/.config/agente-chaves}"
mkdir -p "$CHAVES_DIR" && chmod 700 "$CHAVES_DIR"
for f in .env .env.kaggle; do   # migra arquivos antigos da pasta do projeto
  if [ -f "$f" ] && { [ ! -f "$CHAVES_DIR/$f" ] || [ "$f" -nt "$CHAVES_DIR/$f" ]; }; then
    mv "$f" "$CHAVES_DIR/$f"; chmod 600 "$CHAVES_DIR/$f"
  fi
done
set -a
# shellcheck disable=SC1091
[ -f "$CHAVES_DIR/.env" ] && . "$CHAVES_DIR/.env"
# shellcheck disable=SC1091
[ -f "$CHAVES_DIR/.env.kaggle" ] && . "$CHAVES_DIR/.env.kaggle"
set +a
# O OpenCode lê a chave da Alibaba como DASHSCOPE_API_KEY; o .env.example usa ALIBABA_CLOUD_API_KEY.
if [ -z "${DASHSCOPE_API_KEY:-}" ] && [ -n "${ALIBABA_CLOUD_API_KEY:-}" ]; then
  export DASHSCOPE_API_KEY="$ALIBABA_CLOUD_API_KEY"
fi

# Catálogo de modelos do OpenCode, buscado em paralelo com o teste do Kaggle (conferido mais abaixo).
# --standalone lista com as chaves deste ambiente (o serviço em segundo plano tem as dele). ~1 s.
# Os modelos das camadas ainda não foram escolhidos: sem um valor provisório, o OpenCode registra no
# log um aviso por agente ("configuration normalization diagnostic") a cada abertura.
CATALOGO="" CATALOGO_PID=""
if [ -z "${AGENTE_SEM_VALIDAR:-}" ] && command -v opencode >/dev/null 2>&1; then
  CATALOGO="$(mktemp)"
  p=provisorio/modelo
  OPENCODE_MODEL="$p" OPENCODE_STRONG_MODEL="$p" OPENCODE_FAST_MODEL="$p" OPENCODE_SMALL_MODEL="$p" \
    OPENCODE_COMPACTION_MODEL="$p" OPENCODE_AUX_MODEL="$p" opencode models --standalone >"$CATALOGO" 2>/dev/null &
  CATALOGO_PID=$!
fi

# Sinônimos das variáveis de camada.
OPENCODE_STRONG_MODEL="${OPENCODE_STRONG_MODEL:-${OPENCODE_ADVISOR_MODEL:-}}"
OPENCODE_MODEL="${OPENCODE_MODEL:-${OPENCODE_EXEC_MODEL:-}}"

# Kaggle no ar? (o /health do llama-server não exige chave). Túnel que já caiu não resolve o nome, e
# esperar a resolução custava 6 s a cada abertura; um túnel vivo conecta em menos de 1 s.
KAGGLE_OK=0
if [ -n "${KAGGLE_LLM_BASE_URL:-}" ] &&
  curl -fsS --connect-timeout 2 --max-time 8 "${KAGGLE_LLM_BASE_URL%/v1}/health" >/dev/null 2>&1; then
  KAGGLE_OK=1
fi
KAGGLE_MODEL="kaggle/${KAGGLE_LLM_MODEL:-qwen3.6-35b-a3b}"

# Modelos por provedor (bench/resultados/ e benchmarks públicos; veja docs/modelos.md).
# 1º OpenCode Zen: DeepSeek V4.1 Flash (Intelligence Index 41, pesos abertos, ~240 tok/s), que só
#    funciona dentro do OpenCode. 2º NVIDIA. O Groq gratuito (8 mil tokens/min) não comporta um passo
#    do agente (~7 mil tokens), por isso fica por último e serve para títulos.
# Cada provedor com chave entra também na lista de reservas do `agente run` (scripts/run_reserva.py),
# na mesma ordem; o Groq não, porque o limite gratuito dele não comporta um passo do agente.
RESERVAS=()
pick() { # var_da_chave execução advisor rápido títulos
  [ -n "${!1:-}" ] || return 0
  [ "$1" != GROQ_API_KEY ] && RESERVAS+=("$2")
  if [ -z "${EXEC:-}" ]; then EXEC="$2"; ADVISOR="$3"; FAST="$4"; SMALL="$5"; fi
}
pick OPENCODE_API_KEY   "opencode/deepseek-v4.1-flash-free" "opencode/deepseek-v4.1-flash-free" \
                        "opencode/nemotron-3.5-lightning-free" "opencode/nemotron-3.5-lightning-free"
pick NVIDIA_API_KEY     "nvidia/nvidia/nemotron-3.5-super-vl-120b-a12b" "nvidia/stepfun-ai/step-5-preview" \
                        "nvidia/nvidia/nemotron-3.5-lightning-30b-a3b" "nvidia/nvidia/nemotron-3.5-lightning-30b-a3b"
# Kilo: ~200 req/hora grátis (contra 50 req/dia do OpenRouter); o roteador kilo-auto/free fez 4/4 no
# benchmark de agente (18/12/2026), ~57 s por tarefa.
pick KILO_API_KEY       "kilo/kilo-auto/free" "kilo/nvidia/nemotron-3-ultra-550b-a55b:free" \
                        "kilo/nvidia/nemotron-3.5-lightning:free" "kilo/nvidia/nemotron-3.5-lightning:free"
pick OPENROUTER_API_KEY "openrouter/nvidia/nemotron-3.5-super-vl:free" "openrouter/nvidia/nemotron-3-ultra-550b-a55b:free" \
                        "openrouter/nvidia/nemotron-3.5-lightning:free" "openrouter/nvidia/nemotron-3.5-lightning:free"
pick CEREBRAS_API_KEY   "cerebras/qwen-3.8-27b" "cerebras/gpt-oss-120b" "cerebras/qwen-3.8-27b" "cerebras/gpt-oss-120b"
pick GEMINI_API_KEY     "google/gemini-3.5-flash-lite" "google/gemini-3.5-flash-lite" "google/gemini-3.5-flash-lite" \
                        "google/gemini-3.5-flash-lite"
pick ZHIPU_API_KEY      "zai/glm-4.7-flash" "zai/glm-4.7-flash" "zai/glm-4.7-flash" "zai/glm-4.7-flash"
pick GROQ_API_KEY       "groq/qwen/qwen3.8-27b" "groq/openai/gpt-oss-120b" "groq/openai/gpt-oss-20b" "groq/openai/gpt-oss-20b"
[ "$KAGGLE_OK" = 1 ] && RESERVAS+=("$KAGGLE_MODEL")
if [ -z "${EXEC:-}" ] && [ "$KAGGLE_OK" = 1 ]; then
  EXEC="$KAGGLE_MODEL"; ADVISOR="$KAGGLE_MODEL"; FAST="$KAGGLE_MODEL"; SMALL="$KAGGLE_MODEL"
fi
# Tarefas simples e buscas: a Cerebras (qwen-3.8-27b, ~950 tok/s, 4/4 no nível difícil e ~216
# milhões de tokens/dia grátis) é a melhor opção; senão, com Zen + NVIDIA, a NVIDIA poupa o Zen.
if [ -n "${CEREBRAS_API_KEY:-}" ]; then
  FAST="cerebras/qwen-3.8-27b"; SMALL="$FAST"
elif [ "${EXEC:-}" = "opencode/deepseek-v4.1-flash-free" ] && [ -n "${NVIDIA_API_KEY:-}" ]; then
  FAST="nvidia/nvidia/nemotron-3.5-lightning-30b-a3b"; SMALL="$FAST"
fi
# Compactação: o próprio modelo de execução resume a conversa (padrão de OPENCODE_COMPACTION_MODEL
# abaixo). O corte em 60% sempre cabe no contexto dele, ele reaproveita o cache da conversa e, com
# 140 mil tokens, o DeepSeek resumiu em 7,5 s contra 23 s da NVIDIA (que já travou no meio de um resumo).
# Títulos: a Cerebras (acima) quando houver chave. O Groq gratuito tem só 100 pedidos/dia no
# gpt-oss-20b (cabeçalhos medidos em 18/12/2026: restavam 13), contra 648 mil/dia da Cerebras; fica
# para quem não tem Cerebras.
if [ -z "${CEREBRAS_API_KEY:-}" ] && [ -n "${GROQ_API_KEY:-}" ]; then SMALL="groq/openai/gpt-oss-20b"; fi

if [ -z "${EXEC:-}" ] && [ -z "$OPENCODE_MODEL" ]; then
  echo "Nenhuma chave em $CHAVES_DIR/.env e o Kaggle não está no ar."
  echo "Copie .env.example para $CHAVES_DIR/.env e preencha ao menos uma chave, ou rode: python3 kaggle_llm.py up"
  exit 1
fi

export OPENCODE_MODEL="${OPENCODE_MODEL:-$EXEC}"
# Modo privado: com a Execução no Kaggle (código confidencial), nenhuma outra camada manda a conversa
# para fora. Só vale para as camadas que você não definiu de propósito.
PRIVADO=0
case "$OPENCODE_MODEL" in kaggle/*)
  PRIVADO=1; ADVISOR="$OPENCODE_MODEL"; FAST="$OPENCODE_MODEL"; SMALL="$OPENCODE_MODEL"; COMPACTION="$OPENCODE_MODEL" ;;
esac
export OPENCODE_STRONG_MODEL="${OPENCODE_STRONG_MODEL:-${ADVISOR:-$OPENCODE_MODEL}}"
export OPENCODE_FAST_MODEL="${OPENCODE_FAST_MODEL:-${FAST:-$OPENCODE_MODEL}}"
export OPENCODE_SMALL_MODEL="${OPENCODE_SMALL_MODEL:-${SMALL:-$OPENCODE_FAST_MODEL}}"
export OPENCODE_COMPACTION_MODEL="${OPENCODE_COMPACTION_MODEL:-${COMPACTION:-$OPENCODE_MODEL}}"
# Auxiliar (explore): Kaggle quando no ar (privado, não gasta cota de API); senão, o rápido.
if [ "$PRIVADO" = 1 ]; then AUX_DEFAULT="$OPENCODE_MODEL"
elif [ "$KAGGLE_OK" = 1 ]; then AUX_DEFAULT="$KAGGLE_MODEL"; else AUX_DEFAULT="$OPENCODE_FAST_MODEL"; fi
export OPENCODE_AUX_MODEL="${OPENCODE_AUX_MODEL:-$AUX_DEFAULT}"

# Reservas do `agente run`: os modelos de execução dos outros provedores com chave. No modo privado,
# nenhuma (a conversa não sai do Kaggle). AGENTE_RESERVAS="p/m1 p/m2" define à mão; AGENTE_SEM_RESERVA=1
# desliga.
if [ -z "${AGENTE_RESERVAS+x}" ]; then
  AGENTE_RESERVAS=""
  if [ "$PRIVADO" = 0 ]; then
    for m in "${RESERVAS[@]}"; do
      [ "$m" != "$OPENCODE_MODEL" ] && AGENTE_RESERVAS+="${AGENTE_RESERVAS:+ }$m"
    done
  fi
fi
[ -n "${AGENTE_SEM_RESERVA:-}" ] && AGENTE_RESERVAS=""
export AGENTE_RESERVAS

echo "Advisor:   $OPENCODE_STRONG_MODEL"
echo "Execução:  $OPENCODE_MODEL"
echo "Rápido:    $OPENCODE_FAST_MODEL"
echo "Títulos:   $OPENCODE_SMALL_MODEL"
echo "Resumos:   $OPENCODE_COMPACTION_MODEL"
echo "Auxiliar:  $OPENCODE_AUX_MODEL $( [ "$KAGGLE_OK" = 1 ] && echo '(Kaggle no ar)' || echo '(Kaggle fora do ar)')"
[ -n "$AGENTE_RESERVAS" ] && echo "Reservas:  ${AGENTE_RESERVAS// /, } (agente run troca sozinho quando a cota acaba)"
[ "$PRIVADO" = 1 ] && echo "(modo privado: Execução no Kaggle, as outras camadas também, salvo as que você definiu)"

# Isolamento de arquivos: os comandos de terminal do agente rodam pelo bwrap (plugin ambiente-seguro +
# .opencode/bin/isolar) com o disco só para leitura, menos o projeto, /tmp e os caches de pacotes, e
# sem ver as pastas de credenciais. As regras de permissão só olham o texto do comando, e um
# python3 -c "open(...)" passava por elas (visto num teste real). AGENTE_SEM_ISOLAMENTO=1 desliga;
# AGENTE_GRAVAVEL=/pasta1:/pasta2 libera mais pastas. Quando o bwrap não pode rodar (dentro de
# contêineres), o mesmo limite de arquivos vem do Landlock do kernel (.opencode/bin/landlock.py);
# AGENTE_SEM_LANDLOCK=1 não tenta o Landlock.
if [ -z "${AGENTE_SEM_ISOLAMENTO:-}" ] && [ "$(uname -s)" = Linux ]; then
  if command -v bwrap >/dev/null 2>&1 && bwrap --ro-bind / / --dev-bind /dev /dev true 2>/dev/null; then
    export AGENTE_ISOLAR_ARQUIVOS=1 AGENTE_ISOLADOR=bwrap
    echo "(terminal do agente grava só no projeto, em /tmp e nos caches; AGENTE_SEM_ISOLAMENTO=1 libera)"
  elif [ -z "${AGENTE_SEM_LANDLOCK:-}" ] && python3 -I .opencode/bin/landlock.py --testar 2>/dev/null; then
    export AGENTE_ISOLAR_ARQUIVOS=1 AGENTE_ISOLADOR=landlock
    echo "(terminal do agente grava só no projeto, em /tmp e nos caches, pelo Landlock; AGENTE_SEM_ISOLAMENTO=1 libera)"
  elif command -v bwrap >/dev/null 2>&1; then
    echo "(aviso: o bwrap está instalado, mas este sistema não deixa usá-lo, e o kernel não tem Landlock; o terminal do agente pode gravar fora do projeto)"
  else
    echo "(aviso: sem o bwrap, o terminal do agente pode gravar fora do projeto; instale o pacote bubblewrap)"
  fi
fi

# Modo privado: além da conversa ficar no Kaggle, o agente perde a rede. Os comandos de terminal
# rodam pelo bwrap sem rede (plugin ambiente-seguro + .opencode/bin/isolar; localhost continua) e
# webfetch e websearch são bloqueados por policy, que se soma às do opencode.jsonc. O próprio
# OpenCode continua falando com o Kaggle. AGENTE_REDE=1 mantém a rede (ex.: para instalar pacotes).
if [ "$PRIVADO" = 1 ] && [ -z "${AGENTE_REDE:-}" ]; then
  if command -v bwrap >/dev/null 2>&1 && bwrap --dev-bind / / --unshare-net true 2>/dev/null; then
    export AGENTE_SEM_REDE=1
    echo "(terminal do agente sem rede; AGENTE_REDE=1 libera)"
  else
    echo "(aviso: bwrap indisponível, o terminal do agente continua com rede; instale o pacote bubblewrap)"
  fi
  if [ -z "${OPENCODE_CONFIG_CONTENT:-}" ]; then
    export OPENCODE_CONFIG_CONTENT='{"policies":[{"action":"tool.use","resource":"webfetch:*","effect":"deny"},{"action":"tool.use","resource":"websearch:*","effect":"deny"}]}'
  else
    echo "(aviso: OPENCODE_CONFIG_CONTENT já definido; webfetch e websearch não foram bloqueados)"
  fi
fi

# Os IDs dos modelos gratuitos mudam com frequência: confere a escolha no catálogo antes de abrir.
# AGENTE_SEM_VALIDAR=1 pula. Sem resposta do opencode (versão antiga, erro), abre como antes.
FALTANDO=""
if [ -n "$CATALOGO_PID" ] && wait "$CATALOGO_PID" && [ -s "$CATALOGO" ]; then
  for var in OPENCODE_STRONG_MODEL OPENCODE_MODEL OPENCODE_FAST_MODEL OPENCODE_SMALL_MODEL \
    OPENCODE_COMPACTION_MODEL OPENCODE_AUX_MODEL; do
    m="${!var}"
    if [ -n "$m" ] && ! grep -qxF "$m" "$CATALOGO"; then FALTANDO+="  $m ($var)"$'\n'; fi
  done
  # Avisa numa linha quando o catálogo gratuito muda (modelos novos para avaliar, ou que saíram).
  # make catalogo (AGENTE_CATALOGO=1) lista tudo.
  python3 scripts/catalogo.py --arquivo "$CATALOGO" ${AGENTE_CATALOGO:+--detalhe} || true
fi
[ -n "$CATALOGO" ] && rm -f "$CATALOGO"
if [ -n "$FALTANDO" ]; then
  echo
  echo "Modelo fora do catálogo do OpenCode (o provedor renomeou ou tirou do plano gratuito):"
  printf '%s' "$FALTANDO"
  echo "Veja os disponíveis com: opencode models --standalone | grep <provedor>"
  echo "e defina a variável em $CHAVES_DIR/.env. Para abrir assim mesmo: AGENTE_SEM_VALIDAR=1 ./iniciar.sh"
  exit 1
fi
[ -n "${AGENTE_SO_MOSTRAR:-}" ] && exit 0

# Outro projeto (comando `agente`, ou AGENTE_PROJETO=<pasta>): a configuração, os plugins, os
# comandos e as skills deste repositório valem lá, sem copiar nada. A pasta .opencode daqui ocupa o
# lugar da global (~/.config/opencode) nessa sessão.
if [ -n "${AGENTE_PROJETO:-}" ]; then
  if [ ! -d "$AGENTE_PROJETO" ]; then
    echo "Pasta do projeto não encontrada: $AGENTE_PROJETO"
    exit 1
  fi
  if [ "$(cd "$AGENTE_PROJETO" && pwd -P)" != "$(pwd -P)" ]; then
    export OPENCODE_CONFIG="$PWD/opencode.jsonc" OPENCODE_CONFIG_DIR="$PWD/.opencode"
    cd "$AGENTE_PROJETO"
  fi
fi

# --standalone: servidor privado desta execução, que herda as chaves deste ambiente
# (o serviço em segundo plano do OpenCode 2 não veria o .env) e fecha junto com o terminal.
if [ "${1:-}" = run ]; then
  shift
  # Com reservas, o run continua a mesma sessão noutro modelo quando a cota acaba.
  [ -n "$AGENTE_RESERVAS" ] && exec python3 "$RAIZ/scripts/run_reserva.py" "$@"
  exec opencode run --standalone "$@"
fi
exec opencode --standalone "$@"
