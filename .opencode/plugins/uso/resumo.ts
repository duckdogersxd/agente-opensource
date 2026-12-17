/**
 * Lógica pura do plugin `uso` (sem dependências do OpenCode, testada em tests/plugins/).
 *
 * Cada linha do arquivo de uso é um Registro em JSON. Nunca guardamos conteúdo de prompts,
 * respostas, URLs com parâmetros ou cabeçalhos além dos de limite de uso.
 */
import { pareceSegredo } from "../../lib/segredos.ts"

export type Registro =
  | {
      tipo: "requisicao"
      t: number
      sessao?: string
      tipoChamada?: string // primary, title, compaction, generate
      agente?: string
      provedor?: string
      modelo?: string
      host?: string
      status: number
      ms?: number // até os cabeçalhos da resposta (o início do stream), não até o fim
      limites?: Record<string, string>
    }
  | {
      tipo: "passo"
      t: number
      sessao?: string
      agente?: string
      provedor?: string
      modelo?: string
      entrada: number
      saida: number
      raciocinio: number
      cacheLido: number
      limite?: number // contexto máximo do modelo, para o scripts/acompanhar.py mostrar a porcentagem
    }
  | {
      tipo: "evento" // evento do servidor ligado à compactação (session.compaction.*)
      t: number
      sessao?: string
      nome: string
    }
  | {
      tipo: "retry"
      t: number
      sessao?: string
      provedor?: string
      modelo?: string
      status?: number
      erro?: string
      mensagem?: string // mensagem de erro do provedor, cortada e sem nada com cara de credencial
      tentativa: number
    }

/** Só estes cabeçalhos são gravados: dizem quanto do limite gratuito ainda resta. */
export function cabecalhosDeLimite(headers: Iterable<[string, string]>): Record<string, string> {
  const out: Record<string, string> = {}
  for (const [k, v] of headers) {
    const nome = k.toLowerCase()
    if (/^(x-)?ratelimit-|^retry-after$/.test(nome)) out[nome] = String(v).slice(0, 40)
  }
  return out
}

/** Mensagem de erro que pode ir para o disco: até 160 caracteres e nunca algo que pareça credencial. */
/** Eventos do servidor sobre o resumo que valem um registro: início, fim e falha. Os deltas (o texto do
 * resumo chegando aos pedaços) ficam de fora: são dezenas por resumo. */
export function eventoDeCompactacao(tipo: string | undefined): boolean {
  return /compact/i.test(tipo ?? "") && !/\.delta$/i.test(tipo ?? "")
}

export function mensagemSegura(m: string | undefined): string | undefined {
  const t = (m ?? "").replace(/\s+/g, " ").trim()
  if (!t) return undefined
  if (pareceSegredo(t)) return "[omitida: parecia conter uma credencial]"
  return t.slice(0, 160)
}

/** provedor/modelo -> limite de contexto, a partir de ctx.model.list() (aceita {data: [...]} ou a lista). */
export function mapaDeLimites(lista: unknown): Map<string, number> {
  const itens: any[] = Array.isArray(lista) ? lista : Array.isArray((lista as any)?.data) ? (lista as any).data : []
  const mapa = new Map<string, number>()
  for (const m of itens) {
    const contexto = m?.limit?.context
    const id = m?.modelID ?? m?.id
    if (typeof contexto === "number" && m?.providerID && id) mapa.set(`${m.providerID}/${id}`, contexto)
  }
  return mapa
}

/** Host sem caminho nem parâmetros (ex.: api.groq.com). */
export function hostDe(url: string | undefined): string | undefined {
  if (!url) return undefined
  try {
    return new URL(url).host
  } catch {
    return undefined
  }
}

/** Arquivos com registros, do mais antigo para o mais novo: o girado (.1) e o atual. */
export function arquivosDeUso(arquivo: string): string[] {
  return [`${arquivo}.1`, arquivo]
}

export function lerLinhas(texto: string): Registro[] {
  const out: Registro[] = []
  for (const linha of texto.split("\n")) {
    if (!linha.trim()) continue
    try {
      const r = JSON.parse(linha)
      if (r && typeof r === "object" && typeof r.t === "number" && typeof r.tipo === "string") out.push(r)
    } catch {
      // linha corrompida (por exemplo, gravação interrompida): ignora
    }
  }
  return out
}

type Linha = {
  chave: string
  requisicoes: number
  erros429: number
  erros5xx: number
  outrosErros: number
  retries: number
  latencias: number[]
  entrada: number
  saida: number
  cacheLido: number
  limites?: Record<string, string>
  limitesEm?: number
}

function percentil(valores: number[], p: number): number {
  if (!valores.length) return 0
  const ord = [...valores].sort((a, b) => a - b)
  return ord[Math.min(ord.length - 1, Math.ceil((p / 100) * ord.length) - 1)]
}

