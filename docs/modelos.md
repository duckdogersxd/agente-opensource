# Modelos e provedores gratuitos

## Chaves (preencha em `~/.config/agente-chaves/.env`)

| Provedor | Onde gerar | Modelo usado por padrão | Limite gratuito (conferido em 18/12/2026) |
|---|---|---|---|
| NVIDIA NIM | build.nvidia.com | padrão `nemotron-3.5-super-vl`, forte `step-5-preview`, rápido `nemotron-3.5-lightning` | ~40 req/min e ~10 mil req/dia; pede telefone; só para protótipos, pode usar os prompts |
| Groq | console.groq.com/keys | `qwen/qwen3.8-27b` | **100 req/dia e 8 mil tokens/min** no `gpt-oss-20b` (cabeçalhos medidos): pequeno demais para o agente; títulos só sem Cerebras |
| OpenCode Zen | opencode.ai/auth | `deepseek-v4.1-flash-free` | cota por modelo, sem número publicado; os modelos grátis mudam com frequência |
| Cerebras | cloud.cerebras.ai | `qwen-3.8-27b` | contas antigas: **216 milhões de tokens e 648 mil req/dia** (cabeçalhos medidos); contas novas: só US$ 5 de crédito por 30 dias, com cartão. Não troque de conta |
| Google AI Studio | aistudio.google.com/apikey | `gemini-3.5-flash-lite` | por modelo, visível só no painel; **o plano gratuito pode usar os prompts** para melhorar produtos do Google |
| Z.AI | z.ai | `glm-4.7-flash` | só os `glm-4.x-flash` são gratuitos (`glm-5.3-flash` é pago: US$ 0,15/milhão de tokens) |
| Kilo | kilo.ai | `kilo-auto/free` (roteador gratuito) | ~200 req/hora nos `:free`; pode usar os prompts |
| AIHubMix | aihubmix.com | fora da escolha automática | ~10 chamadas de teste; com depósito único de US$ 1, ~100 req/dia e 1 milhão de tokens/dia nos `-free` |
| Vercel AI Gateway | vercel.com/ai-gateway | fora da escolha automática | US$ 5 de crédito por mês em qualquer modelo, **só com cartão cadastrado** |
| Alibaba Model Studio | alibabacloud.com (internacional) | fora da escolha automática | ~1 milhão de tokens por modelo, uma vez, por 90 dias |
| OpenRouter | openrouter.ai/keys | `nvidia/nemotron-3-ultra-550b-a55b:free` | 20 req/min e **50 req/dia**; uma compra única de US$ 10 em créditos sobe para 1.000 req/dia nos `:free` |

Um agente faz **uma requisição por passo** (ler arquivo, rodar comando…). Por isso, limites diários baixos, como o do OpenRouter, acabam rápido. A NVIDIA aguenta melhor; o Groq gratuito serve só para títulos.

⚠️ Planos gratuitos costumam registrar os prompts, às vezes para treinar modelos. Não use com código confidencial. Para isso, use o servidor do Kaggle.

## Modelos por camada de tarefa

O `iniciar.sh` escolhe um modelo para cada camada pela primeira chave preenchida, nesta ordem:
OpenCode Zen, NVIDIA, Kilo, OpenRouter, Cerebras, Google, Z.AI e Groq. AIHubMix e Vercel ficam fora da
escolha automática (veja "Gateways" abaixo).

| Camada | Com chave do Zen | Só com chave da NVIDIA | Usada por |
|---|---|---|---|
| Advisor | `opencode/deepseek-v4.1-flash-free` | `nvidia/stepfun-ai/step-5-preview` | `plan`, `planejador`, `revisor`, `raciocinio`, `/pensar` |
| Execução | `opencode/deepseek-v4.1-flash-free` | `nvidia/nvidia/nemotron-3.5-super-vl-120b-a12b` | `build`, `testador` |
| Rápido | Cerebras `qwen-3.8-27b` (com chave da Cerebras), senão NVIDIA `nemotron-3.5-lightning-30b-a3b` | `nvidia/nvidia/nemotron-3.5-lightning-30b-a3b` | `rapido` |
| Auxiliar | Kaggle (se no ar) ou o rápido | idem | `explore` |
| Títulos | Cerebras `qwen-3.8-27b` (com chave da Cerebras), senão Groq `gpt-oss-20b` | idem | títulos de sessão |
| Resumos | o mesmo da Execução | `nvidia/nvidia/nemotron-3.5-super-vl-120b-a12b` | compactação da conversa |

