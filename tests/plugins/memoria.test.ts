import assert from "node:assert/strict"
import { test } from "node:test"
import {
  blocoContexto,
  buscar,
  expiraEm,
  idade,
  LIMITE_POR_ESCOPO,
  type Memoria,
  motivoRecusa,
  novoId,
  palavras,
  parecida,
  pareceSegredo,
  vigentes,
} from "../../.opencode/plugins/memoria/logica.ts"

const mem = (id: string, texto: string, criada: number, extra: Partial<Memoria> = {}): Memoria => ({
  id,
  texto,
  escopo: "projeto",
  tags: [],
  criada,
  ...extra,
})

test("recusa credenciais conhecidas", () => {
  // Valores montados em partes para o gitleaks não confundir o teste com um vazamento.
  const exemplos = [
    "a chave é " + "sk-" + "or-v1-" + "a".repeat(40),
    "nvapi-" + "B".repeat(30),
    "use gsk_" + "c".repeat(30),
    "csk-" + "d".repeat(30),
    "AKIA" + "ABCDEFGHIJKLMNOP",
    "ghp_" + "e".repeat(36),
    "-----BEGIN OPENSSH " + "PRIVATE KEY-----",
    "API_KEY=" + "f".repeat(20),
    "senha: " + "hunter2hunter2",
    "postgres://usuario:" + "segredo123@db.local/app",
  ]
  for (const t of exemplos) assert.ok(pareceSegredo(t), t)
})

test("aceita fatos comuns", () => {
  for (const t of [
    "O usuário prefere respostas em português.",
    "Rodar make check antes de abrir PR.",
    "A chave da NVIDIA fica em ~/.config/agente-chaves/.env (nunca ler).",
    "O token de cache do DeepSeek vale 5 minutos.",
  ])
    assert.equal(pareceSegredo(t), false, t)
})

test("motivoRecusa cobre vazio, tamanho, segredo e limite", () => {
  assert.match(motivoRecusa("   ", 0)!, /vazio/)
  assert.match(motivoRecusa("x".repeat(501), 0)!, /limite/)
  assert.match(motivoRecusa("token=" + "z".repeat(20), 0)!, /credenciais/)
  assert.match(motivoRecusa("ok", LIMITE_POR_ESCOPO)!, /esqueça/)
  assert.equal(motivoRecusa("Preferir pytest a unittest.", 3), undefined)
})

test("palavras ignora acentos, caixa e palavras curtas", () => {
  assert.deepEqual(palavras("Configuração do Kaggle: usar T4!"), ["configuracao", "kaggle", "usar", "t4"])
  assert.deepEqual(palavras("make check"), ["make", "check"])
})

test("novoId é curto e muda com o tempo", () => {
  const a = novoId(1_000, () => 0)
  const b = novoId(2_000, () => 0)
  assert.match(a, /^m[0-9a-z]+$/)
  assert.notEqual(a, b)
})

test("buscar ordena por relevância e, no empate, pela mais recente", () => {
  const lista = [
    mem("a", "Testes rodam com pytest", 1),
    mem("b", "Kaggle usa 2 GPUs T4 e pytest não roda lá", 2),
    mem("c", "Preferir respostas curtas", 3),
    mem("d", "pytest com -q", 4, { tags: ["testes"] }),
  ]
  assert.deepEqual(
    buscar(lista, "testes pytest").map((m) => m.id),
    ["d", "a", "b"],
  )
  assert.deepEqual(
    buscar(lista, "").map((m) => m.id),
    ["d", "c", "b", "a"],
  )
  assert.deepEqual(buscar(lista, "inexistente"), [])
  assert.equal(buscar(lista, "", 2).length, 2)
})

test("blocoContexto vazio quando não há memórias", () => {
  assert.equal(blocoContexto([]), "")
})

test("blocoContexto mantém as mais recentes, em ordem de criação, e avisa o resto", () => {
  const lista = Array.from({ length: 12 }, (_, i) => mem(`m${i}`, `fato ${i}`, i))
  const bloco = blocoContexto(lista, 3, 1500, 100)
  const linhas = bloco.split("\n").filter((l) => l.startsWith("- ["))
  assert.deepEqual(linhas, ["- [m9] fato 9", "- [m10] fato 10", "- [m11] fato 11"])
  assert.match(bloco, /mais 9 memórias/)
  assert.ok(bloco.startsWith("<memoria>") && bloco.endsWith("</memoria>"))
})

test("blocoContexto respeita o limite de caracteres e marca as globais", () => {
  const lista = [mem("g", "global curta", 1, { escopo: "global" }), mem("l", "x".repeat(400), 2)]
  const bloco = blocoContexto(lista, 8, 100, 100)
  assert.doesNotMatch(bloco, /x{400}/)
  assert.equal(blocoContexto(lista, 8, 10, 100), "")
  assert.match(blocoContexto(lista, 8, 1500, 100), /\[g, global\] global curta/)
})

test("blocoContexto é estável (mesma entrada, mesmo texto) para não quebrar o cache", () => {
  const lista = [mem("a", "um", 1), mem("b", "dois", 2)]
  assert.equal(blocoContexto(lista), blocoContexto([...lista].reverse()))
})

const DIA = 86_400_000

test("parecida acha a mesma ideia com outras palavras de ligação, só no mesmo escopo", () => {
  const lista = [mem("m1", "Os testes do projeto rodam com make check", 1), mem("m2", "Usar ruff para lint", 2)]
  assert.equal(parecida("os testes do projeto rodam com o make check", "projeto", lista)?.id, "m1")
  assert.equal(parecida("Testes do projeto: make check", "global", lista), undefined)
  assert.equal(parecida("Os testes de integração rodam com tox", "projeto", lista), undefined)
  assert.equal(parecida("de a o", "projeto", lista), undefined) // só palavras de ligação
})

test("expiraEm valida a validade e vigentes tira as vencidas", () => {
  assert.equal(expiraEm(undefined, 0), undefined)
  assert.equal(expiraEm(7, 0), 7 * DIA)
  for (const ruim of [0, -1, "abc", 99999]) assert.throws(() => expiraEm(ruim, 0), /validade_dias/)
  const lista = [mem("m1", "vale", 1), mem("m2", "venceu", 1, { expira: 10 }), mem("m3", "ainda vale", 1, { expira: 30 })]
  assert.deepEqual(
    vigentes(lista, 20).map((m) => m.id),
    ["m1", "m3"],
  )
})

test("memória vencida some da busca e do contexto; antiga aparece com a idade", () => {
  const agora = 400 * DIA
  const lista = [
    mem("m1", "deploy pelo script publicar.sh", agora - 100 * DIA),
    mem("m2", "servidor de testes fora do ar", agora - DIA, { expira: agora - 1 }),
  ]
  assert.deepEqual(
    buscar(lista, "", 10, agora).map((m) => m.id),
    ["m1"],
  )
  const bloco = blocoContexto(lista, 8, 1500, agora)
  assert.match(bloco, /\[m1, há 3 meses\] deploy/)
  assert.doesNotMatch(bloco, /servidor de testes/)
  assert.equal(idade(agora - 10 * DIA, agora), "")
  assert.equal(idade(agora - 400 * DIA, agora), "há 1 ano")
})
