# Servidor próprio no Kaggle

Pré-requisitos:
- conta do Kaggle com **telefone verificado** (necessário para GPU e internet);
- login no CLI: `kaggle auth login` (pelo navegador), ou o token de kaggle.com/settings/api salvo em `~/.kaggle/access_token`.

```bash
python3 kaggle_llm.py up                   # Qwen3.6-35B-A3B, 4 h no máx. (limitado à cota), desliga após 20 min ocioso
python3 kaggle_llm.py up --modelo qwen38-27b --horas 4
python3 kaggle_llm.py up --modelo deepseek-r1-distill-qwen-7b  --horas 4   # raciocínio leve
python3 kaggle_llm.py up --modelo deepseek-r1-distill-qwen-14b --horas 4   # raciocínio médio (código, plano)
python3 kaggle_llm.py status               # estado e saúde da URL
python3 kaggle_llm.py testar "Explique o que é um mutex"
python3 kaggle_llm.py testar "..." --temperatura 0.7 --max-tokens 600
python3 kaggle_llm.py modelos              # lista os modelos disponíveis para `up`
python3 kaggle_llm.py logs                 # log ao vivo
```

O `up`:
1. gera uma chave de API nova;
2. envia `kaggle/servidor_llm.py` como script **privado** com GPU T4 ×2;
3. acompanha o log até aparecer a URL;
4. grava URL, chave e modelo em `~/.config/agente-chaves/.env.kaggle`, com permissão 600.

A cota de GPU varia por conta e semana (a nossa é de **6 h por semana**) (veja em Kaggle → Settings → Quotas). O `up` confere a cota antes de enviar e nunca pede mais tempo que o restante: um run que pede mais que a cota fica na fila para sempre, sem aviso.

A primeira subida leva uns 10–20 min: baixar o llama.cpp e os 22 GB do modelo e carregar nas GPUs.

Modelos disponíveis para `up` (todos quantizados Q4 para caber em 2× T4):

| Modelo (`--modelo`) | Uso ideal | Contexto | Tamanho |
|---|---|---|---|
| `qwen36-35b` (padrão) | Geral, agente principal | 65 536 | 22 GB |
| `qwen38-27b` | Raciocínio, código | 49 152 | 18 GB |
| `deepseek-r1-distill-qwen-7b` | Raciocínio leve, rápido | 65 536 | 4,7 GB |
| `deepseek-r1-distill-qwen-14b` | Raciocínio médio, plano/código | 65 536 | 9 GB |

**Para desligar antes da hora**, o CLI do Kaggle não tem comando de parada. Abra `https://www.kaggle.com/code/<seu-usuário>/servidor-llm-agente` e cancele o run. De qualquer forma, ele se desliga sozinho depois de `--ocioso` minutos sem uso ou ao fim de `--horas`.

## Boas práticas para chamar a API (integração)

Se você for chamar o servidor do Kaggle (ou outro provedor compatível com OpenAI) diretamente pelo código:

- **Retry com backoff**: a rede e o T4 podem falhar/esvaziar. O `kaggle_llm.py` já faz até 3 tentativas com espera crescente (`chamar_api`). Reutilize esse padrão.
- **Timeout generoso**: o primeiro token em T4 com contexto longo leva dezenas de segundos. Use timeout de 300 s ou mais; não encerre a requisição prematuramente.
- **Não registre prompts nem chaves**: nunca grave `messages` ou `api_key` em logs. More as máscaras de segredos em mensagens de erro (feito em `chamar_api`).
- **Temperatura conforme a tarefa**: `0.1–0.3` para código e raciocínio (determinístico); `0.7–0.9` para escrita e ideias. Não deixe padrão alto em tarefas de agente.
- **Respeite rate limits**: provedores gratuitos são estreitos (Groq ~8 mil tok/min, OpenRouter ~50 req/dia sem crédito). Espere entre requisições e use o modelo certo para cada nível (rápido para busca, forte para planejamento).
- **Prefira o servidor do Kaggle para código sensível**: as APIs gratuitas podem registrar prompts para treino. O servidor próprio no Kaggle é privado e não sai da sua conta.
- **Reutilize o contexto**: o llama-server no Kaggle mantém cache de prompt compartilhado (`--cache-reuse 256`). Agrupe chamadas relacionadas para aproveitar trechos repetidos.