const fmt = (n: number) => (n >= 1_000_000 ? `${(n / 1_000_000).toFixed(1)}M` : n >= 10_000 ? `${Math.round(n / 1000)}k` : String(n))

/** Resumo em Markdown dos registros desde `desdeMs`, agrupado por provedor/modelo. */
export function resumir(
  registros: Registro[],
  desdeMs: number,
  agoraMs = Date.now(),
  orcamento: Map<string, number> = new Map(),
): string {
  const grupos = new Map<string, Linha>()
  const erros = new Map<string, number>()
  const grupo = (r: Registro) => {
    const chave = `${r.provedor ?? "?"}/${r.modelo ?? "?"}`
    let g = grupos.get(chave)
    if (!g) {
      g = { chave, requisicoes: 0, erros429: 0, erros5xx: 0, outrosErros: 0, retries: 0, latencias: [], entrada: 0, saida: 0, cacheLido: 0 }
      grupos.set(chave, g)
    }
    return g
  }
  for (const r of registros) {
    if (r.t < desdeMs || r.tipo === "evento") continue
    const g = grupo(r)
    if (r.tipo === "requisicao") {
      g.requisicoes++
      if (r.status === 429) g.erros429++
      else if (r.status >= 500) g.erros5xx++
      else if (r.status >= 400) g.outrosErros++
      if (typeof r.ms === "number") g.latencias.push(r.ms)
      if (r.limites && Object.keys(r.limites).length && (!g.limitesEm || r.t >= g.limitesEm)) {
        g.limites = r.limites
        g.limitesEm = r.t
      }
    } else if (r.tipo === "passo") {
      g.entrada += r.entrada
      g.saida += r.saida
      g.cacheLido += r.cacheLido
    } else if (r.tipo === "retry") {
      g.retries++
      const chave = `${g.chave} ${r.status ?? "?"}${r.mensagem ? `: ${r.mensagem}` : ""}`
      erros.set(chave, (erros.get(chave) ?? 0) + 1)
    }
  }

  const horas = Math.max(1, Math.round((agoraMs - desdeMs) / 3_600_000))
  if (!grupos.size) return `Nenhum uso registrado nas últimas ${horas} h.`

  const avisos = alertas(registros, orcamento, agoraMs)
  const linhas = [
    ...(avisos.length ? ["Alertas:", ...avisos.map((a) => `- ${a}`), ""] : []),
    `Uso nas últimas ${horas} h (registro local; não inclui o que outros programas gastaram):`,
    "",
    "| Provedor/modelo | Requisições | 429 | 5xx | Outros erros | Retries | 1ª resposta (mediana) | p95 | Tokens entrada (cache) | Saída |",
    "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
  ]
  const ordem = [...grupos.values()].sort((a, b) => b.requisicoes - a.requisicoes || a.chave.localeCompare(b.chave))
  for (const g of ordem) {
    const total = g.entrada + g.cacheLido
    const pctCache = total ? ` (${Math.round((100 * g.cacheLido) / total)}%)` : ""
    linhas.push(
      `| ${g.chave} | ${g.requisicoes} | ${g.erros429} | ${g.erros5xx} | ${g.outrosErros} | ${g.retries} | ` +
        `${(percentil(g.latencias, 50) / 1000).toFixed(1)} s | ${(percentil(g.latencias, 95) / 1000).toFixed(1)} s | ` +
        `${fmt(total)}${pctCache} | ${fmt(g.saida)} |`,
    )
  }
  const comLimite = ordem.filter((g) => g.limites)
  if (comLimite.length) {
    linhas.push("", "Último limite informado pelo provedor:")
    for (const g of comLimite) {
      const l = g.limites!
      const partes = Object.entries(l)
        .filter(([k]) => /remaining|reset|retry-after/.test(k))
        .map(([k, v]) => `${k.replace(/^x-ratelimit-/, "")}=${v}`)
      if (partes.length) linhas.push(`- ${g.chave}: ${partes.join(", ")}`)
    }
  }
  if (orcamento.size) {
    const hoje = tokensHoje(registros, agoraMs)
    linhas.push("", "Orçamento de hoje (AGENTE_ORCAMENTO):")
    for (const [provedor, limite] of orcamento) {
      const usado = hoje.get(provedor) ?? 0
      linhas.push(`- ${provedor}: ${fmt(usado)} de ${fmt(limite)} tokens (${Math.round((100 * usado) / limite)}%)`)
    }
  }
  if (erros.size) {
    linhas.push("", "Erros mais frequentes (que geraram nova tentativa):")
    const ordenados = [...erros.entries()].sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0])).slice(0, 8)
    for (const [chave, n] of ordenados) linhas.push(`- ${n}× ${chave}`)
  }
  return linhas.join("\n")
}

