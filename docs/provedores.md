# Problemas comuns com provedores de API

Use `./scripts/verificar_chaves.sh` para ver quais chaves estão configuradas e
`python3 scripts/testar_provedores.py` para testar cada provedor (sem expor valores de chaves).

| Provedor | Erro comum | Solução |
|----------|-----------|---------|
| **Z.AI** | `1113 Insufficient balance or no resource package` | Adicione saldo/pacote de recursos na conta Z.AI (z.ai). Mesmo com assinatura ativa, pode ser necessário recarregar separadamente. Endpoint: `https://api.z.ai/api/paas/v4` |
| **OpenCode Zen** | `401 Invalid credential` ou `429 FreeUsageLimitError` | `401`: gere a chave em https://opencode.ai/console → API Keys e cole a chave inteira. `429 FreeUsageLimitError` numa chamada direta à API é esperado: os modelos `-free` só funcionam **dentro do OpenCode** (testado: `./iniciar.sh run --model opencode/deepseek-v4.1-flash-free` funciona). Por isso o benchmark não consegue medi-los. |
| **AlibabaCloud DashScope** | `401 Incorrect API key provided` | Verifique o tipo de chave: `sk-xxx` (geral) ou `sk-sp-xxx` (Coding Plan). Use o endpoint da região correta: `https://dashscope.aliyuncs.com/compatible-mode/v1` (Beijing) ou `https://{WorkspaceId}.{regiao}.maas.aliyuncs.com/compatible-mode/v1` (outras regiões). A chave e o Base URL devem ser um par correspondente. |
| **Google AI Studio** | `503 Unavailable` | Temporário (alta demanda). O script faz retry automático (3 tentativas). Tente novamente em alguns minutos. |
| **Cerebras** | `Payment required` | Configure billing no console da Cerebras (cloud.cerebras.ai) mesmo para o plano gratuito. |

O `iniciar.sh` escolhe os modelos pela primeira chave preenchida; ele não troca de provedor durante a sessão. Se um provedor falhar, use `/models` no OpenCode para trocar de modelo.
