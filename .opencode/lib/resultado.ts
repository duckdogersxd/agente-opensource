/** Resultado de ferramenta do OpenCode (usado pelos plugins verificar-edicao e repeticao). */

export type Resultado = { content: string | { type: string; text?: string }[]; [k: string]: unknown }

/** Acrescenta um bloco de texto ao resultado de uma ferramenta. */
export function anexar(resultado: Resultado, texto: string): Resultado {
  const content = Array.isArray(resultado.content)
    ? [...resultado.content, { type: "text", text: texto }]
    : `${resultado.content}\n\n${texto}`
  return { ...resultado, content }
}
