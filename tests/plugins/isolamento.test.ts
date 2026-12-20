import assert from "node:assert/strict"
import { execFileSync, spawnSync } from "node:child_process"
import { existsSync, mkdtempSync, readFileSync, rmSync, statSync, writeFileSync } from "node:fs"
import { tmpdir } from "node:os"
import { join } from "node:path"
import { test } from "node:test"
import { fileURLToPath } from "node:url"
import { isolar, SCRIPT_ISOLAR } from "../../.opencode/plugins/ambiente-seguro/isolamento.ts"

test("isolar troca o shell pelo script, guarda o shell real e a pasta do projeto", () => {
  const e = { command: "pytest -q", shell: "/usr/bin/zsh", env: { PATH: "/usr/bin" } as Record<string, string> }
  assert.equal(isolar(e, { AGENTE_ISOLAR_ARQUIVOS: "1" }, "/proj"), true)
  assert.equal(e.shell, SCRIPT_ISOLAR)
  assert.equal(e.env.AGENTE_SHELL_REAL, "/usr/bin/zsh")
  assert.equal(e.env.AGENTE_PROJETO_DIR, "/proj")
  assert.equal(e.env.AGENTE_ISOLAR_ARQUIVOS, "1")
  assert.equal(e.env.AGENTE_SEM_REDE, "")
  assert.equal(e.env.AGENTE_ISOLADOR, "bwrap")
  assert.equal(e.command, "pytest -q") // o comando não muda: as permissões já olharam o texto dele
})

test("isolar liga só a rede no modo privado sem isolamento de arquivos", () => {
  const e = { shell: "/bin/bash", env: {} as Record<string, string> }
  assert.equal(isolar(e, { AGENTE_SEM_REDE: "1" }, "/proj"), true)
  assert.equal(e.env.AGENTE_SEM_REDE, "1")
  assert.equal(e.env.AGENTE_ISOLAR_ARQUIVOS, "")
})

test("isolar repassa o Landlock quando o iniciar.sh o escolheu", () => {
  const e = { shell: "/bin/bash", env: {} as Record<string, string> }
  isolar(e, { AGENTE_ISOLAR_ARQUIVOS: "1", AGENTE_ISOLADOR: "landlock" }, "/proj")
  assert.equal(e.env.AGENTE_ISOLADOR, "landlock")
})

test("isolar não mexe em nada com os dois isolamentos desligados", () => {
  const e = { command: "ls", shell: "/bin/bash", env: {} as Record<string, string> }
  for (const env of [{}, { AGENTE_SEM_REDE: "" }, { AGENTE_ISOLAR_ARQUIVOS: "0" }]) {
    assert.equal(isolar(e, env, "/proj"), false)
    assert.deepEqual(e, { command: "ls", shell: "/bin/bash", env: {} })
  }
})

test("isolar usa o $SHELL quando o OpenCode não informa o shell", () => {
  const e: { shell?: string; env: Record<string, string> } = { env: {} }
  isolar(e, { AGENTE_SEM_REDE: "1", SHELL: "/bin/bash" }, "/proj")
  assert.equal(e.env.AGENTE_SHELL_REAL, "/bin/bash")
})

test("o script isolar existe, é executável e falha sem bwrap em vez de rodar sem isolamento", () => {
  assert.ok(existsSync(SCRIPT_ISOLAR), SCRIPT_ISOLAR)
  assert.ok(statSync(SCRIPT_ISOLAR).mode & 0o111, "sem permissão de execução")
  assert.equal(SCRIPT_ISOLAR, fileURLToPath(new URL("../../.opencode/bin/isolar", import.meta.url)))
  const r = spawnSync("/bin/bash", [SCRIPT_ISOLAR, "-c", "echo ok"], {
    env: { PATH: "/nenhum", AGENTE_SHELL_REAL: "/bin/sh", AGENTE_ISOLAR_ARQUIVOS: "1" },
    encoding: "utf8",
  })
  assert.equal(r.status, 126)
  assert.equal(r.stdout, "")
  assert.match(r.stderr, /bwrap não encontrado/)
})

const temBwrap = spawnSync("bwrap", ["--ro-bind", "/", "/", "--dev-bind", "/dev", "/dev", "true"]).status === 0

