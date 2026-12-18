/**
 * Isolamento dos comandos de terminal pelo bwrap (.opencode/bin/isolar). O ./iniciar.sh liga
 * AGENTE_ISOLAR_ARQUIVOS=1 sempre que o bwrap funciona (AGENTE_SEM_ISOLAMENTO=1 desliga): o comando só
 * grava no projeto, em /tmp e nos caches, e não vê as pastas de credenciais. O texto do comando não
 * muda, então as permissões e policies continuam valendo como antes.
 */
import { fileURLToPath } from "node:url"

export const SCRIPT_ISOLAR = fileURLToPath(new URL("../../bin/isolar", import.meta.url))

type ComandoDeShell = { shell?: string; env?: Record<string, string> }

/**
 * Troca o shell do comando pelo isolar quando o isolamento está ligado. `projeto` é a pasta que fica
 * gravável (a do OpenCode, não o cwd do comando). Diz se trocou.
 */
export function isolar(e: ComandoDeShell, ambiente: Record<string, string | undefined>, projeto: string): boolean {
  if (ambiente.AGENTE_ISOLAR_ARQUIVOS !== "1") return false
  e.env ??= {}
  e.env.AGENTE_SHELL_REAL = e.shell || ambiente.SHELL || "/bin/sh"
  e.env.AGENTE_PROJETO_DIR = projeto
  e.shell = SCRIPT_ISOLAR
  return true
}
