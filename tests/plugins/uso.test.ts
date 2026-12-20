import assert from "node:assert/strict"
import { test } from "node:test"
import { mapaDeLimites } from "../../.opencode/lib/limites.ts"
import {
  alertas,
  arquivosDeUso,
  avisoDeOrcamento,
  cabecalhosDeLimite,
  eventoDeCompactacao,
  hostDe,
  inicioDoDia,
  lerLinhas,
  lerOrcamento,
  mensagemSegura,
  type Registro,
  resumir,
  tokensHoje,
} from "../../.opencode/plugins/uso/resumo.ts"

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

test("mensagemSegura corta mensagens longas e omite as que parecem credenciais", () => {
  assert.equal(mensagemSegura("Account authentication is unavailable"), "Account authentication is unavailable")
  assert.equal(mensagemSegura("x".repeat(500))!.length, 160)
  assert.equal(mensagemSegura("invalid key " + "sk-" + "a".repeat(30)), "[omitida: parecia conter uma credencial]")
  assert.equal(mensagemSegura(undefined), undefined)
  assert.equal(mensagemSegura("  "), undefined)
})

test("resumir lista os erros mais frequentes, com a mensagem", () => {
  const base = { provedor: "opencode", modelo: "deepseek-v4.1-flash-free" }
  const msg = "Account authentication is unavailable"
  const regs: Registro[] = [
    { tipo: "retry", t: 10, tentativa: 2, status: 503, mensagem: msg, ...base },
    { tipo: "retry", t: 20, tentativa: 3, status: 503, mensagem: msg, ...base },
    { tipo: "retry", t: 30, tentativa: 2, status: 429, ...base },
  ]
  const r = resumir(regs, 0, H)
  assert.match(r, /Erros mais frequentes/)
  assert.match(r, /- 2× opencode\/deepseek-v4.1-flash-free 503: Account authentication is unavailable/)
  assert.match(r, /- 1× opencode\/deepseek-v4.1-flash-free 429/)
  assert.ok(r.indexOf("2×") < r.indexOf("1×"))
})

test("resumir ignora eventos do servidor (não viram provedor '?')", () => {
  const regs: Registro[] = [
    { tipo: "evento", t: 10, sessao: "s", nome: "session.compaction.ended" },
    { tipo: "requisicao", t: 10, status: 200, provedor: "g", modelo: "m" },
  ]
  const r = resumir(regs, 0, H)
  assert.doesNotMatch(r, /\?\/\?/)
  assert.match(r, /\| g\/m \| 1 \|/)
})

test("limiteDe acha o limite de contexto na lista de modelos do OpenCode", () => {
  const lista = {
    data: [
      { providerID: "opencode", modelID: "deepseek-v4.1-flash-free", id: "deepseek-v4.1-flash-free", limit: { context: 200000 } },
      { providerID: "nvidia", id: "nvidia/nemotron-x", limit: { context: 1048576 } },
      { providerID: "sem", id: "limite" },
    ],
  }
  const mapa = mapaDeLimites(lista)
  assert.equal(mapa.get("opencode/deepseek-v4.1-flash-free"), 200000)
  assert.equal(mapa.get("nvidia/nvidia/nemotron-x"), 1048576)
  assert.equal(mapa.has("sem/limite"), false)
  assert.equal(mapaDeLimites([lista.data[0]]).size, 1) // também aceita a lista direta
  assert.equal(mapaDeLimites(undefined).size, 0)
})

test("arquivosDeUso lê o arquivo girado (.1) antes do atual", () => {
  assert.deepEqual(arquivosDeUso("/x/uso.jsonl"), ["/x/uso.jsonl.1", "/x/uso.jsonl"])
})

test("eventoDeCompactacao grava início, fim e falha, mas não cada pedaço do resumo", () => {
  for (const tipo of ["session.compaction.started", "session.compaction.ended", "session.compaction.failed"]) {
    assert.equal(eventoDeCompactacao(tipo), true, tipo)
  }
  // o resumo chega em dezenas de deltas: gravar cada um encheria o registro e o acompanhar
  assert.equal(eventoDeCompactacao("session.compaction.delta"), false)
  assert.equal(eventoDeCompactacao("session.step.ended"), false)
  assert.equal(eventoDeCompactacao(undefined), false)
})

