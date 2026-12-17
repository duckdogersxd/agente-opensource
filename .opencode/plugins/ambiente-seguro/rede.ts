/**
 * Modo privado sem rede: o ./iniciar.sh liga AGENTE_SEM_REDE=1 quando a Execução está no Kaggle e o
 * bwrap funciona. Aí cada comando de terminal do agente roda pelo .opencode/bin/sem-rede, que separa
 * a rede (o comando não alcança a internet; localhost continua). O texto do comando não muda, então
 * as permissões e policies continuam valendo como antes.
 */
import { fileURLToPath } from "node:url"

export const SCRIPT_SEM_REDE = fileURLToPath(new URL("../../bin/sem-rede", import.meta.url))

type ComandoDeShell = { shell?: string; env?: Record<string, string> }

/** Troca o shell do comando pelo sem-rede quando o modo sem rede está ligado. Diz se trocou. */
export function isolarRede(e: ComandoDeShell, ambiente: Record<string, string | undefined>): boolean {
  if (ambiente.AGENTE_SEM_REDE !== "1") return false
  e.env ??= {}
  e.env.AGENTE_SHELL_REAL = e.shell || ambiente.SHELL || "/bin/sh"
  e.shell = SCRIPT_SEM_REDE
  return true
}
