/**
 * Lógica do plugin verificar-edicao, sem dependências do OpenCode (testada em tests/plugins/).
 *
 * O OpenCode (2.5.1 e 2.6.4) aceita "lsp" na configuração, mas não inicia servidor nenhum (testado em
 * 16/12/2026). Em vez disso, depois de cada edit/write roda o linter do arquivo e devolve os
 * problemas junto com o resultado da edição, para o modelo corrigir no mesmo passo.
 */
import { spawnSync } from "node:child_process"
import { existsSync } from "node:fs"
import { extname, isAbsolute, join, relative, resolve } from "node:path"

const LINTERS: Record<string, (arquivo: string) => string[]> = {
  ".py": (a) => ["ruff", "check", "--output-format", "concise", "--no-fix", a],
  ".sh": (a) => ["shellcheck", "-f", "gcc", a],
}

/** O comando que verifica o arquivo (caminho relativo à raiz), ou null se não há linter para ele. */
export function comandoDeVerificacao(arquivo: string, raiz: string): string[] | null {
  const montar = LINTERS[extname(arquivo).toLowerCase()]
  if (!montar) return null
  const cmd = montar(arquivo)
  const doProjeto = join(raiz, ".venv", "bin", cmd[0]) // ruff e shellcheck do projeto, se houver
  if (existsSync(doProjeto)) cmd[0] = doProjeto
  return cmd
}

/** Até `max` linhas não vazias da saída, avisando quantas ficaram de fora. */
export function resumir(saida: string, max = 20): string {
  const linhas = saida.split("\n").filter((l) => l.trim() && !/^(Found \d+ error|\[\*\] \d+ fixable)/.test(l))
  if (linhas.length <= max) return linhas.join("\n")
  return [...linhas.slice(0, max), `… mais ${linhas.length - max} linha(s)`].join("\n")
}

type Resultado = { content: string | { type: string; text?: string }[]; [k: string]: unknown }

/** Acrescenta um bloco de texto ao resultado de uma ferramenta. */
export function anexar(resultado: Resultado, texto: string): Resultado {
  const content = Array.isArray(resultado.content)
    ? [...resultado.content, { type: "text", text: texto }]
    : `${resultado.content}\n\n${texto}`
  return { ...resultado, content }
}

/**
 * Roda o linter no arquivo. undefined: não há linter para ele (ou não foi possível rodar);
 * "": sem problemas; senão, o texto para anexar ao resultado da edição.
 */
export function verificar(caminho: string, raiz: string): string | undefined {
  const absoluto = isAbsolute(caminho) ? caminho : resolve(raiz, caminho)
  const rel = relative(raiz, absoluto)
  const cmd = comandoDeVerificacao(rel.startsWith("..") ? absoluto : rel, raiz)
  if (!cmd || !existsSync(absoluto)) return undefined
  const r = spawnSync(cmd[0], cmd.slice(1), { cwd: raiz, encoding: "utf8", timeout: 15_000 })
  if (r.error || r.status === null) return undefined // linter ausente ou travado: não atrapalha a edição
  if (r.status === 0) return ""
  const saida = resumir(`${r.stdout}\n${r.stderr}`)
  if (!saida) return undefined
  return `O linter achou problemas depois desta edição (${cmd[0].split("/").pop()}); corrija antes de seguir:\n${saida}`
}
