/**
 * retry-429: novas tentativas mais pacientes quando um provedor gratuito limita o uso ou cai.
 *
 * - 429 (limite por minuto): espera 15 s, 30 s, 60 s e 120 s antes de desistir.
 * - 503 "Account authentication is unavailable" (serviço de contas do Zen instável): espera
 *   10 s, 20 s, 40 s, 60 s e 120 s.
 * - Outros 5xx: espera 5 s, 10 s e 20 s.
 * - Cota do OpenCode Zen esgotada (FreeUsageLimitError) não volta em minutos: não tenta de
 *   novo, para você trocar de modelo com /models.
 *
 * O aviso "[retry-429] ..." vai para a saída do servidor do OpenCode, que a interface não mostra
 * (a interface mostra o retry com a mensagem do erro). O histórico de cada retry, com a mensagem,
 * fica no registro do plugin `uso`: veja /uso ou python3 scripts/diagnosticar.py.
 *
 * O OpenCode 2 não permite trocar de provedor dentro de um hook (só de modelo no mesmo
 * provedor), então a troca de provedor continua manual. Veja docs/provedores.md.
 */
import { Plugin } from "@opencode/plugin"
import { decidir, textoDoErro } from "./decisao.ts"

export default Plugin.define({
  id: "retry-429",
  async setup(ctx) {
    await ctx.session.hook("retry", (event: any) => {
      const decisao = decidir({
        status: event.error?.status,
        texto: textoDoErro(event.error),
        tentativa: event.attempt,
        modelo: `${event.model?.providerID ?? "?"}/${event.model?.id ?? "?"}`,
      })
      if (!decisao) return
      if (decisao.aviso) console.warn(`[retry-429] ${decisao.aviso}`)
      event.decision = decisao.retry ? { retry: true, delay: decisao.delay } : { retry: false }
    })
  },
})
