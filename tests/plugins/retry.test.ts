import assert from "node:assert/strict"
import { test } from "node:test"
import { decidir, textoDoErro } from "../../.opencode/plugins/retry-429/decisao.ts"

const zen = "opencode/deepseek-v4.1-flash-free"

test("cota do Zen esgotada: não insiste e manda trocar de modelo", () => {
  const d = decidir({ status: 429, texto: '{"type":"FreeUsageLimitError"}', tentativa: 2, modelo: zen })
  assert.equal(d?.retry, false)
  assert.match(d!.aviso!, /\/models/)
})

test("429 espera 15, 30, 60 e 120 s e depois desiste", () => {
  const esperas = [2, 3, 4, 5].map((t) => decidir({ status: 429, texto: "", tentativa: t, modelo: zen }))
  assert.deepEqual(
    esperas.map((d) => (d?.retry ? d.delay : 0)),
    [15_000, 30_000, 60_000, 120_000],
  )
  assert.equal(decidir({ status: 429, texto: "", tentativa: 6, modelo: zen })?.retry, false)
})

test("503 de autenticação do Zen é instabilidade do servidor: espera mais e explica", () => {
  const texto = '{"type":"provider.internal","message":"Account authentication is unavailable","status":503}'
  const esperas = [2, 3, 4, 5, 6].map((t) => decidir({ status: 503, texto, tentativa: t, modelo: zen }))
  assert.deepEqual(
    esperas.map((d) => (d?.retry ? d.delay : 0)),
    [10_000, 20_000, 40_000, 60_000, 120_000],
  )
  assert.match(esperas[0]!.aviso!, /OpenCode Zen/)
  assert.match(esperas[0]!.aviso!, /opencode\/deepseek/)
  const fim = decidir({ status: 503, texto, tentativa: 7, modelo: zen })
  assert.equal(fim?.retry, false)
  assert.match(fim!.aviso!, /\/models/)
})

test("outros 5xx: 5, 10 e 20 s, com aviso", () => {
  const d = decidir({ status: 502, texto: "bad gateway", tentativa: 2, modelo: "nvidia/x" })
  assert.deepEqual(d && { retry: d.retry, delay: d.retry ? d.delay : 0 }, { retry: true, delay: 5_000 })
  assert.match(d!.aviso!, /502/)
  assert.equal(decidir({ status: 500, texto: "", tentativa: 5, modelo: "nvidia/x" })?.retry, false)
})

test("tentativa inicial ou ausente conta como a primeira espera", () => {
  const d = decidir({ status: 429, texto: "", tentativa: 0, modelo: zen })
  assert.equal(d?.retry && d.delay, 15_000)
})

test("outros erros ficam com a decisão padrão do OpenCode", () => {
  assert.equal(decidir({ status: 400, texto: "bad request", tentativa: 2, modelo: zen }), undefined)
  assert.equal(decidir({ status: undefined, texto: "timeout", tentativa: 2, modelo: zen }), undefined)
})

test("textoDoErro não quebra com erro circular", () => {
  const erro: any = { status: 503, message: "Account authentication is unavailable" }
  erro.self = erro
  assert.match(textoDoErro(erro), /Account authentication is unavailable/)
  assert.equal(textoDoErro(undefined), "{}")
})
