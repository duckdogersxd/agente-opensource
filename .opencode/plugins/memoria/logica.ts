/**
 * Lógica pura do plugin `memoria` (sem dependências do OpenCode, testada em tests/plugins/).
 */

export type Escopo = "projeto" | "global"

export type Memoria = {
  id: string
  texto: string
  escopo: Escopo
  tags: string[]
  criada: number
}

export const LIMITE_TEXTO = 500
export const LIMITE_POR_ESCOPO = 200
export const ITENS_NO_CONTEXTO = 8
export const CARACTERES_NO_CONTEXTO = 1500

// Formatos conhecidos de chaves e tokens. A memória fica em disco sem criptografia e é
// enviada ao modelo em toda sessão, então nada parecido com credencial pode entrar.
const PADROES_SEGREDO: RegExp[] = [
  /\bsk-[A-Za-z0-9_-]{16,}/, // OpenAI, OpenRouter, DeepSeek...
  /\bnvapi-[A-Za-z0-9_-]{16,}/, // NVIDIA
  /\bgsk_[A-Za-z0-9]{16,}/, // Groq
  /\bcsk-[A-Za-z0-9]{16,}/, // Cerebras
  /\boc_sk[A-Za-z0-9_-]{8,}/, // OpenCode
  /\bkgl[a-z]*_[A-Za-z0-9]{16,}/i, // Kaggle
  /\bAIza[0-9A-Za-z_-]{30,}/, // Google
  /\bAQ\.Ab[0-9A-Za-z_-]{16,}/, // Google (OAuth)
  /\bAKIA[0-9A-Z]{16}\b/, // AWS
  /\bgh[pousr]_[A-Za-z0-9]{20,}/, // GitHub
  /\bgithub_pat_[A-Za-z0-9_]{20,}/,
  /\bxox[abprs]-[A-Za-z0-9-]{10,}/, // Slack
  /\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\./, // JWT
  /-----BEGIN [A-Z ]*PRIVATE KEY-----/,
  /\b(api[_-]?key|secret|token|senha|password|passwd)\s*[:=]\s*\S{8,}/i,
  /:\/\/[^/\s:@]+:[^/\s@]+@/, // usuário:senha@host em URL
]

export function pareceSegredo(texto: string): boolean {
  return PADROES_SEGREDO.some((p) => p.test(texto))
}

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
export function buscar(memorias: Memoria[], consulta: string, limite = 10): Memoria[] {
  const termos = new Set(palavras(consulta))
  const recentes = [...memorias].sort((a, b) => b.criada - a.criada)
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
export function blocoContexto(memorias: Memoria[], maxItens = ITENS_NO_CONTEXTO, maxChars = CARACTERES_NO_CONTEXTO): string {
  if (!memorias.length) return ""
  // Das mais novas para as mais antigas, até o limite; unshift deixa a lista em ordem de criação.
  const recentes = [...memorias].sort((a, b) => b.criada - a.criada).slice(0, maxItens)
  const linhas: string[] = []
  let total = 0
  for (const m of recentes) {
    const linha = `- [${m.id}${m.escopo === "global" ? ", global" : ""}] ${m.texto.replace(/\s+/g, " ")}`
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
