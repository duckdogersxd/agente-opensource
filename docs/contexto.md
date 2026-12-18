# Contexto, resumo e limites: o que acontece numa sessão longa

## Para acompanhar

Num segundo terminal, enquanto usa o OpenCode:

```bash
make acompanhar                       # ou: python3 scripts/acompanhar.py
make acompanhar SESSAO=ses_d852...    # só uma sessão (ids: opencode session list)
python3 scripts/acompanhar.py --historico --minutos 120   # linha do tempo de uma sessão passada
```

Cada passo do agente vira uma linha com o modelo, o contexto em relação ao limite e quanto veio do
cache. Os momentos importantes aparecem marcados (`RESUMO`, `AVISO`, `TROCA DE MODELO`, `ALERTA`,
`RETRY`, `ERRO`, `LIMITE`). Os dados vêm do plugin `uso`, que não grava prompts nem respostas.

## Quando o contexto enche: o resumo (compactação)

O modelo principal **não muda** quando o contexto enche. O OpenCode pede um resumo da conversa ao modelo
de resumo (`OPENCODE_COMPACTION_MODEL`, por padrão o mesmo da execução).

1. A cada passo, o modelo recebe a conversa inteira. Quase tudo costuma vir do cache, e isso deixa
   cada passo barato.
2. Com o contexto em uns 45% do limite, o OpenCode manda a conversa para o modelo de resumo
   (o DeepSeek leva ~10 s para 120 mil tokens). O resumo roda **em segundo plano**, e o agente
   continua trabalhando enquanto isso. Se a conversa já passou do corte (por exemplo, ao retomar uma
   sessão antiga depois de baixar o corte), o resumo é feito antes do próximo passo, e a tela mostra
   "compactando" enquanto isso.
3. Quando o contexto chega a `100% - compaction.buffer` do limite (60% com o `buffer: "40%"` do
   `opencode.jsonc`, ou seja, 120 mil tokens no DeepSeek de 200 mil), o histórico é trocado pelo resumo
   e pelos ~8 mil tokens mais recentes (`keep.tokens`). O exemplo abaixo é de quando o corte era 75%.
4. Como o começo da conversa mudou, **o cache recomeça do zero**, e os passos seguintes refazem o cache.
5. Se o provedor recusar um pedido por ser grande demais, o OpenCode resume e tenta de novo. O log
   registra isso como "provider rejected the request as too long; compacting".

6. O OpenCode exige que o resumo siga o modelo de títulos dele (`## Objective`, `## Work State`,
   `## Next Move`...). Se o modelo de resumo responder em outro formato, o OpenCode pede de novo uma
   vez e depois a compactação falha ("Compaction summary did not match the required template") e a
   sessão para. Modelos pequenos (como os do Kaggle) podem cair nisso; o `bench/resiliencia.py`
   reproduz o caso.
7. Se o resumo travar (o provedor para de mandar a resposta), o OpenCode desiste depois de 90 s sem
   dados (`chunkTimeout` em `opencode.jsonc`; o padrão dele é 15 min) e tenta de novo. Um provedor que manda
   "pings" enquanto trava escapa desse limite; o `timeout` de 6 min para a resposta inteira cobre esse caso. O `acompanhar`
   mostra `ERRO o resumo falhou ou foi interrompido depois de N s`. Se insistir, use `/compact` ou troque
   de modelo com `/models`.

Exemplo real (16/12/2026, `scripts/acompanhar.py --historico`, quando o resumo ainda ia para a NVIDIA):

```
18:12:25 RESUMO começou (nvidia/nvidia/nemotron-3.5-super-vl-120b-a12b)
18:13:28 passo opencode/deepseek-v4.1-flash-free contexto 136k cache 1%
18:13:28 ALERTA cache 1% com 136k de contexto: passo caro
18:13:39 passo opencode/deepseek-v4.1-flash-free contexto 150k cache 83%
18:13:42 RESUMO aplicado: 150k → 17k
18:13:42 passo opencode/deepseek-v4.1-flash-free contexto 17k cache 12%
18:15:55 RESUMO começou (nvidia/nvidia/nemotron-3.5-super-vl-120b-a12b)
```

O `ALERTA` das 18:13:28 é um passo em que o provedor descartou o cache: os 136 mil tokens foram cobrados
inteiros. Esse tipo de passo só aparece quando se acompanha passo a passo.

## Quando estoura um limite de uso (429, cota, 503)

1. O plugin `retry-429` espera e tenta de novo **no mesmo modelo**: 15, 30, 60 e 120 s no 429, até ~4 min
   no 503 do Zen e 5, 10 e 20 s nos outros 5xx (veja `.opencode/plugins/retry-429/decisao.ts`).
2. Se mesmo assim não der, a sessão para com o erro. **A troca de modelo é manual**, com `/models`. O
   OpenCode 2 não permite que um plugin troque de provedor.
3. Ao trocar, o novo modelo recebe a mesma conversa (o resumo e o que veio depois). Há dois custos:
   - **o cache se perde**, porque é de outro provedor, e o primeiro passo paga o contexto inteiro;
   - **o limite muda**: na Cerebras (131 mil tokens), o resumo entra por volta dos 98 mil.

Para investigar um erro depois: `make diagnostico SESSAO=<id>` (veja [provedores.md](provedores.md)).

## Como economizar (medido)

- **Ponto de corte do resumo.** `python3 bench/simular_compactacao.py` repete o crescimento real das suas
  sessões e mostra o custo de cada corte. Com os dados de 16/12/2026 (mediana de 3,4 mil tokens por
  passo, sessão simulada de 300 passos):

  | Corte (`buffer`) | Resumos | Contexto médio | Enviado | Sem cache |
  |---|---:|---:|---:|---:|
  | 85% (15%, padrão do OpenCode) | 8 | 98k | +11% | −2% |
  | 75% (25%, o valor antigo) | 10 | 88k | referência | referência |
  | **60% (40%, o atual)** | 13 | 74k | **−16%** | +3% |
  | 50% (50%) | 16 | 61k | −31% | +6% |

  Abaixo de 60%, o ganho continua, mas os resumos ficam frequentes, e cada um perde detalhe.
- **Subagentes em paralelo.** Vários `explore` na mesma resposta rodam ao mesmo tempo, na Cerebras e com
  contexto próprio (testado: dois começaram no mesmo segundo, com 4 a 7 mil tokens cada, e o contexto
  principal ficou em ~9 mil). O `AGENTS.md` manda o agente usar isso em buscas amplas.
- **Juntar ferramentas na mesma resposta.** Está no `AGENTS.md`, mas no benchmark de agente (tarefas de 3
  a 10 passos) não mudou nada mensurável: 44 passos antes e 43 depois, em 8 rodadas. O efeito, se houver,
  aparece em sessões longas; confira com `make acompanhar`.
- **Antes de uma pausa longa,** rode `/compact`. O cache do provedor expira, e a primeira mensagem depois da
  pausa paga o contexto inteiro (85 mil tokens sem cache numa retomada observada).
