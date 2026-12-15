# Modelos e provedores gratuitos

## Chaves (preencha em `~/.config/agente-chaves/.env`)

| Provedor | Onde gerar | Modelo usado por padrão | Limite gratuito (aprox.) |
|---|---|---|---|
| NVIDIA NIM | build.nvidia.com | padrão `nemotron-3.5-super-vl`, forte `step-5-preview`, rápido `nemotron-3.5-lightning` | ~40 req/min; pede telefone |
| Groq | console.groq.com/keys | `qwen/qwen3.8-27b` | **100 req/dia e 8 mil tokens/min** (medido): pequeno demais para o agente principal; bom para títulos |
| OpenCode Zen | opencode.ai/auth | `deepseek-v4.1-flash-free` | os modelos grátis mudam com frequência |
| Cerebras | cloud.cerebras.ai | `qwen-3.8-27b` | o plano grátis virou crédito de teste em algumas contas |
| Google AI Studio | aistudio.google.com/apikey | `gemma-4-31b-it` | dados podem ser usados pelo Google |
| Z.AI | z.ai | `glm-4.7-flash` | — |
| OpenRouter | openrouter.ai/keys | `nvidia/nemotron-3-ultra-550b-a55b:free` | só ~50 req/dia sem comprar créditos |

Um agente faz **uma requisição por passo** (ler arquivo, rodar comando…). Por isso, limites diários baixos, como o do OpenRouter, acabam rápido. A NVIDIA aguenta melhor; o Groq gratuito serve só para títulos.

⚠️ Planos gratuitos costumam registrar os prompts, às vezes para treinar modelos. Não use com código confidencial. Para isso, use o servidor do Kaggle.

## Modelos por camada de tarefa

O `iniciar.sh` escolhe um modelo para cada nível, a partir do benchmark (`bench/resultados/`) e de benchmarks públicos. Com chave da NVIDIA:

| Nível | Modelo | Usado por | Por quê |
|---|---|---|---|
| Execução | `nemotron-3.5-super-vl-120b-a12b` | `build`, `testador` | 10/11 no benchmark, ~76–130 tok/s; Terminal-Bench 2.1 de 62,7% (relatório da NVIDIA) |
| Advisor | `step-5-preview` | `plan`, `revisor`, `raciocinio`, `/pensar` | único com 11/11, inclusive a armadilha de saída exata; lento (~20 tok/s). A Artificial Analysis o lista com pesos fechados |
| Rápido | `nemotron-3.5-lightning-30b-a3b` | subagente `rapido` | 8/11, bom para tarefas simples e já decididas |
| Buscas | Kaggle `qwen3.6-35b-a3b` (se no ar) ou o rápido | `explore` | privado, 62 tok/s, não gasta cota de API |
| Títulos | Groq `gpt-oss-20b` (se houver chave) | `title` | ~600 tok/s em prompts pequenos |

O agente principal delega sozinho ao `raciocinio` os problemas difíceis (testado: errou a armadilha sozinho e acertou delegando). Para usar só modelos de pesos abertos no nível forte, defina `OPENCODE_STRONG_MODEL=nvidia/nvidia/nemotron-3-ultra-550b-a55b` em `~/.config/agente-chaves/.env`. Para repetir o benchmark: `python3 bench/benchmark_modelos.py` (opções `--nivel` e `--modelos`).

Problemas comuns com cada provedor: [provedores.md](provedores.md).
