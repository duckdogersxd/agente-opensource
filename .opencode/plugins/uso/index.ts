/**
 * uso: registro local de requisições, erros, latência, tokens e limites por provedor/modelo.
 *
 * Grava uma linha JSON por evento em ~/.local/state/agente-opensource/uso.jsonl (ou no caminho
 * de AGENTE_USO_ARQUIVO). Não grava prompts, respostas, chaves nem URLs completas: só host,
 * status, tempo, contagem de tokens e os cabeçalhos x-ratelimit-* que o provedor devolve.
 *
 * A ferramenta `uso_resumo` (usada pelo comando /uso) mostra o resumo das últimas horas, com alertas.
 * Com AGENTE_ORCAMENTO="opencode=5M,cerebras=100M" (tokens por dia), mostra o orçamento do dia e,
 * se algum estourar, põe um aviso no prompt de sistema para o agente avisar o usuário.
 *
 * Uma requisição que falha sem resposta HTTP (tempo esgotado, conexão recusada) não vira
 * "requisicao", porque o hook http.response não roda; ela aparece como "retry", com o tipo do erro.
 */
import { Plugin } from "@opencode/plugin"
import { appendFile, mkdir, readFile, rename, stat } from "node:fs/promises"
import { homedir } from "node:os"
import { dirname, join } from "node:path"
import {
  arquivosDeUso,
  avisoDeOrcamento,
  cabecalhosDeLimite,
  eventoDeCompactacao,
  hostDe,
  inicioDoDia,
  lerLinhas,
  lerOrcamento,
  mapaDeLimites,
  mensagemSegura,
  resumir,
  type Registro,
} from "./resumo.ts"

const ARQUIVO =
  process.env.AGENTE_USO_ARQUIVO ||
  join(process.env.XDG_STATE_HOME || join(homedir(), ".local", "state"), "agente-opensource", "uso.jsonl")
const TAMANHO_MAXIMO = 5 * 1024 * 1024 // acima disso, o arquivo vira uso.jsonl.1 e recomeça
const ORCAMENTO = lerOrcamento(process.env.AGENTE_ORCAMENTO)
// Passos de hoje, em memória, para conferir o orçamento a cada passo sem reler o arquivo.
let passosDoDia: Registro[] = []

async function lerRegistros(): Promise<Registro[]> {
  // Inclui o arquivo girado (.1): a janela pedida pode começar antes da rotação.
  const partes = await Promise.all(arquivosDeUso(ARQUIVO).map((a) => readFile(a, "utf8").catch(() => "")))
  return lerLinhas(partes.join("\n"))
}

let fila: Promise<void> = Promise.resolve()

function gravar(r: Registro) {
  if (r.tipo === "passo" && ORCAMENTO.size) passosDoDia.push(r)
  // Grava em série para não intercalar linhas; erro de disco nunca derruba a sessão.
  fila = fila
    .then(async () => {
      await mkdir(dirname(ARQUIVO), { recursive: true, mode: 0o700 })
      const tamanho = await stat(ARQUIVO).then((s) => s.size, () => 0)
      if (tamanho > TAMANHO_MAXIMO) await rename(ARQUIVO, `${ARQUIVO}.1`)
      await appendFile(ARQUIVO, JSON.stringify(r) + "\n", { mode: 0o600 })
    })
    .catch((err) => console.error(`[uso] não consegui gravar ${ARQUIVO}: ${err}`))
}

