/**
 * poda: quando o contexto passa de 40% do limite do modelo, corta as saídas grandes de ferramentas
 * antigas no pedido enviado (começo + aviso + fim), antes que o resumo da conversa seja necessário.
 * As 4 saídas mais recentes e o histórico da sessão não mudam. Ideia do tool-result-pruner do
 * DeepSeek Harness; testado no OpenCode 2.6.4 com o bench/provedor_falso.py (cenário "poda" do
 * bench/resiliencia.py). AGENTE_SEM_PODA=1 desliga.
 */
import { Plugin } from "@opencode/plugin"
import { carregadorDeLimites } from "../../lib/limites.ts"
import { estimarTokens, podar, sobPressao } from "./logica.ts"

export default Plugin.define({
  id: "poda",
  async setup(ctx) {
    if (process.env.AGENTE_SEM_PODA === "1") return
    const limiteDe = carregadorDeLimites(() => (ctx as any).model.list(), "poda")

    await ctx.session.hook("context", async (e: any) => {
      const limite = await limiteDe(e.model?.providerID, e.model?.id)
      if (!sobPressao(estimarTokens(e.system, e.messages), limite)) return
      const { cortadas, economia } = podar(e.messages)
      if (cortadas) console.warn(`[poda] ${cortadas} saída(s) antiga(s) cortada(s), ~${Math.round(economia / 4)} tokens a menos`)
    })
  },
})
