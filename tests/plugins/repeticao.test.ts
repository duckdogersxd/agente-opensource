import assert from "node:assert/strict"
import { test } from "node:test"
import { canonico, Contador, lembrete } from "../../.opencode/plugins/repeticao/logica.ts"

test("canonico ignora a ordem das chaves, também dentro de listas e objetos", () => {
  assert.equal(canonico({ b: 1, a: { d: [1, { y: 2, x: 1 }], c: null } }), canonico({ a: { c: null, d: [1, { x: 1, y: 2 }] }, b: 1 }))
  assert.notEqual(canonico({ a: 1 }), canonico({ a: "1" }))
  assert.equal(canonico(undefined), "null")
})

test("o contador soma chamadas idênticas seguidas e zera numa diferente", () => {
  const c = new Contador()
  assert.equal(c.registrar("s", "read", { path: "a" }), 1)
  assert.equal(c.registrar("s", "read", { path: "a" }), 2)
  assert.equal(c.registrar("s", "read", { path: "a" }), 3)
  assert.equal(c.registrar("s", "read", { path: "b" }), 1)
  assert.equal(c.registrar("s", "read", { path: "a" }), 1)
})

test("cada sessão tem a sua contagem", () => {
  const c = new Contador()
  c.registrar("s1", "bash", { command: "pytest" })
  assert.equal(c.registrar("s2", "bash", { command: "pytest" }), 1)
  assert.equal(c.registrar("s1", "bash", { command: "pytest" }), 2)
  c.esquecer("s1")
  assert.equal(c.registrar("s1", "bash", { command: "pytest" }), 1)
})

test("ferramentas que repetem de propósito não contam nem zeram", () => {
  const c = new Contador()
  c.registrar("s", "read", { path: "a" })
  assert.equal(c.registrar("s", "todowrite", { todos: [] }), 0)
  assert.equal(c.registrar("s", "read", { path: "a" }), 2)
})

test("o lembrete sai só nos limiares: curto na 3ª, detalhado na 5ª e na 8ª", () => {
  for (const n of [1, 2, 4, 6, 7, 9]) assert.equal(lembrete("read", { path: "a" }, n), null)
  const curto = lembrete("read", { path: "a" }, 3)!
  assert.match(curto, /3ª chamada seguida de read/)
  assert.doesNotMatch(curto, /argumentos:/)
  const detalhado = lembrete("bash", { command: "pytest -q" }, 5)!
  assert.match(detalhado, /ferramenta: bash/)
  assert.match(detalhado, /"command":"pytest -q"/)
  assert.ok(lembrete("bash", { command: "x" }, 8))
})

test("argumentos enormes são cortados no lembrete", () => {
  const texto = lembrete("write", { content: "x".repeat(5000) }, 5)!
  assert.ok(texto.length < 800, String(texto.length))
  assert.match(texto, /…/)
})
