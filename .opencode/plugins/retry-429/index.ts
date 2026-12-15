/**
 * retry-429: novas tentativas mais pacientes quando um provedor gratuito limita o uso.
 *
 * - 429 (limite por minuto): espera 15 s, 30 s, 60 s e 120 s antes de desistir.
 * - 5xx e tempo esgotado: espera 5 s, 10 s e 20 s.
 * - Limite de cota do OpenCode Zen (FreeUsageLimitError) não volta em minutos: não tenta de
 *   novo, para você trocar de modelo com /models.
 *
 * O OpenCode 2 não permite trocar de provedor dentro de um hook (só de modelo no mesmo
 * provedor), então a troca de provedor continua manual. Veja docs/provedores.md.
 */
import { Plugin } from "@opencode/plugin"

const ESPERA_429_MS = [15_000, 30_000, 60_000, 120_000]
const ESPERA_5XX_MS = [5_000, 10_000, 20_000]

export default Plugin.define({
  id: "retry-429",
  async setup(ctx) {
    await ctx.session.hook("retry", (event) => {
      const status = event.error?.status
      const texto = JSON.stringify(event.error ?? {})
      const tentativa = Math.max(1, event.attempt) - 1

      if (texto.includes("FreeUsageLimitError")) {
        console.warn("[retry-429] cota do OpenCode Zen esgotada: troque de modelo com /models")
        event.decision = { retry: false }
        return
      }
      if (status === 429) {
        if (tentativa >= ESPERA_429_MS.length) return void (event.decision = { retry: false })
        console.warn(`[retry-429] limite do provedor (429); nova tentativa em ${ESPERA_429_MS[tentativa] / 1000} s`)
        event.decision = { retry: true, delay: ESPERA_429_MS[tentativa] }
        return
      }
      if (typeof status === "number" && status >= 500) {
        if (tentativa >= ESPERA_5XX_MS.length) return void (event.decision = { retry: false })
        event.decision = { retry: true, delay: ESPERA_5XX_MS[tentativa] }
      }
    })
  },
})
