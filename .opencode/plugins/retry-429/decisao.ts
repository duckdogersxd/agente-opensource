/**
 * Lógica pura do plugin retry-429 (sem dependências do OpenCode, testada em tests/plugins/).
 */

export type Decisao = { retry: false; aviso?: string } | { retry: true; delay: number; aviso: string }

export type Falha = {
  status?: number
  texto: string // o erro inteiro em JSON, para procurar mensagens conhecidas
  tentativa: number // 2 = primeira nova tentativa (a requisição inicial é a 1)
  modelo: string // provedor/modelo, só para o aviso
}

const ESPERA_429_MS = [15_000, 30_000, 60_000, 120_000]
// O serviço de contas do Zen às vezes cai por minutos (503 em toda chamada); ~4 min no total.
const ESPERA_AUTH_ZEN_MS = [10_000, 20_000, 40_000, 60_000, 120_000]
const ESPERA_5XX_MS = [5_000, 10_000, 20_000]

const TROCAR = "troque de modelo com /models (por exemplo, para kilo/kilo-auto/free ou um da NVIDIA); no agente run a troca é sozinha"

function agendar(esperas: number[], tentativa: number, motivo: string, desistir: string): Decisao {
  // O OpenCode chama o hook com a tentativa que vai acontecer: 2 = primeira nova tentativa.
  const i = Math.max(2, tentativa) - 2
  if (i >= esperas.length) return { retry: false, aviso: `${motivo}; desisti após ${esperas.length} tentativas: ${desistir}` }
  return { retry: true, delay: esperas[i], aviso: `${motivo}; nova tentativa ${i + 1}/${esperas.length} em ${esperas[i] / 1000} s` }
}

/** O erro em JSON para procurar mensagens conhecidas; nunca lança (erro circular, BigInt...). */
export function textoDoErro(erro: unknown): string {
  try {
    return JSON.stringify(erro ?? {})
  } catch {
    const e = erro as { message?: unknown; type?: unknown } | undefined
    return `${String(e?.type ?? "")} ${String(e?.message ?? "")}`
  }
}

/** Decisão de retry, ou undefined para deixar o OpenCode decidir (erros que não são de limite nem do servidor). */
export function decidir(f: Falha): Decisao | undefined {
  if (f.texto.includes("FreeUsageLimitError")) {
    return { retry: false, aviso: `cota gratuita do OpenCode Zen esgotada (${f.modelo}): ${TROCAR}` }
  }
  if (f.status === 429) {
    return agendar(ESPERA_429_MS, f.tentativa, `limite do provedor (429) em ${f.modelo}`, TROCAR)
  }
  if (typeof f.status === "number" && f.status >= 500) {
    if (f.texto.includes("Account authentication is unavailable")) {
      return agendar(
        ESPERA_AUTH_ZEN_MS,
        f.tentativa,
        `autenticação de contas do OpenCode Zen fora do ar (503) em ${f.modelo}; é instabilidade do servidor deles, não da sua chave`,
        `${TROCAR}, e volte depois`,
      )
    }
    return agendar(ESPERA_5XX_MS, f.tentativa, `erro do servidor (${f.status}) em ${f.modelo}`, TROCAR)
  }
  return undefined
}
