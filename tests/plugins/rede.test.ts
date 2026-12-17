import assert from "node:assert/strict"
import { execFileSync } from "node:child_process"
import { existsSync, statSync } from "node:fs"
import { test } from "node:test"
import { fileURLToPath } from "node:url"
import { isolarRede, SCRIPT_SEM_REDE } from "../../.opencode/plugins/ambiente-seguro/rede.ts"

test("isolarRede troca o shell pelo sem-rede e guarda o shell real no ambiente", () => {
  const e = { command: "pytest -q", shell: "/usr/bin/zsh", env: { PATH: "/usr/bin" } as Record<string, string> }
  assert.equal(isolarRede(e, { AGENTE_SEM_REDE: "1" }), true)
  assert.equal(e.shell, SCRIPT_SEM_REDE)
  assert.equal(e.env.AGENTE_SHELL_REAL, "/usr/bin/zsh")
  assert.equal(e.command, "pytest -q") // o comando não muda: as permissões já olharam o texto dele
})

test("isolarRede não mexe em nada fora do modo sem rede", () => {
  const e = { command: "ls", shell: "/bin/bash", env: {} as Record<string, string> }
  for (const env of [{}, { AGENTE_SEM_REDE: "" }, { AGENTE_SEM_REDE: "0" }]) {
    assert.equal(isolarRede(e, env), false)
    assert.deepEqual(e, { command: "ls", shell: "/bin/bash", env: {} })
  }
})

test("isolarRede usa o $SHELL quando o OpenCode não informa o shell", () => {
  const e: { shell?: string; env: Record<string, string> } = { env: {} }
  isolarRede(e, { AGENTE_SEM_REDE: "1", SHELL: "/bin/bash" })
  assert.equal(e.env.AGENTE_SHELL_REAL, "/bin/bash")
})

test("o script sem-rede existe, é executável e passa os argumentos ao shell real", () => {
  assert.ok(existsSync(SCRIPT_SEM_REDE), SCRIPT_SEM_REDE)
  assert.ok(statSync(SCRIPT_SEM_REDE).mode & 0o111, "sem permissão de execução")
  assert.equal(SCRIPT_SEM_REDE, fileURLToPath(new URL("../../.opencode/bin/sem-rede", import.meta.url)))
  // sem bwrap (CI, macOS) o script falha com uma mensagem clara em vez de rodar com rede
  let saida = ""
  try {
    saida = execFileSync(SCRIPT_SEM_REDE, ["-c", "echo ok"], {
      env: { PATH: "/nenhum", AGENTE_SHELL_REAL: "/bin/sh" },
      encoding: "utf8",
      stdio: "pipe",
    })
  } catch (erro: any) {
    saida = String(erro.stderr)
  }
  assert.match(saida, /bwrap não encontrado/)
})
