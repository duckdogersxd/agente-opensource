/**
 * Lógica do plugin repeticao, sem dependências do OpenCode (testada em tests/plugins/).
 *
 * Ideia do repeat-tool-reminder do DeepSeek Harness (MIT): contar chamadas idênticas seguidas
 * (mesma ferramenta, mesmos argumentos em qualquer ordem) e lembrar o modelo na 3ª, 5ª e 8ª.
 * Modelos gratuitos menores entram nesse laço com frequência (ler o mesmo arquivo, rodar o mesmo
 * teste sem mudar nada) e gastam a cota sem avançar.
 */

export const LIMIARES = [3, 5, 8]
/** Ferramentas que repetem de propósito (lista de tarefas, perguntas ao usuário). */
export const IGNORADAS = new Set(["todowrite", "todoread", "question"])
const MAX_ARGUMENTOS = 300

/** JSON com as chaves em ordem: {"b":1,"a":2} e {"a":2,"b":1} são a mesma chamada. */
export function canonico(valor: unknown): string {
  if (Array.isArray(valor)) return `[${valor.map(canonico).join(",")}]`
  if (valor && typeof valor === "object") {
    const pares = Object.keys(valor as object)
      .sort()
      .map((k) => `${JSON.stringify(k)}:${canonico((valor as Record<string, unknown>)[k])}`)
    return `{${pares.join(",")}}`
  }
  return JSON.stringify(valor) ?? "null"
}

/** Conta, por sessão, quantas vezes seguidas a mesma chamada aconteceu. */
export class Contador {
  private ultimas = new Map<string, { chave: string; vezes: number }>()

  /** Registra a chamada e devolve quantas vezes seguidas ela aconteceu (0 para as ignoradas). */
  registrar(sessao: string, ferramenta: string, entrada: unknown): number {
    if (IGNORADAS.has(ferramenta)) return 0
    const chave = `${ferramenta}\n${canonico(entrada)}`
    const anterior = this.ultimas.get(sessao)
    const vezes = anterior?.chave === chave ? anterior.vezes + 1 : 1
    this.ultimas.set(sessao, { chave, vezes })
    return vezes
  }

  esquecer(sessao: string): void {
    this.ultimas.delete(sessao)
  }
}

/** O lembrete para anexar ao resultado, ou null quando `vezes` não é um dos limiares. */
export function lembrete(ferramenta: string, entrada: unknown, vezes: number): string | null {
  if (!LIMIARES.includes(vezes)) return null
  if (vezes === LIMIARES[0]) {
    return (
      `[repetição] Esta é a ${vezes}ª chamada seguida de ${ferramenta} com os mesmos argumentos. ` +
      "Analise o resultado anterior antes de chamar de novo: ele não vai mudar se nada mudou."
    )
  }
  let argumentos = canonico(entrada)
  if (argumentos.length > MAX_ARGUMENTOS) argumentos = `${argumentos.slice(0, MAX_ARGUMENTOS)}…`
  return [
    `[repetição] ${vezes} chamadas seguidas e idênticas:`,
    `- ferramenta: ${ferramenta}`,
    `- argumentos: ${argumentos}`,
    "Você parece estar em laço. Escolha uma saída: mude de abordagem (outro arquivo, outro comando, " +
      "corrigir o código antes de rodar de novo), junte outra evidência, ou, se já tem o que precisa, conclua.",
  ].join("\n")
}
