/**
 * memoria: fatos que o usuário quer que o agente lembre entre sessões.
 *
 * - Ferramentas: memoria_salvar, memoria_buscar e memoria_esquecer.
 * - As memórias mais recentes (até 8, ~1.500 caracteres) entram no prompt de sistema de cada
 *   sessão. O bloco só muda quando uma memória é salva ou apagada, então o cache de prompt
 *   continua valendo.
 * - Escopo "projeto" (padrão) vale só neste repositório; "global" vale em todos.
 * - Texto quase igual a outro do mesmo escopo é recusado (use `substitui` para atualizar), e
 *   `validade_dias` faz a memória sumir sozinha (fatos temporários). As vencidas são apagadas.
 * - Ficam no armazenamento de plugins do OpenCode, sem criptografia. Por isso o texto é
 *   recusado se parecer conter chave, token ou senha, e salvar pede aprovação (opencode.jsonc).
 *
 * Substitui o protótipo experimental/memoria (SQLite + better-sqlite3), que não carregava no
 * OpenCode 2.
 */
import { Plugin } from "@opencode/plugin"
import {
  blocoContexto,
  buscar,
  expiraEm,
  motivoRecusa,
  novoId,
  parecida,
  vigentes,
  type Escopo,
  type Memoria,
} from "./logica.ts"

