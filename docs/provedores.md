# Problemas comuns com provedores de API

Use `./scripts/verificar_chaves.sh` para ver quais chaves estão configuradas e
`python3 scripts/testar_provedores.py` para testar cada provedor (sem expor valores de chaves).

| Provedor | Erro comum | Solução |
|----------|-----------|---------|
| **Z.AI** | `1113 Insufficient balance or no resource package` | Adicione saldo/pacote de recursos na conta Z.AI (z.ai). Mesmo com assinatura ativa, pode ser necessário recarregar separadamente. Endpoint: `https://api.z.ai/api/paas/v4` |
| **OpenCode Zen** | `401 Invalid credential` | Gere uma chave `OPENCODE_ZEN_API_KEY` no console (https://opencode.ai/console/ → Keys → Add API key). Use a chave do Zen, não a chave geral do OpenCode. Endpoint: `https://opencode.ai/zen/v1` |
| **AlibabaCloud DashScope** | `401 Incorrect API key provided` | Verifique o tipo de chave: `sk-xxx` (geral) ou `sk-sp-xxx` (Coding Plan). Use o endpoint da região correta: `https://dashscope.aliyuncs.com/compatible-mode/v1` (Beijing) ou `https://{WorkspaceId}.{regiao}.maas.aliyuncs.com/compatible-mode/v1` (outras regiões). A chave e o Base URL devem ser um par correspondente. |
| **Google AI Studio** | `503 Unavailable` | Temporário (alta demanda). O script faz retry automático (3 tentativas). Tente novamente em alguns minutos. |
| **Cerebras** | `Payment required` | Configure billing no console da Cerebras (cloud.cerebras.ai) mesmo para o plano gratuito. |

O `iniciar.sh` escolhe os modelos pela primeira chave preenchida; ele não troca de provedor durante a sessão. Se um provedor falhar, use `/models` no OpenCode para trocar de modelo.
