# Plano: orquestração por camadas (Advisor + Execução) e padrões de projeto

## Status: concluído

> **Histórico.** Registro do que foi feito na época; modelos, provedores e comportamento mudaram
> depois. A fonte de verdade é o código (`iniciar.sh`, `opencode.jsonc`) e a pasta `docs/`.

## O que foi feito

### 1. `iniciar.sh` — Router Pattern + Chain of Responsibility
- Substituiu a lógica de "primeira chave que achar" por **orquestração por camada**:
  - `OPENCODE_ADVISOR_MODEL` — raciocínio difícil (plan, revisor, raciocinio, /pensar)
  - `OPENCODE_MODEL` — execução (build, testador, leitura, busca, comandos)
  - `OPENCODE_FAST_MODEL` — tarefas simples (rapido)
  - `OPENCODE_AUX_MODEL` — busca/auxiliar (Kaggle quando no ar, senão Execução)
  - `OPENCODE_SMALL_MODEL` — títulos de sessão
- ~~Fallback automático entre provedores~~ **não existe**: o `iniciar.sh` escolhe, na abertura, o primeiro
  provedor com chave. Durante a sessão, o `retry-429` tenta de novo no mesmo modelo e a troca é manual (`/models`).
- Prioridade por camada:
  - Advisor: NVIDIA Nemotron Ultra → OpenRouter Nemotron Ultra → Cerebras Qwen3-235B → Groq Qwen3-32B → Gemini Gemma 4 → Z.AI GLM-4.7 → OpenCode → Kaggle
  - Execução: Groq Qwen3-32B → Cerebras Llama 3.3 70B → NVIDIA Nemotron Lightning → OpenRouter → Gemini → Z.AI → OpenCode → Kaggle
- Variáveis antigas (`OPENCODE_MODEL`, `STRONG`, `FAST`, `SMALL`, `AUX`) mantidas como fallback de compatibilidade.
- Mensagens de exibição atualizadas para mostrar Advisor vs Execução.

### 2. `opencode.jsonc` — Provedores explícitos + mapeamento de camadas
- Adicionados provedores explícitos: `groq`, `cerebras`, `openrouter`, `nvidia` (todos OpenAI-compatible, baseURL fixa, apiKey via `{env:...}`).
- Comentários da seção de agentes atualizados para refletir as novas camadas (Advisor/Execução/Auxiliar/Títulos).
- Subagentes já estavam mapeados corretamente: `plan`/`revisor`/`raciocinio`/`pensar` usam `OPENCODE_STRONG_MODEL` (Advisor); `testador`/`rapido` usam `OPENCODE_MODEL`/`FAST` (Execução); `title` usa `SMALL`; `explore` usa `AUX`.

### 3. `bench/benchmark_modelos.py` — benchmark por camada
- Adicionado provedor `cerebras` aos `PROVEDORES`.
- Modelos agora incluem 4ª coluna: `categoria` (`advisor` ou `execucao`).
- Novo filtro `--camada advisor|execucao` para benchmarkar apenas uma camada.
- Tabela de saída inclui coluna `Camada`.
- Ordenação mantida (prioriza acerto em difícil, depois complexo, depois simples, depois latência).

### 4. `AGENTS.md` — documentação da orquestração
- Nova seção "Orquestração por camadas (Advisor + Execução)" com tabela de camadas, variáveis de ambiente, modelos recomendados e regras de delegação.
- Regras atualizadas: advisor para problemas difíceis, execução para trabalho normal, rapido para tarefas simples, explore para buscas amplas, revisor depois de mudanças relevantes.

### 5. `.env.example`
- Não foi possível editar (proteção do sistema contra arquivos de ambiente modelo). As variáveis estão documentadas no `AGENTS.md` e `iniciar.sh`.

## Padrões de projeto aplicados
- **Router Pattern**: `iniciar.sh` roteia cada tarefa para o modelo adequado por camada.
- **Chain of Responsibility**: só na abertura (primeiro provedor com chave); não há troca automática durante a sessão.
- **Supervisor-Worker**: Advisor planeja/revisa, Execução executa.
- ~~Circuit Breaker implícito~~: não implementado; provedores com erro/429 não são pulados.

## Verificação
- `python3 -m py_compile kaggle_llm.py kaggle/servidor_llm.py bench/benchmark_modelos.py bench/medir_contexto.py` → OK
- `bash -n iniciar.sh` → OK

## O que não foi feito
- `.env.example` não editado (proteção do sistema). Variáveis documentadas em `AGENTS.md` e `iniciar.sh`.
- Não testado com chaves reais (elas estão fora do repositório, como deve ser).
- O `kaggle_llm.py` continua funcionando como opção privada, mas não é mais o centro da orquestração.