// ---------------------------------------------------------------------------------------------
// Orçamento diário e alertas. Os modelos são gratuitos: o "custo" que importa é a cota de cada
// provedor. AGENTE_ORCAMENTO="opencode=5M,cerebras=100M" define quantos tokens processados
// (entrada + cache + saída) por dia, no fuso local, cada provedor pode gastar.

/** "opencode=5M, cerebras=200k" -> {opencode: 5_000_000, cerebras: 200_000}. Itens inválidos são ignorados. */
export function lerOrcamento(texto: string | undefined): Map<string, number> {
  const orcamento = new Map<string, number>()
  for (const item of (texto ?? "").split(",")) {
    const m = item.trim().match(/^([\w.-]+)\s*=\s*(\d+(?:\.\d+)?)\s*([kKmM]?)$/)
    if (!m) continue
    const base = Number(m[2])
    const mult = { k: 1e3, m: 1e6 }[m[3].toLowerCase() as "k" | "m"] ?? 1
    if (base > 0) orcamento.set(m[1], Math.round(base * mult))
  }
  return orcamento
}

/** Meia-noite (local) do dia de `agora`. */
export function inicioDoDia(agora: number): number {
  const d = new Date(agora)
  d.setHours(0, 0, 0, 0)
  return d.getTime()
}

/** Tokens processados hoje por provedor. */
export function tokensHoje(registros: Registro[], agora = Date.now()): Map<string, number> {
  const desde = inicioDoDia(agora)
  const total = new Map<string, number>()
  for (const r of registros) {
    if (r.tipo !== "passo" || r.t < desde || r.t > agora || !r.provedor) continue
    total.set(r.provedor, (total.get(r.provedor) ?? 0) + r.entrada + r.cacheLido + r.saida)
  }
  return total
}

/** Situação do orçamento de um provedor: undefined (abaixo de 80%), "perto" ou "excedido". */
export function situacao(usado: number, limite: number): "perto" | "excedido" | undefined {
  if (usado >= limite) return "excedido"
  if (usado >= 0.8 * limite) return "perto"
  return undefined
}

/** Alertas atuais: orçamento, limite do provedor quase no fim e novas tentativas em sequência. */
export function alertas(registros: Registro[], orcamento: Map<string, number>, agora = Date.now()): string[] {
  const out: string[] = []
  const hoje = tokensHoje(registros, agora)
  for (const [provedor, limite] of orcamento) {
    const usado = hoje.get(provedor) ?? 0
    const s = situacao(usado, limite)
    if (s)
      out.push(
        `${provedor}: ${fmt(usado)} de ${fmt(limite)} tokens hoje (${Math.round((100 * usado) / limite)}%)` +
          (s === "excedido" ? ": orçamento excedido" : ": perto do orçamento"),
      )
  }
  // último cabeçalho de limite por provedor
  const ultimo = new Map<string, Record<string, string>>()
  for (const r of registros)
    if (r.tipo === "requisicao" && r.provedor && r.limites && Object.keys(r.limites).length) ultimo.set(r.provedor, r.limites)
  for (const [provedor, l] of ultimo) {
    for (const tipo of ["requests", "tokens"]) {
      const total = Number(l[`x-ratelimit-limit-${tipo}`])
      const resta = Number(l[`x-ratelimit-remaining-${tipo}`])
      if (total > 0 && Number.isFinite(resta) && resta / total < 0.1) {
        const renova = l[`x-ratelimit-reset-${tipo}`]
        out.push(
          `${provedor}: restam ${resta} de ${total} ${tipo === "requests" ? "requisições" : "tokens"} no período` +
            (renova ? ` (renova em ${renova})` : ""),
        )
      }
    }
  }
  const retries = new Map<string, number>()
  for (const r of registros)
    if (r.tipo === "retry" && r.t >= agora - 3_600_000 && r.t <= agora)
      retries.set(r.provedor ?? "?", (retries.get(r.provedor ?? "?") ?? 0) + 1)
  for (const [provedor, n] of retries)
    if (n >= 3) out.push(`${provedor}: ${n} novas tentativas na última hora (veja os erros abaixo; se continuar, troque com /models)`)
  return out
}

/** Aviso para o prompt de sistema quando algum orçamento estourou (ou undefined). */
export function avisoDeOrcamento(registros: Registro[], orcamento: Map<string, number>, agora = Date.now()): string | undefined {
  const hoje = tokensHoje(registros, agora)
  const excedidos = [...orcamento].filter(([p, limite]) => situacao(hoje.get(p) ?? 0, limite) === "excedido")
  if (!excedidos.length) return undefined
  return [
    "<orcamento>",
    `O orçamento diário de tokens foi excedido hoje em: ${excedidos.map(([p, l]) => `${p} (${fmt(l)})`).join(", ")}.`,
    "Avise o usuário uma vez, no início da sua próxima resposta, e sugira continuar amanhã ou trocar de modelo",
    "com /models. Não deixe de fazer o que foi pedido por causa disso.",
    "</orcamento>",
  ].join("\n")
}
