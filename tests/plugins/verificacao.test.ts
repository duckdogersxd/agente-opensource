import assert from "node:assert/strict"
import { existsSync, mkdirSync, mkdtempSync, symlinkSync, writeFileSync } from "node:fs"
import { tmpdir } from "node:os"
import { join } from "node:path"
import { test } from "node:test"
import { fileURLToPath } from "node:url"
import { anexar } from "../../.opencode/lib/resultado.ts"
import {
  comandoDeVerificacao,
  resumir,
  verificar,
} from "../../.opencode/plugins/verificar-edicao/verificacao.ts"

test("comandoDeVerificacao escolhe o linter pela extensão e prefere o do .venv do projeto", () => {
  const raiz = mkdtempSync(join(tmpdir(), "verif-"))
  assert.deepEqual(comandoDeVerificacao("a/b.py", raiz), ["ruff", "check", "--output-format", "concise", "--no-fix", "a/b.py"])
  assert.deepEqual(comandoDeVerificacao("x.sh", raiz), ["shellcheck", "-f", "gcc", "x.sh"])
  assert.equal(comandoDeVerificacao("README.md", raiz), null)
  assert.equal(comandoDeVerificacao("x.ts", raiz), null)

  mkdirSync(join(raiz, ".venv", "bin"), { recursive: true })
  writeFileSync(join(raiz, ".venv", "bin", "ruff"), "")
  assert.equal(comandoDeVerificacao("b.py", raiz)?.[0], join(raiz, ".venv", "bin", "ruff"))
})

test("resumir corta saídas longas e tira linhas vazias", () => {
  const linhas = Array.from({ length: 30 }, (_, i) => `a.py:${i + 1}:1: F401 import não usado`)
  const r = resumir(`${linhas.join("\n")}\n\nFound 30 errors.\n[*] 30 fixable with the --fix option.\n`, 5)
  assert.equal(r.split("\n").length, 6)
  assert.match(r, /mais 25 linha/)
  assert.equal(resumir("  \n\n"), "")
})

test("anexar acrescenta um bloco de texto ao conteúdo, em lista ou em texto", () => {
  assert.deepEqual(anexar({ content: [{ type: "text", text: "Editado" }] }, "problema"), {
    content: [
      { type: "text", text: "Editado" },
      { type: "text", text: "problema" },
    ],
  })
  assert.deepEqual(anexar({ content: "Editado", output: 1 }, "problema"), { content: "Editado\n\nproblema", output: 1 })
})

test("verificar roda o linter de verdade e só fala quando há problema", (t) => {
  const raiz = mkdtempSync(join(tmpdir(), "verif-"))
  // usa o ruff do .venv deste repositório, se houver (na CI ele vem do PATH)
  const ruffDoRepo = fileURLToPath(new URL("../../.venv/bin/ruff", import.meta.url))
  if (existsSync(ruffDoRepo)) {
    mkdirSync(join(raiz, ".venv", "bin"), { recursive: true })
    symlinkSync(ruffDoRepo, join(raiz, ".venv", "bin", "ruff"))
  }
  writeFileSync(join(raiz, "ok.py"), "def soma(a, b):\n    return a + b\n")
  writeFileSync(join(raiz, "ruim.py"), "import os\n\n\ndef soma(a, b):\n    return a + b\n")
  if (verificar("ok.py", raiz) === undefined && verificar("ruim.py", raiz) === undefined) {
    t.skip("ruff não está instalado")
    return
  }
  assert.equal(verificar("ok.py", raiz), "")
  const r = verificar(join(raiz, "ruim.py"), raiz) ?? ""
  assert.match(r, /F401/)
  assert.match(r, /^O linter achou problemas/)
  assert.equal(verificar("nao-existe.txt", raiz), undefined)
})
