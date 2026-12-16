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

O modelo principal **não muda** quando o contexto enche. Quem entra é um segundo modelo, que resume a
conversa.

1. A cada passo, o modelo recebe a conversa inteira. Quase tudo costuma vir do cache, e isso deixa
   cada passo barato.
2. Com o contexto em uns 45% do limite, o OpenCode manda a conversa para o modelo de resumo
   (`OPENCODE_COMPACTION_MODEL`: o Super-VL da NVIDIA, com 1 milhão de tokens). O resumo roda **em
   segundo plano**, e o agente continua trabalhando enquanto isso.
3. Quando o contexto chega a `100% - compaction.buffer` do limite (75% com o `buffer: "25%"` do
   `opencode.jsonc`, ou seja, 150 mil tokens no DeepSeek de 200 mil), o histórico é trocado pelo resumo
   e pelos ~8 mil tokens mais recentes (`keep.tokens`).
4. Como o começo da conversa mudou, **o cache recomeça do zero**, e os passos seguintes refazem o cache.
5. Se o provedor recusar um pedido por ser grande demais, o OpenCode resume e tenta de novo. O log
   registra isso como "provider rejected the request as too long; compacting".

Exemplo real (16/12/2026, `scripts/acompanhar.py --historico`):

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
