/** Limite de contexto de cada modelo, da lista do próprio OpenCode (plugins uso e poda). */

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

/**
 * Devolve uma função provedor+modelo -> limite de contexto que recarrega a lista do OpenCode
 * (`listar`, normalmente ctx.model.list) no máximo uma vez por minuto quando o modelo é novo.
 */
export function carregadorDeLimites(listar: () => Promise<unknown>, nome: string) {
  let limites = new Map<string, number>()
  let carregadoEm = 0
  return async (provedor?: string, modelo?: string): Promise<number | undefined> => {
    if (!provedor || !modelo) return undefined
    const chave = `${provedor}/${modelo}`
    if (!limites.has(chave) && Date.now() - carregadoEm > 60_000) {
      carregadoEm = Date.now()
      try {
        limites = mapaDeLimites(await listar())
      } catch (err) {
        console.error(`[${nome}] não consegui listar os modelos: ${err}`)
      }
    }
    return limites.get(chave)
  }
}