A compactação envia a conversa inteira (até ~120 mil tokens com o DeepSeek, pelo corte em 60%), e isso
sempre cabe no contexto do próprio modelo de execução. Resumir com ele é mais rápido e aproveita o cache
da conversa: com 140 mil tokens, o DeepSeek resumiu em 7,5 s e o Super-VL da NVIDIA em 23 s (16/12/2026).
Antes o resumo ia para a NVIDIA, e uma vez a resposta parou no meio: a tela ficou em "compactando" por
mais de 3 minutos. Para usar outro modelo, defina `OPENCODE_COMPACTION_MODEL`.

### Google: Gemini 3.5 Flash-Lite no lugar do Gemma (18/12/2026)

Nosso benchmark (`bench/resultados/2026-12-18_1552.md`): o **Gemini 3.5 Flash-Lite** fez 10/11 com
latência mediana de 4,2 s e corrigiu um bug pelo OpenCode, com ferramentas, em 31 s. O **Gemini 3.8 Flash**
fez 6/11: os 5 erros foram `503` (sobrecarga no plano gratuito), com 47 s de mediana, porque pensa antes
de responder. O **Gemma 4 31B**, usado antes, fez 0/7 no benchmark de 15/12 (só `503`) e levou 54 s para
responder "2+2". Por isso o `iniciar.sh` usa o Flash-Lite em todas as camadas quando o Google é a
primeira chave. Para tarefas difíceis, o Google fica atrás do Zen e da NVIDIA.

### Modelos gratuitos novos no benchmark de agente (18/12/2026)

`bench/resultados/agente-2026-12-18_1647.md` (uma rodada) e `_1713.md` (duas rodadas dos melhores),
com o OpenCode 2.6.4, nos 4 cenários do `bench/benchmark_agente.py`:

| Modelo | Acertos | Tempo médio por cenário | Observação |
|---|:-:|---:|---|
| **Zen `deepseek-v4.1-flash-free`** (atual) | **12/12** | **16 s** | continua o melhor |
| Zen `muse-ember-1.1-free` | 8/8 | 14 s | rápido, mas as outras 4 rodadas foram `429 provider.free-limit`: a cota acaba logo |
| Zen `subq-savant-1.4-free` | 11/12 | 33 s | |
| Zen `hy4-flash-free` | 4/4 | 45 s | |
| Zen `nemotron-3.5-super-vl-free` | 4/4 | 47 s | |
| Zen `iceman-free` | 4/4 | 52 s | |
| **NVIDIA `nemotron-3.5-super-vl`** (atual na camada NVIDIA) | **8/8** | **54 s** | continua na camada |
| NVIDIA `qwen4-35b-a3b` | 11/12 | 63 s | |
| Zen `mimo-v2.6-flash-free` | 3/4 | 73 s | |
| Zen `flint-v1.1-free` | 3/4 | 95 s | estourou o tempo em `implementar` |
| NVIDIA `z-ai/glm-5.3-flash` | 4/4 | 249 s | acerta, mas ~4 min por tarefa |

Nenhuma camada mudou. O `muse-ember-1.1-free` é a melhor reserva dentro do Zen, quando a cota dele
deixa (troque com `/models`).

### Gateways: Kilo, AIHubMix e Vercel (18/12/2026)

O OpenCode já conhece os três pelo nome da variável (`KILO_API_KEY`, `AIHUBMIX_API_KEY`,
`AI_GATEWAY_API_KEY`); basta a chave no `.env`. Testados nesta data (`bench/resultados/agente-2026-12-18_1741.md`):

- **Kilo**: o roteador `kilo/kilo-auto/free` fez 4/4 no benchmark de agente (~57 s por tarefa). Entra na
  escolha automática antes do OpenRouter e serve de reserva gratuita fora do Zen: `/models` →
  `kilo/kilo-auto/free`.