export default Plugin.define({
  id: "uso",
  async setup(ctx) {
    const inicio = new WeakMap<object, number>()

    // Limite de contexto de cada modelo, da lista do próprio OpenCode; recarrega no máximo 1x/min.
    let limites = new Map<string, number>()
    let carregadoEm = 0
    async function limiteDe(provedor?: string, modelo?: string): Promise<number | undefined> {
      if (!provedor || !modelo) return undefined
      const chave = `${provedor}/${modelo}`
      if (!limites.has(chave) && Date.now() - carregadoEm > 60_000) {
        carregadoEm = Date.now()
        try {
          limites = mapaDeLimites(await (ctx as any).model.list())
        } catch (err) {
          console.error(`[uso] não consegui listar os modelos: ${err}`)
        }
      }
      return limites.get(chave)
    }
    const modeloDoPasso = new Map<string, { agente?: string; provedor?: string; modelo?: string }>()

    if (ORCAMENTO.size) {
      const hoje = inicioDoDia(Date.now())
      passosDoDia = (await lerRegistros()).filter((r) => r.tipo === "passo" && r.t >= hoje)
      await ctx.session.hook("context", (e: any) => {
        const hoje = inicioDoDia(Date.now())
        if (passosDoDia.length && passosDoDia[0].t < hoje) passosDoDia = passosDoDia.filter((r) => r.t >= hoje)
        const aviso = avisoDeOrcamento(passosDoDia, ORCAMENTO)
        if (aviso && Array.isArray(e.system)) e.system.push({ type: "text", text: aviso })
      })
    }

    await ctx.session.hook("http.request", (e: any) => {
      if (e.request) inicio.set(e.request, Date.now())
    })

    await ctx.session.hook("http.response", (e: any) => {
      const comeco = e.request ? inicio.get(e.request) : undefined
      gravar({
        tipo: "requisicao",
        t: Date.now(),
        sessao: e.sessionID,
        tipoChamada: e.kind,
        agente: e.agent,
        provedor: e.model?.providerID,
        modelo: e.model?.id,
        host: hostDe(e.request?.url),
        status: e.response?.status ?? 0,
        ms: comeco ? Date.now() - comeco : undefined,
        limites: e.response?.headers ? cabecalhosDeLimite(e.response.headers) : undefined,
      })
    })

    await ctx.session.hook("retry", (e: any) => {
      gravar({
        tipo: "retry",
        t: Date.now(),
        sessao: e.sessionID,
        provedor: e.model?.providerID,
        modelo: e.model?.id,
        status: e.error?.status,
        erro: e.error?.type,
        mensagem: mensagemSegura(e.error?.message),
        tentativa: e.attempt,
      })
    })

    // Tokens por passo: vêm nos eventos do servidor, não na resposta HTTP (que é um stream).
    const controle = new AbortController()
    ;(async () => {
      try {
        for await (const ev of (ctx as any).event.subscribe({ signal: controle.signal })) {
          const d = ev?.data
          if (!d) continue
          if (eventoDeCompactacao(ev.type)) {
            gravar({ tipo: "evento", t: Date.now(), sessao: d.sessionID, nome: ev.type })
            continue
          }
          if (ev.type === "session.step.started" && d.assistantMessageID) {
            modeloDoPasso.set(d.assistantMessageID, { agente: d.agent, provedor: d.model?.providerID, modelo: d.model?.id })
          } else if (ev.type === "session.step.ended" && d.tokens) {
            const m = modeloDoPasso.get(d.assistantMessageID) ?? {}
            modeloDoPasso.delete(d.assistantMessageID)
            gravar({
              tipo: "passo",
              t: Date.now(),
              sessao: d.sessionID,
              ...m,
              entrada: d.tokens.input ?? 0,
              saida: d.tokens.output ?? 0,
              raciocinio: d.tokens.reasoning ?? 0,
              cacheLido: d.tokens.cache?.read ?? 0,
              limite: await limiteDe(m.provedor, m.modelo),
            })
          }
        }
      } catch (err) {
        if (!controle.signal.aborted) console.error(`[uso] eventos indisponíveis: ${err}`)
      }
    })()

    await ctx.tool.transform((editor: any) => {
      editor.add({
        name: "uso_resumo",
        options: { codemode: false },
        description:
          "Mostra o uso local de modelos (requisições, erros 429/5xx, latência, tokens, cache e limites restantes) por provedor/modelo.",
        input: {
          type: "object",
          properties: { horas: { type: "number", description: "Janela em horas (padrão 24)." } },
          additionalProperties: false,
        },
        async execute(input: { horas?: number }) {
          const horas = Number(input?.horas) > 0 ? Number(input.horas) : 24
          await fila
          return { content: resumir(await lerRegistros(), Date.now() - horas * 3_600_000, Date.now(), ORCAMENTO) }
        },
      })
    })

    return () => controle.abort()
  },
})