test("lerOrcamento aceita k e M e ignora itens inválidos", () => {
  assert.deepEqual(
    [...lerOrcamento("opencode=5M, cerebras = 200k,groq=1000, nvidia=abc, =3, zai=0, x=1.5M")],
    [
      ["opencode", 5_000_000],
      ["cerebras", 200_000],
      ["groq", 1000],
      ["x", 1_500_000],
    ],
  )
  assert.equal(lerOrcamento(undefined).size, 0)
})

const AGORA = new Date(2026, 11, 16, 15, 0, 0).getTime()
const passo = (t: number, provedor: string, entrada: number, cacheLido = 0, saida = 0): Registro => ({
  tipo: "passo",
  t,
  provedor,
  modelo: "m",
  entrada,
  saida,
  raciocinio: 0,
  cacheLido,
})

test("tokensHoje soma entrada, cache e saída só a partir da meia-noite local", () => {
  const ontem = inicioDoDia(AGORA) - 1
  const regs = [passo(ontem, "opencode", 9_999_999), passo(AGORA - 1000, "opencode", 100, 800, 50), passo(AGORA, "cerebras", 10)]
  assert.deepEqual([...tokensHoje(regs, AGORA)], [
    ["opencode", 950],
    ["cerebras", 10],
  ])
})

test("alertas: orçamento perto e excedido, limite do provedor no fim e retries em sequência", () => {
  const regs: Registro[] = [
    passo(AGORA - 1000, "opencode", 4_200_000),
    passo(AGORA - 1000, "cerebras", 2_000_000),
    {
      tipo: "requisicao",
      t: AGORA - 500,
      provedor: "groq",
      status: 200,
      limites: { "x-ratelimit-limit-requests": "1000", "x-ratelimit-remaining-requests": "40", "x-ratelimit-reset-requests": "2m" },
    },
    ...[1, 2, 3].map((i): Registro => ({ tipo: "retry", t: AGORA - i * 60_000, provedor: "opencode", status: 503 })),
    { tipo: "retry", t: AGORA - 2 * 3_600_000, provedor: "nvidia", status: 429 },
  ]
  const a = alertas(regs, lerOrcamento("opencode=5M,cerebras=1M,nvidia=10M"), AGORA)
  assert.deepEqual(a, [
    "opencode: 4.2M de 5.0M tokens hoje (84%): perto do orçamento",
    "cerebras: 2.0M de 1.0M tokens hoje (200%): orçamento excedido",
    "groq: restam 40 de 1000 requisições no período (renova em 2m)",
    "opencode: 3 novas tentativas na última hora (veja os erros abaixo; se continuar, troque com /models)",
  ])
  assert.deepEqual(alertas([], new Map(), AGORA), [])
})

test("avisoDeOrcamento só aparece com orçamento excedido e o resumo mostra o orçamento do dia", () => {
  const regs = [passo(AGORA - 1000, "cerebras", 2_000_000)]
  assert.equal(avisoDeOrcamento(regs, lerOrcamento("cerebras=5M"), AGORA), undefined)
  const aviso = avisoDeOrcamento(regs, lerOrcamento("cerebras=1M"), AGORA) ?? ""
  assert.match(aviso, /^<orcamento>/)
  assert.match(aviso, /cerebras \(1.0M\)/)
  const r = resumir(regs, AGORA - 3_600_000, AGORA, lerOrcamento("cerebras=1M"))
  assert.ok(r.startsWith("Alertas:\n- cerebras: 2.0M de 1.0M tokens hoje (200%): orçamento excedido"), r)
  assert.match(r, /Orçamento de hoje \(AGENTE_ORCAMENTO\):\n- cerebras: 2.0M de 1.0M tokens \(200%\)/)
})
