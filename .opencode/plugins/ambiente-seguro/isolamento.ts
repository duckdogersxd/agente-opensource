/**
 * Isolamento dos comandos de terminal pelo bwrap ou pelo Landlock (.opencode/bin/isolar). O
 * ./iniciar.sh liga:
 *  - AGENTE_ISOLAR_ARQUIVOS=1 sempre que o bwrap funciona (AGENTE_SEM_ISOLAMENTO=1 desliga): o
 *    comando só grava no projeto, em /tmp e nos caches, e não vê as pastas de credenciais;
 *  - AGENTE_SEM_REDE=1 no modo privado: o comando não alcança a internet (localhost continua);
 *  - AGENTE_ISOLADOR=landlock quando o bwrap não pode rodar (contêineres): o mesmo limite de
 *    arquivos vem do Landlock do kernel, sem cortar a rede.
 * O texto do comando não muda, então as permissões e policies continuam valendo como antes.
 */
import { fileURLToPath } from "node:url"

export const SCRIPT_ISOLAR = fileURLToPath(new URL("../../bin/isolar", import.meta.url))

type ComandoDeShell = { shell?: string; env?: Record<string, string> }

/**
 * Troca o shell do comando pelo isolar quando algum isolamento está ligado. `projeto` é a pasta
 * que fica gravável (a do OpenCode, não o cwd do comando). Diz se trocou.
 */
export function isolar(e: ComandoDeShell, ambiente: Record<string, string | undefined>, projeto: string): boolean {
  const arquivos = ambiente.AGENTE_ISOLAR_ARQUIVOS === "1"
  const semRede = ambiente.AGENTE_SEM_REDE === "1"
  if (!arquivos && !semRede) return false
  e.env ??= {}
  e.env.AGENTE_SHELL_REAL = e.shell || ambiente.SHELL || "/bin/sh"
  e.env.AGENTE_PROJETO_DIR = projeto
  e.env.AGENTE_ISOLAR_ARQUIVOS = arquivos ? "1" : ""
  e.env.AGENTE_SEM_REDE = semRede ? "1" : ""
  e.env.AGENTE_ISOLADOR = ambiente.AGENTE_ISOLADOR === "landlock" ? "landlock" : "bwrap"
  e.shell = SCRIPT_ISOLAR
  return true
}