- **AIHubMix**: o `aihubmix/coding-glm-5.3-free` (GLM-5.3 completo) resolveu a primeira tarefa em 33 s;
  depois o provedor cortou: conta sem recarga perde o gratuito ("accounts that have not been
  recharged"). Com o depósito único de US$ 1, vale como Advisor: `OPENCODE_STRONG_MODEL=aihubmix/coding-glm-5.3-free`.
  O `qwen3.8-max-free` ainda aparece no catálogo, mas foi aposentado.
- **Vercel AI Gateway**: tem o mesmo DeepSeek V4.1 Flash do Zen, pago (US$ 0,30/milhão de entrada,
  0,007 em cache), o que daria ~1.200 tarefas por mês com os US$ 5 gratuitos: a reserva ideal quando o
  Zen cai. Mas a Vercel só libera o crédito com cartão cadastrado no painel. Com o cartão, use
  `/models` → `vercel/deepseek/deepseek-v4.1-flash`.

### Por que o DeepSeek V4.1 Flash (Zen)

| Modelo | Intelligence Index (AA) | Terminal-Bench 4.1 | Velocidade | Pesos abertos |
|---|---|---|---|---|
| Kimi K3.1 Pro (NVIDIA) | 47 | 68,2% | 31 tok/s, ~3 min até o 1º token | sim |
| **DeepSeek V4.1 Flash (Zen)** | **41** | **53,0%** | **242 tok/s** | **sim (MIT)** |
| Step-5 (NVIDIA) | 40 | 44,4% | 128 tok/s | não |
| GLM-5.3 Flash (NVIDIA) | 28 | 32,8% | 61 tok/s | sim |
| Nemotron 3.5 Super-VL (NVIDIA) | 14 | 0,0% | 346 tok/s | sim |

Fonte: Artificial Analysis, 15/12/2026. Nos nossos testes pelo OpenCode, o DeepSeek V4.1 Flash acertou
a armadilha de saída exata e a lógica de dois atributos (o Super-VL errou a primeira) e respondeu
uma tarefa real com ferramentas em 20 s, com 65% de cache.

**Limites do nosso benchmark:** ele mede perguntas curtas com resposta verificável. O Super-VL fez
10/11 nele, mas 0% no Terminal-Bench 4.1 (tarefas longas de agente). Cruze sempre com benchmarks
públicos de agente e com o nosso benchmark de agente:
`python3 bench/benchmark_agente.py [--modelos provedor/modelo,...] [--cenarios ...]`. Ele roda o OpenCode
de verdade em quatro tarefas de várias etapas (corrigir bug, implementar com testes ocultos, renomear em
vários arquivos, contar num arquivo de ~30 mil tokens) e mede acerto, tempo, passos, tokens e cache.

**Na sua tarefa, não num benchmark:** `agente comparar "<tarefa>" --modelos a,b --verificar "<comando>"`
(`bench/comparar.py`) roda a mesma tarefa em cada modelo num git worktree próprio e compara a
verificação, o tempo, os tokens e o diff. Exemplo (16/12/2026, criar `soma.py` com testes):
DeepSeek V4.1 Flash e Qwen 3.8 27B (Cerebras) passaram, em 21 s e 11 s.

**Resiliência do harness:** `python3 bench/resiliencia.py` (ou `make resiliencia`) roda o OpenCode de
verdade contra um provedor falso local (`bench/provedor_falso.py`), sem rede e sem chave, e confere o
429 (o `retry-429` espera 15 s, depois 30 s, e a tarefa termina), a compactação (resume e continua) e
o que acontece quando o resumo não segue o modelo de títulos que o OpenCode exige (a compactação falha).
Resultado de 16/12/2026: os 5 cenários como esperado ([resultados](../bench/resultados/)).

Primeira rodada (16/12/2026, [`bench/resultados/agente-*`](../bench/resultados/)):

| Modelo | corrigir-bug | implementar | renomear | arquivo-grande | Tempo total | Cache |
|---|:-:|:-:|:-:|:-:|---:|---:|
| Zen `deepseek-v4.1-flash-free` (Execução/Advisor) | ✅ | 2 de 3* | ✅ | ✅ | 87 s | 75–92% |
| Cerebras `qwen-3.8-27b` (Rápido) | ✅ | ❌ (1 teste oculto) | ✅ | ✅ | 65 s | 69–89% |

\* A primeira rodada do DeepSeek deu ✅, mas o corretor ainda não rodava os testes escritos pelo
agente. Com o corretor corrigido, foram 2 acertos em 3 rodadas; a falha é o mesmo caso de borda que
a Cerebras errou (cortar exatamente no limite quando o próximo caractere é um hífen). Os modelos
variam de uma rodada para outra: use `--repeticoes 3` antes de tirar conclusões.

O Cerebras é mais rápido, mas errou um caso de borda da especificação e gastou 3,6× mais tokens no
`implementar` (15 passos contra 7): bom para tarefas já decididas, não para implementar sozinho.

**Ressalvas do Zen:** os modelos gratuitos mudam com frequência, só funcionam dentro do OpenCode
(chamada direta à API devolve `429 FreeUsageLimitError`), o limite de uso dentro do OpenCode não é
publicado e os prompts podem ser registrados.

Para um Advisor mais forte e bem mais lento: `OPENCODE_STRONG_MODEL=nvidia/moonshotai/kimi-k3.1-pro`.
Para repetir o benchmark: `python3 bench/benchmark_modelos.py` (opções `--nivel`, `--modelos`, `--camada`).
