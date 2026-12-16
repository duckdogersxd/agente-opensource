import assert from "node:assert/strict"
import { test } from "node:test"
import { limparAmbiente, nomeDeSegredo, pareceSegredo } from "../../.opencode/lib/segredos.ts"

test("nomeDeSegredo reconhece as variáveis de chave do projeto e as comuns", () => {
  for (const n of [
    "NVIDIA_API_KEY",
    "OPENCODE_API_KEY",
    "KAGGLE_LLM_API_KEY",
    "GITHUB_TOKEN",
    "GH_TOKEN",
    "AWS_SECRET_ACCESS_KEY",
    "AWS_SESSION_TOKEN",
    "DB_PASSWORD",
    "KAGGLE_KEY",
    "minha_api_key",
  ])
    assert.ok(nomeDeSegredo(n), n)
  for (const n of ["PATH", "HOME", "OPENCODE_MODEL", "KAGGLE_LLM_BASE_URL", "TOKENIZERS_PARALLELISM", "KEYBOARD"])
    assert.equal(nomeDeSegredo(n), false, n)
})

test("limparAmbiente apaga as chaves e devolve quais tirou, sem mexer no resto", () => {
  const env: Record<string, string | undefined> = { PATH: "/bin", NVIDIA_API_KEY: "x", GH_TOKEN: "y", OPENCODE_MODEL: "m" }
  assert.deepEqual(limparAmbiente(env).sort(), ["GH_TOKEN", "NVIDIA_API_KEY"])
  assert.deepEqual(env, { PATH: "/bin", OPENCODE_MODEL: "m" })
  assert.deepEqual(limparAmbiente(env), [])
})

test("pareceSegredo continua reconhecendo os formatos (movido da memória)", () => {
  assert.ok(pareceSegredo("nvapi-" + "B".repeat(30)))
  assert.equal(pareceSegredo("Account authentication is unavailable"), false)
})
