/**
 * Lógica pura do plugin `memoria` (sem dependências do OpenCode, testada em tests/plugins/).
 */
import { pareceSegredo } from "../../lib/segredos.ts"

export { pareceSegredo }

export type Escopo = "projeto" | "global"

export type Memoria = {
  id: string
  texto: string
  escopo: Escopo
  tags: string[]
  criada: number
  expira?: number // fim da validade (ms); sem ela, a memória vale até ser esquecida
}

const DIA = 86_400_000
export const VALIDADE_MAXIMA_DIAS = 3650

export const LIMITE_TEXTO = 500
export const LIMITE_POR_ESCOPO = 200
export const ITENS_NO_CONTEXTO = 8
export const CARACTERES_NO_CONTEXTO = 1500

/** Motivo para recusar a gravação, ou undefined se a memória pode ser salva. */
export function motivoRecusa(texto: string, quantasNoEscopo: number): string | undefined {
  const t = texto.trim()
  if (!t) return "o texto está vazio"
  if (t.length > LIMITE_TEXTO) return `o texto tem ${t.length} caracteres; o limite é ${LIMITE_TEXTO} (resuma o fato)`
  if (pareceSegredo(t)) return "o texto parece conter uma chave, token ou senha; memórias nunca guardam credenciais"
  if (quantasNoEscopo >= LIMITE_POR_ESCOPO)
    return `já existem ${quantasNoEscopo} memórias neste escopo; esqueça as desatualizadas antes de salvar outra`
  return undefined
}

/** Memórias ainda válidas (as vencidas somem do contexto e da busca). */
export function vigentes(memorias: Memoria[], agora = Date.now()): Memoria[] {
  return memorias.filter((m) => !m.expira || m.expira > agora)
}

/** Fim da validade para `dias`, ou undefined (sem validade). Lança erro se o valor não faz sentido. */
export function expiraEm(dias: unknown, agora = Date.now()): number | undefined {
  if (dias === undefined || dias === null || dias === "") return undefined
  const n = Number(dias)
  if (!Number.isFinite(n) || n < 1 || n > VALIDADE_MAXIMA_DIAS)
    throw new Error(`validade_dias deve ser um número de 1 a ${VALIDADE_MAXIMA_DIAS}`)
  return agora + Math.round(n) * DIA
}

/** Uma memória do mesmo escopo que diz praticamente o mesmo (mesmas palavras), se houver. */
export function parecida(texto: string, escopo: Escopo, memorias: Memoria[]): Memoria | undefined {
  const novas = new Set(palavras(texto))
  if (!novas.size) return undefined
  return memorias.find((m) => {
    if (m.escopo !== escopo) return false
    const velhas = new Set(palavras(m.texto))
    const comuns = [...novas].filter((p) => velhas.has(p)).length
    const uniao = new Set([...novas, ...velhas]).size
    return comuns / uniao >= 0.8
  })
}

/** "há 3 meses" para memórias com um mês ou mais (o modelo deve desconfiar das antigas). */
export function idade(criada: number, agora = Date.now()): string {
  const meses = Math.floor((agora - criada) / (30 * DIA))
  if (meses < 1) return ""
  if (meses < 12) return meses === 1 ? "há 1 mês" : `há ${meses} meses`
  const anos = Math.floor(meses / 12)
  return anos === 1 ? "há 1 ano" : `há ${anos} anos`
}

const PARADAS = new Set(
  "a o e de da do das dos em no na nos nas um uma para por com que se ao the and for with from this that are".split(" "),
)

export function palavras(texto: string): string[] {
  return texto
    .normalize("NFD")
    .replace(/[̀-ͯ]/g, "")
    .toLowerCase()
    .split(/[^a-z0-9_.-]+/)
    .map((p) => p.replace(/^[.-]+|[.-]+$/g, ""))
    .filter((p) => p.length >= 2 && !PARADAS.has(p))
}

export function novoId(agora = Date.now(), aleatorio = Math.random): string {
  return `m${agora.toString(36)}${Math.floor(aleatorio() * 36 ** 3)
    .toString(36)
    .padStart(3, "0")}`
}

/** Memórias mais relevantes para a consulta (vazia = as mais recentes). */
export function buscar(memorias: Memoria[], consulta: string, limite = 10, agora = Date.now()): Memoria[] {
  const termos = new Set(palavras(consulta))
  const recentes = vigentes(memorias, agora).sort((a, b) => b.criada - a.criada)
  if (!termos.size) return recentes.slice(0, limite)
  return recentes
    .map((m) => {
      const ps = new Set([...palavras(m.texto), ...m.tags.flatMap(palavras)])
      let pontos = 0
      for (const t of termos) if (ps.has(t)) pontos++
      return { m, pontos }
    })
    .filter((x) => x.pontos > 0)
    .sort((a, b) => b.pontos - a.pontos) // sort estável: empate mantém a mais recente primeiro
    .slice(0, limite)
    .map((x) => x.m)
}

/**
 * Bloco injetado no prompt de sistema: as memórias mais recentes, em ordem de criação (a lista
 * só muda quando uma memória é salva ou esquecida, o que preserva o cache de prompt).
 */
export function blocoContexto(
  todas: Memoria[],
  maxItens = ITENS_NO_CONTEXTO,
  maxChars = CARACTERES_NO_CONTEXTO,
  agora = Date.now(),
): string {
  const memorias = vigentes(todas, agora)
  if (!memorias.length) return ""
  // Das mais novas para as mais antigas, até o limite; unshift deixa a lista em ordem de criação.
  const recentes = [...memorias].sort((a, b) => b.criada - a.criada).slice(0, maxItens)
  const linhas: string[] = []
  let total = 0
  for (const m of recentes) {
    const marcas = [m.id, m.escopo === "global" ? "global" : "", idade(m.criada, agora)].filter(Boolean).join(", ")
    const linha = `- [${marcas}] ${m.texto.replace(/\s+/g, " ")}`
    if (total + linha.length > maxChars) break
    linhas.unshift(linha)
    total += linha.length
  }
  if (!linhas.length) return ""
  const resto = memorias.length - linhas.length
  return [
    "<memoria>",
    "Fatos que o usuário pediu para lembrar entre sessões. Podem estar desatualizados: confirme no código",
    "antes de agir sobre eles. Use memoria_buscar para procurar outros e memoria_esquecer para apagar.",
    ...linhas,
    ...(resto > 0 ? [`(mais ${resto} memórias salvas; use memoria_buscar)`] : []),
    "</memoria>",
  ].join("\n")
}
