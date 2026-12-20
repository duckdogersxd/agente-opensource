import assert from "node:assert/strict"
import { test } from "node:test"
import { CABECA, CAUDA, cortar, estimarTokens, LIMITE, MARCA, podar, sobPressao } from "../../.opencode/plugins/poda/logica.ts"

const grande = (letra: string) => letra.repeat(LIMITE + 1000)
const resultadoTexto = (valor: string) => ({
  role: "tool",
  content: [{ type: "tool-result", id: "x", name: "read", result: { type: "text", value: valor } }],
})
const resultadoBlocos = (texto: string) => ({
  role: "tool",
  content: [{ type: "tool-result", id: "x", name: "bash", result: { type: "content", value: [{ type: "text", text: texto }] } }],
})

test("cortar mantém o começo e o fim e avisa quanto saiu", () => {
  const texto = "A".repeat(CABECA) + "M".repeat(5000) + "Z".repeat(CAUDA)
  const novo = cortar(texto)
  assert.ok(novo.startsWith("A".repeat(CABECA) + "\n\n[… 5000 " + MARCA))
  assert.ok(novo.endsWith("Z".repeat(CAUDA)))
  assert.ok(!novo.includes("M"))
  assert.ok(novo.length <= LIMITE)
})

test("cortar não mexe em textos dentro do limite e não parte emojis", () => {
  assert.equal(cortar("curto"), "curto")
  const novo = cortar("😀".repeat(LIMITE + 10))
  assert.ok(!novo.includes("�"))
  assert.equal(Array.from(novo.split("\n\n")[0]).length, CABECA)
})

test("podar corta só as saídas antigas e grandes, nos dois formatos do OpenCode", () => {
  const mensagens: any[] = [
    { role: "user", content: "oi" },
    resultadoTexto(grande("a")),
    resultadoBlocos(grande("b")),
    resultadoTexto("pequena"),
    ...["c", "d", "e", "f"].map((l) => resultadoTexto(grande(l))), // as 4 mais recentes
  ]
  const { cortadas, economia } = podar(mensagens)
  assert.equal(cortadas, 2)
  assert.ok(economia > 2 * 1000)
  assert.match(mensagens[1].content[0].result.value, new RegExp(MARCA))
  assert.match(mensagens[2].content[0].result.value[0].text, new RegExp(MARCA))
  assert.equal(mensagens[3].content[0].result.value, "pequena")
  for (const m of mensagens.slice(4)) assert.equal(m.content[0].result.value.length, LIMITE + 1000)
})

test("podar é estável: cortar de novo não muda nada", () => {
  const mensagens: any[] = [resultadoTexto(grande("a")), ...Array(4).fill(0).map(() => resultadoTexto("x"))]
  podar(mensagens)
  const depois = JSON.stringify(mensagens)
  assert.equal(podar(mensagens).cortadas, 0)
  assert.equal(JSON.stringify(mensagens), depois)
})

test("podar aguenta pedidos estranhos sem quebrar", () => {
  assert.deepEqual(podar(undefined), { cortadas: 0, economia: 0 })
  assert.deepEqual(podar([{ role: "tool", content: "texto" }, { role: "tool", content: [{ type: "tool-result" }] }]), {
    cortadas: 0,
    economia: 0,
  })
})

test("pressão: a partir de 40% do limite, e nunca sem limite conhecido", () => {
  assert.equal(sobPressao(39_999, 100_000), false)
  assert.equal(sobPressao(40_000, 100_000), true)
  assert.equal(sobPressao(1e9, undefined), false)
  assert.equal(estimarTokens("abcd", "abcd"), 3) // '"abcd"' duas vezes: 12 caracteres
})
