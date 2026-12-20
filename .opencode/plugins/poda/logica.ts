/**
 * Lógica do plugin poda, sem dependências do OpenCode (testada em tests/plugins/).
 *
 * Ideia do compaction-tool-result-pruner do DeepSeek Harness (MIT): saídas grandes de ferramentas
 * antigas (um arquivo lido inteiro, um log de testes) ocupam a maior parte do contexto e, quando
 * ele enche, forçam o resumo da conversa, que custa uma chamada e perde detalhe. Aqui, quando o
 * contexto passa de PRESSAO do limite do modelo, essas saídas antigas viram começo + aviso + fim
 * no pedido enviado. O histórico da sessão continua completo; as saídas mais recentes não mudam.
 *
 * O corte só começa sob pressão e é sempre o mesmo para a mesma saída, então o começo da conversa
 * fica estável entre um passo e outro (o cache do provedor só perde o trecho cortado, uma vez).
 */

export const LIMITE = 8192 // caracteres a partir dos quais uma saída é cortada
export const CABECA = 4096
export const CAUDA = 1024
export const PROTEGIDAS = 4 // as últimas saídas de ferramenta nunca são cortadas
export const PRESSAO = 0.4 // fração do limite (o OpenCode começa o resumo em ~45% e o aplica em 60%)
export const MARCA = "caracteres do meio cortados para economizar contexto"

/** Começo + aviso + fim, contando caracteres Unicode (não corta um emoji ao meio). */
export function cortar(texto: string, limite = LIMITE, cabeca = CABECA, cauda = CAUDA): string {
  const letras = Array.from(texto)
  if (letras.length <= limite) return texto
  const meio = letras.length - cabeca - cauda
  return (
    letras.slice(0, cabeca).join("") +
    `\n\n[… ${meio} ${MARCA}; rode a ferramenta de novo se precisar deles …]\n\n` +
    letras.slice(-cauda).join("")
  )
}

/** Tokens aproximados do pedido (4 caracteres por token), para medir a pressão sem chamar nada. */
export function estimarTokens(system: unknown, messages: unknown): number {
  return Math.ceil((JSON.stringify(system ?? []).length + JSON.stringify(messages ?? []).length) / 4)
}

type Parte = { type?: string; result?: { type?: string; value?: unknown } }

/** As partes tool-result do pedido, na ordem da conversa. */
function resultados(messages: unknown): Parte[] {
  if (!Array.isArray(messages)) return []
  const partes: Parte[] = []
  for (const m of messages) {
    if (m?.role !== "tool" || !Array.isArray(m.content)) continue
    for (const p of m.content) if (p?.type === "tool-result" && p.result) partes.push(p)
  }
  return partes
}

/**
 * Corta, no próprio pedido, as saídas grandes de ferramenta, menos as `protegidas` mais recentes.
 * Devolve quantas saídas cortou e quantos caracteres economizou.
 */
export function podar(messages: unknown, protegidas = PROTEGIDAS): { cortadas: number; economia: number } {
  const partes = resultados(messages)
  let cortadas = 0
  let economia = 0
  const aplicar = (texto: string) => {
    const novo = cortar(texto)
    if (novo !== texto) {
      cortadas++
      economia += texto.length - novo.length
    }
    return novo
  }
  for (const p of partes.slice(0, Math.max(0, partes.length - protegidas))) {
    const r = p.result!
    if (r.type === "text" && typeof r.value === "string") {
      r.value = aplicar(r.value)
    } else if (r.type === "content" && Array.isArray(r.value)) {
      for (const bloco of r.value) {
        if (bloco?.type === "text" && typeof bloco.text === "string") bloco.text = aplicar(bloco.text)
      }
    }
  }
  return { cortadas, economia }
}

/** Há pressão de contexto? (sem limite conhecido, não há como saber: não corta) */
export function sobPressao(tokens: number, limite: number | undefined, pressao = PRESSAO): boolean {
  return typeof limite === "number" && limite > 0 && tokens >= limite * pressao
}