test("com bwrap, o comando grava no projeto e não fora dele, nem pelo python", { skip: !temBwrap && "sem bwrap" }, () => {
  const projeto = mkdtempSync(join(tmpdir(), "isolar-"))
  // Fora do projeto e fora de /tmp: a pasta dos testes deste repositório.
  const fora = fileURLToPath(new URL("./.isolar-nao-deveria-existir", import.meta.url))
  try {
    const rodar = (cmd: string) =>
      execFileSync(SCRIPT_ISOLAR, ["-c", cmd], {
        cwd: projeto,
        env: { ...process.env, AGENTE_SHELL_REAL: "/bin/sh", AGENTE_ISOLAR_ARQUIVOS: "1", AGENTE_PROJETO_DIR: projeto },
        encoding: "utf8",
      })
    rodar("echo ok > dentro.txt")
    assert.equal(readFileSync(join(projeto, "dentro.txt"), "utf8"), "ok\n")
    const saida = rodar(
      `echo x > '${fora}' 2>/dev/null && echo SHELL_GRAVOU; ` +
        `python3 -c "open('${fora}','w')" 2>/dev/null && echo PYTHON_GRAVOU; echo fim`,
    )
    assert.equal(saida.trim(), "fim")
    assert.equal(existsSync(fora), false)
  } finally {
    rmSync(projeto, { recursive: true, force: true })
    rmSync(fora, { force: true })
  }
})

test("com bwrap, a pasta de chaves aparece vazia para o comando", { skip: !temBwrap && "sem bwrap" }, () => {
  const chaves = mkdtempSync(join(tmpdir(), "isolar-chaves-"))
  try {
    writeFileSync(join(chaves, ".env"), "X=1\n")
    const saida = execFileSync(SCRIPT_ISOLAR, ["-c", `ls -A '${chaves}' | wc -l`], {
      env: {
        ...process.env,
        AGENTE_SHELL_REAL: "/bin/sh",
        AGENTE_ISOLAR_ARQUIVOS: "1",
        AGENTE_PROJETO_DIR: tmpdir(),
        AGENTE_CHAVES_DIR: chaves,
      },
      encoding: "utf8",
    })
    assert.equal(saida.trim(), "0")
  } finally {
    rmSync(chaves, { recursive: true, force: true })
  }
})

const temLandlock = spawnSync("python3", ["-I", fileURLToPath(new URL("../../.opencode/bin/landlock.py", import.meta.url)), "--testar"]).status === 0

test("com o Landlock, o comando grava no projeto, não fora, e não lê as chaves", { skip: !temLandlock && "sem Landlock" }, () => {
  const projeto = mkdtempSync(join(tmpdir(), "isolar-ll-"))
  const chaves = mkdtempSync(join(tmpdir(), "isolar-ll-chaves-"))
  const fora = fileURLToPath(new URL("./.isolar-nao-deveria-existir", import.meta.url))
  try {
    writeFileSync(join(chaves, ".env"), "X=1\n")
    const saida = execFileSync(
      SCRIPT_ISOLAR,
      ["-c", `echo ok > dentro.txt; echo x > '${fora}' 2>/dev/null && echo GRAVOU_FORA; cat '${chaves}/.env' 2>/dev/null && echo LEU_CHAVES; echo fim`],
      {
        cwd: projeto,
        env: {
          ...process.env,
          AGENTE_SHELL_REAL: "/bin/sh",
          AGENTE_ISOLAR_ARQUIVOS: "1",
          AGENTE_ISOLADOR: "landlock",
          AGENTE_PROJETO_DIR: projeto,
          AGENTE_CHAVES_DIR: chaves,
        },
        encoding: "utf8",
      },
    )
    assert.equal(saida.trim(), "fim")
    assert.equal(readFileSync(join(projeto, "dentro.txt"), "utf8"), "ok\n")
    assert.equal(existsSync(fora), false)
  } finally {
    rmSync(projeto, { recursive: true, force: true })
    rmSync(chaves, { recursive: true, force: true })
    rmSync(fora, { force: true })
  }
})

test("com o Landlock, o modo privado recusa em vez de rodar com rede", () => {
  const r = spawnSync("/bin/bash", [SCRIPT_ISOLAR, "-c", "echo ok"], {
    env: { PATH: process.env.PATH, AGENTE_SHELL_REAL: "/bin/sh", AGENTE_ISOLADOR: "landlock", AGENTE_SEM_REDE: "1" },
    encoding: "utf8",
  })
  assert.equal(r.status, 126)
  assert.equal(r.stdout, "")
  assert.match(r.stderr, /não corta a rede/)
})
