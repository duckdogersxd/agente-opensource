# Plano: agregar valor à integração via API de LLMs open source

## Status: concluído

> **Histórico.** Registro do que foi feito na época; modelos, provedores e comportamento mudaram
> depois. A fonte de verdade é o código (`iniciar.sh`, `opencode.jsonc`) e a pasta `docs/`.

## O que foi feito

### 1. `kaggle_llm.py` (CLI local)
- **Novos modelos open source para o servidor Kaggle (2× T4):**
  - `deepseek-r1-distill-qwen-7b` — raciocínio leve, 4,7 GB, contexto 65k
  - `deepseek-r1-distill-qwen-14b` — raciocínio médio (código/plano), 9 GB, contexto 65k
  - (Removi a menção a 70B/72B que não cabem com folga em 2× T4 de 16 GB cada.)
- **Nova função `chamar_api()`**: POST `/v1/<path>` com retry exponencial (3 tentativas), máscara de segredos em erros e timeout configurável.
- **`testar` aprimorado**: flags `--max-tokens`, `--temperatura`, `--top-p`, `--stream`, `--timeout`.
- **`health` mais robusto**: 3 tentativas antes de reportar inacessível (endereço corrigido para `/health`, raiz do llama-server).

### 2. `opencode.jsonc`
- Adicionados `deepseek-r1-distill-qwen-7b` e `deepseek-r1-distill-qwen-14b` ao provedor `kaggle`, com `capabilities` e `limit` (contexto/saída).

### 3. `README.md`
- Documentados os novos modelos no comando `up` e numa tabela (uso ideal, contexto, tamanho).
- Documentados os novos flags do `testar`.
- Nova seção **"Boas práticas para chamar a API (integração)"**: retry/backoff, timeout generoso, não logar prompts/chaves, temperatura por tarefa, rate limits, servidor Kaggle para código sensível, reuso de contexto/cache de prompt.

## Verificação
- `python3 -m py_compile kaggle_llm.py kaggle/servidor_llm.py bench/benchmark_modelos.py bench/medir_contexto.py` → OK
- `bash -n iniciar.sh` → OK

## O que não foi feito (intencional)
- Não testei o `python3 kaggle_llm.py up` (depende de conta do Kaggle com telefone verificado e rede).
- Não adicionei provedores Together/Fireworks ao `benchmark_modelos.py` — o `kaggle` compartilha a mesma `BASE_URL` do modelo atualmente deployado, então só dá para benchmarkar o que está no ar. Pode ser adicionado depois com base em chaves próprias.
- Modelos externos (NVIDIA/Groq/etc.) em `iniciar.sh` não foram alterados: dependem de disponibilidade real de cada provedor; confirme com `opencode models` antes de confiar.