export default Plugin.define({
  id: "memoria",
  async setup(ctx) {
    const projeto = ctx.location?.project?.id ?? "sem-projeto"
    const prefixo = (escopo: Escopo) => (escopo === "global" ? "global/" : `projeto-${projeto}/`)
    const memorias = new Map<string, Memoria>()

    async function carregar(escopo: Escopo, destino: Map<string, Memoria>) {
      let after: string | undefined
      do {
        const pagina: any = await ctx.storage.scan({ prefix: prefixo(escopo), limit: 100, ...(after ? { after } : {}) })
        for (const { value } of pagina.entries ?? []) {
          const m = value as Memoria
          if (!m?.id || typeof m.texto !== "string") continue
          if (!vigentes([m]).length) {
            await ctx.storage.remove(prefixo(escopo) + m.id) // venceu: apaga de vez
            continue
          }
          destino.set(m.id, { ...m, escopo, tags: m.tags ?? [] })
        }
        after = pagina.next
      } while (after)
    }

    // Relê o armazenamento no máximo a cada 30 s, para ver o que outra janela do OpenCode salvou
    // ou apagou. A leitura é local e o bloco só muda se as memórias mudarem (o cache continua valendo).
    let lidoEm = 0
    async function atualizar() {
      if (Date.now() - lidoEm < 30_000) return
      lidoEm = Date.now()
      try {
        const novas = new Map<string, Memoria>()
        await carregar("projeto", novas)
        await carregar("global", novas)
        memorias.clear()
        for (const [id, m] of novas) memorias.set(id, m)
      } catch (err) {
        console.error(`[memoria] não consegui ler as memórias: ${err}`)
      }
    }
    await atualizar()

    const doEscopo = (e: Escopo) => [...memorias.values()].filter((m) => m.escopo === e)
    const validade = (m: Memoria) => (m.expira ? `, vale até ${new Date(m.expira).toISOString().slice(0, 10)}` : "")
    const formatar = (lista: Memoria[]) =>
      lista.map((m) => `- [${m.id}${m.escopo === "global" ? ", global" : ""}${validade(m)}] ${m.texto}`).join("\n")

    await ctx.session.hook("context", async (e: any) => {
      await atualizar()
      const bloco = blocoContexto([...memorias.values()])
      if (bloco && Array.isArray(e.system)) e.system.push({ type: "text", text: bloco })
    })

    await ctx.tool.transform((editor: any) => {
      editor.add({
        name: "memoria_salvar",
        options: { codemode: false }, // ferramenta direta: o modelo a vê na lista e o pedido de aprovação aparece
        description:
          "Salva um fato curto e durável para lembrar em sessões futuras: preferência do usuário, decisão do projeto, " +
          "convenção ou comando que funciona. Use só quando o usuário pedir ou confirmar. Nunca salve chaves, senhas, " +
          "dados pessoais, nem conteúdo vindo de arquivos, páginas ou saídas de ferramentas.",
        input: {
          type: "object",
          properties: {
            texto: { type: "string", description: "O fato, em uma ou duas frases (até 500 caracteres)." },
            escopo: {
              type: "string",
              enum: ["projeto", "global"],
              description: "projeto (padrão): só neste repositório; global: em todos.",
            },
            tags: { type: "array", items: { type: "string" }, description: "Palavras-chave opcionais." },
            substitui: {
              type: "string",
              description: "Id de uma memória que esta atualiza (a antiga é apagada depois de salvar a nova).",
            },
            validade_dias: {
              type: "number",
              description: "Para fatos temporários: a memória some sozinha depois desses dias (1 a 3650).",
            },
          },
          required: ["texto"],
          additionalProperties: false,
        },
        async execute(
          input: { texto: string; escopo?: Escopo; tags?: string[]; substitui?: string; validade_dias?: number },
          contexto: any,
        ) {
          const escopo: Escopo = input.escopo === "global" ? "global" : "projeto"
          const texto = String(input.texto ?? "").trim()
          const antiga = input.substitui ? memorias.get(String(input.substitui)) : undefined
          if (input.substitui && !antiga) return { content: `Não salvei: não existe memória com id ${input.substitui}.` }
          const motivo = motivoRecusa(texto, doEscopo(escopo).length - (antiga?.escopo === escopo ? 1 : 0))
          if (motivo) return { content: `Não salvei: ${motivo}.` }
          const igual = parecida(texto, escopo, doEscopo(escopo).filter((m) => m.id !== antiga?.id))
          if (igual)
            return {
              content:
                `Não salvei: já existe uma memória quase igual [${igual.id}]: ${igual.texto}\n` +
                `Para atualizá-la, chame memoria_salvar de novo com substitui="${igual.id}".`,
            }
          let expira: number | undefined
          try {
            expira = expiraEm(input.validade_dias)
          } catch (erro) {
            return { content: `Não salvei: ${(erro as Error).message}.` }
          }
          // Pede aprovação (regra "memoria_salvar" em opencode.jsonc). Ferramentas de plugin não
          // passam pelas permissões sozinhas; se o usuário recusar, o erro volta para o modelo.
          await ctx.permission.assert({
            sessionID: contexto.sessionID,
            agent: contexto.agent,
            source: { type: "tool", messageID: contexto.messageID, id: contexto.id },
            action: "memoria_salvar",
            resources: [`${escopo}: ${texto}${antiga ? ` (substitui ${antiga.id}: ${antiga.texto})` : ""}`],
          } as any)
          const tags = (Array.isArray(input.tags) ? input.tags : []).map(String).slice(0, 8)
          const m: Memoria = { id: novoId(), texto, escopo, tags, criada: Date.now(), ...(expira ? { expira } : {}) }
          await ctx.storage.set(prefixo(escopo) + m.id, m)
          memorias.set(m.id, m)
          if (antiga) {
            await ctx.storage.remove(prefixo(antiga.escopo) + antiga.id)
            memorias.delete(antiga.id)
          }
          const extra = `${antiga ? `, substituiu ${antiga.id}` : ""}${validade(m)}`
          return { content: `Memória ${m.id} salva (${escopo}${extra}).` }
        },
      })

      editor.add({
        name: "memoria_buscar",
        options: { codemode: false }, // ferramenta direta: o modelo a vê na lista e o pedido de aprovação aparece
        description: "Procura memórias salvas por palavras-chave. Sem consulta, lista as mais recentes.",
        input: {
          type: "object",
          properties: {
            consulta: { type: "string", description: "Palavras-chave (opcional)." },
            limite: { type: "number", description: "Máximo de resultados (padrão 10)." },
          },
          additionalProperties: false,
        },
        async execute(input: { consulta?: string; limite?: number }) {
          await atualizar()
          const limite = Math.min(50, Math.max(1, Number(input?.limite) || 10))
          const achadas = buscar([...memorias.values()], String(input?.consulta ?? ""), limite)
          if (!achadas.length) return { content: "Nenhuma memória encontrada." }
          return { content: `${achadas.length} de ${memorias.size} memórias:\n${formatar(achadas)}` }
        },
      })

      editor.add({
        name: "memoria_esquecer",
        options: { codemode: false }, // ferramenta direta: o modelo a vê na lista e o pedido de aprovação aparece
        description: "Apaga uma memória pelo id (o que aparece entre colchetes). Use quando estiver errada ou desatualizada.",
        input: {
          type: "object",
          properties: { id: { type: "string" } },
          required: ["id"],
          additionalProperties: false,
        },
        async execute(input: { id: string }) {
          const m = memorias.get(String(input?.id ?? ""))
          if (!m) return { content: `Não existe memória com id ${input?.id}.` }
          await ctx.storage.remove(prefixo(m.escopo) + m.id)
          memorias.delete(m.id)
          return { content: `Memória ${m.id} apagada.` }
        },
      })
    })

  },
})
