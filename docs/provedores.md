# Problemas comuns com provedores de API

Comece por `make diagnostico` (`python3 scripts/diagnosticar.py`): ele mostra se cada provedor está no ar,
os erros recentes do log do OpenCode e a causa provável dos erros desta tabela. Use
`./scripts/verificar_chaves.sh` para ver quais chaves estão configuradas e
`python3 scripts/testar_provedores.py` para testar cada provedor (sem expor valores de chaves).

| Provedor | Erro comum | Solução |
|----------|-----------|---------|
| **Z.AI** | `1113 Insufficient balance or no resource package` | Adicione saldo/pacote de recursos na conta Z.AI (z.ai). Mesmo com assinatura ativa, pode ser necessário recarregar separadamente. Endpoint: `https://api.z.ai/api/paas/v4` |
| **OpenCode Zen** | `401 Invalid credential` ou `429 FreeUsageLimitError` | `401`: gere a chave em https://opencode.ai/console → API Keys e cole a chave inteira. `429 FreeUsageLimitError` numa chamada direta à API é esperado: os modelos `-free` só funcionam **dentro do OpenCode** (testado: `./iniciar.sh run --model opencode/deepseek-v4.1-flash-free` funciona). Por isso o benchmark não consegue medi-los. |
| **OpenCode Zen** | `503 Account authentication is unavailable` | Instabilidade do serviço de contas do Zen (o log mostra antes `503 GET https://opencode.ai/console/api/v2/config`). Não é a sua chave nem a sessão: some sozinho em segundos ou minutos. O `retry-429` espera até ~4 min; se continuar, troque com `/models`. |
| **OpenCode Zen** | `Reconnect OpenCode Console to continue` (`SignedOut`) | A conexão com o console caiu: rode `opencode`, use `/connect` e escolha o OpenCode, ou confira a `OPENCODE_API_KEY`. |
| **AlibabaCloud DashScope** | `401 Incorrect API key provided` | Verifique o tipo de chave: `sk-xxx` (geral) ou `sk-sp-xxx` (Coding Plan). Use o endpoint da região correta: `https://dashscope.aliyuncs.com/compatible-mode/v1` (Beijing) ou `https://{WorkspaceId}.{regiao}.maas.aliyuncs.com/compatible-mode/v1` (outras regiões). A chave e o Base URL devem ser um par correspondente. |
| **Google AI Studio** | `503 Unavailable` | Temporário (alta demanda). O script faz retry automático (3 tentativas). Tente novamente em alguns minutos. |
| **Cerebras** | `Payment required` | Configure billing no console da Cerebras (cloud.cerebras.ai) mesmo para o plano gratuito. |

O `iniciar.sh` escolhe os modelos pela primeira chave preenchida; ele não troca de provedor durante a sessão. Se um provedor falhar, use `/models` no OpenCode para trocar de modelo.

## Troca automática de provedor: avaliada e adiada (16/12/2026)

A revisão do projeto sugeriu um gateway local (claude-code-router ou LiteLLM) entre o OpenCode e os
provedores, com fallback ordenado e rodízio de chaves. Não foi adotado agora, pelos fatos medidos:

- **O OpenCode não tem fallback de modelo** (nem o 2.5.1 nem o 2.6.4), e um plugin não troca o modelo da sessão. A única
  rotação nativa é a de provedores da busca na web.
- **O modelo principal não passaria pelo gateway.** O DeepSeek gratuito do Zen (Advisor e Execução) só
  funciona dentro do OpenCode: uma chamada direta devolve `429 FreeUsageLimitError`. Um gateway só
  cobriria NVIDIA, Cerebras, Groq e OpenRouter.
- **As falhas reais foram todas no Zen.** No registro do plugin `uso` até 16/12/2026: 61 requisições,
  8 com erro, todas `503` do Zen (recuperadas pelo `retry-429`); nenhuma falha em NVIDIA, Cerebras ou
  Groq.
- **Custo de manter:** mais um processo rodando, as chaves migrando para ele e uma dependência grande
  (o LiteLLM traz dezenas de pacotes; o claude-code-router é um app de desktop).

Reavalie se o Zen deixar de ser a camada principal, se os provedores secundários começarem a falhar
(acompanhe com `make acompanhar` e `/uso`) ou se o OpenCode ganhar fallback nativo. Enquanto isso, o
caminho é o `retry-429` (esperas crescentes no mesmo modelo) e a troca manual com `/models`; o
`bench/resiliencia.py` confere esse comportamento.

**Revisto em 18/12/2026 (OpenCode 2.6.4):** o 2.6 trouxe gateways nativos (LiteLLM ligado por padrão,
Portkey e Bifrost experimentais), mas eles são provedores para os quais o OpenCode manda as chamadas,
não um fallback: o Zen gratuito continua fora deles, e ainda é preciso rodar o gateway. A decisão
continua a mesma.

## Provedor que trava mandando "pings"

O `chunkTimeout` (90 s em `opencode.jsonc`) só dispara quando o provedor fica em silêncio. Se ele manda
comentários SSE (`: ping`) enquanto trava, o relógio zera a cada ping e o OpenCode espera até o
provedor fechar a conexão (testado com um servidor local no 2.5.1 e no 2.6.4). Foi o que aconteceu
numa sessão de 18/12/2026: o Zen ficou 255 s parado e devolveu `500`. Por isso Zen e NVIDIA também têm
`timeout` de 6 min para a resposta inteira (a mais longa que deu certo no histórico levou 308 s); depois
disso, o OpenCode tenta de novo.

## Cota gratuita do Gemini CLI: avaliada (18/12/2026)

O Gemini CLI dá cerca de 1.000 pedidos por dia (só modelos Flash desde março de 2026, segundo
comparativos públicos), mas essa cota é da conta Google logada **no próprio Gemini CLI**. O OpenCode
não usa esse login, e reaproveitar o token dele em outra ferramenta vai contra os termos. Aqui vale a
chave do Google AI Studio (`GEMINI_API_KEY`), cujo plano gratuito é bem menor para os Flash (centenas
de pedidos por dia por modelo; confira em aistudio.google.com, porque muda). Como um agente faz um
pedido por passo, o Google serve de reserva, não de camada principal. Os resultados do benchmark ficam
em `docs/modelos.md`.
