import assert from "node:assert/strict"
import { test } from "node:test"
import { cabecalhosDeLimite, hostDe, lerLinhas, type Registro, resumir } from "../../.opencode/plugins/uso/resumo.ts"

const H = 3_600_000

test("cabecalhosDeLimite guarda só limites e retry-after", () => {
  const h = new Map([
    ["X-RateLimit-Remaining-Requests", "99"],
    ["x-ratelimit-reset-tokens", "5.9s"],
    ["retry-after", "30"],
    ["authorization", "Bearer segredo"],
    ["set-cookie", "a=b"],
    ["x-request-id", "req_1"],
  ])
  assert.deepEqual(cabecalhosDeLimite(h), {
    "x-ratelimit-remaining-requests": "99",
    "x-ratelimit-reset-tokens": "5.9s",
    "retry-after": "30",
  })
})

test("hostDe descarta caminho e parâmetros", () => {
  assert.equal(hostDe("https://api.groq.com/openai/v1/chat/completions?key=x"), "api.groq.com")
  assert.equal(hostDe("não é url"), undefined)
  assert.equal(hostDe(undefined), undefined)
})

test("lerLinhas ignora linhas vazias, corrompidas e sem tipo", () => {
  const texto = ['{"tipo":"retry","t":1,"tentativa":2}', "", "{quebrado", '{"t":2}', '{"tipo":"x"}'].join("\n")
  assert.equal(lerLinhas(texto).length, 1)
})

test("resumir sem registros na janela", () => {
  assert.match(resumir([], 0, 24 * H), /Nenhum uso registrado nas últimas 24 h/)
})

test("resumir agrupa por provedor/modelo e conta erros, retries, latência e cache", () => {
  const agora = 100 * H
  const base = { provedor: "cerebras", modelo: "qwen-3.8-27b" }
  const regs: Registro[] = [
    { tipo: "requisicao", t: agora - 2 * H, status: 200, ms: 1000, ...base },
    { tipo: "requisicao", t: agora - H, status: 200, ms: 3000, ...base, limites: { "x-ratelimit-remaining-requests": "440" } },
    { tipo: "requisicao", t: agora - H, status: 429, ms: 100, ...base },
    { tipo: "requisicao", t: agora - H, status: 503, ...base },
    { tipo: "requisicao", t: agora - H, status: 400, ...base },
    { tipo: "retry", t: agora - H, tentativa: 2, status: 429, ...base },
    { tipo: "passo", t: agora - H, entrada: 1000, saida: 50, raciocinio: 0, cacheLido: 3000, ...base },
    { tipo: "requisicao", t: agora - H, status: 200, ms: 500, provedor: "groq", modelo: "gpt-oss-20b" },
    // fora da janela de 24 h: não conta
    { tipo: "requisicao", t: agora - 30 * H, status: 429, ...base },
  ]
  const r = resumir(regs, agora - 24 * H, agora)
  const linha = r.split("\n").find((l) => l.startsWith("| cerebras/qwen-3.8-27b"))!
  assert.equal(linha, "| cerebras/qwen-3.8-27b | 5 | 1 | 1 | 1 | 1 | 1.0 s | 3.0 s | 4000 (75%) | 50 |")
  assert.match(r, /\| groq\/gpt-oss-20b \| 1 \|/)
  // o mais usado aparece primeiro
  assert.ok(r.indexOf("cerebras/") < r.indexOf("groq/"))
  assert.match(r, /- cerebras\/qwen-3.8-27b: remaining-requests=440/)
})

test("resumir usa o limite mais recente", () => {
  const regs: Registro[] = [
    { tipo: "requisicao", t: 2, status: 200, provedor: "g", modelo: "m", limites: { "x-ratelimit-remaining-requests": "5" } },
    { tipo: "requisicao", t: 1, status: 200, provedor: "g", modelo: "m", limites: { "x-ratelimit-remaining-requests": "9" } },
  ]
  assert.match(resumir(regs, 0, H), /remaining-requests=5/)
})
