# Origem do código e das ideias de terceiros

| Skill | Origem | Licença |
|---|---|---|
| `tdd`, `diagnosing-bugs`, `grilling`, `handoff` | [mattpocock/skills](https://github.com/mattpocock/skills), commit `dc4eb4d` (13/12/2026) | MIT (`docs/LICENSE-mattpocock-skills`) |

Copiadas sem alteração (exceto a pasta `agents/`, específica do Codex). Revisadas antes de instalar:
só instruções em texto; `diagnosing-bugs/scripts/hitl-loop.template.sh` é um modelo de script
interativo que o agente só usa quando precisa da sua ajuda para reproduzir um bug.

As regras do Ponytail ([DietrichGebert/ponytail](https://github.com/DietrichGebert/ponytail), MIT)
foram adaptadas (traduzidas e resumidas) na seção "Boas práticas de código" do `AGENTS.md`, sem o
plugin. A licença original está em `docs/LICENSE-ponytail`.

Para atualizar: compare com o repositório de origem e revise as mudanças antes de copiar.

## Dependências (não incluídas no repositório)

O projeto usa, sem copiar código: [OpenCode](https://github.com/anomalyco/opencode) (MIT),
[llama.cpp](https://github.com/ggml-org/llama.cpp) (MIT) e
[cloudflared](https://github.com/cloudflare/cloudflared) (Apache-2.0), baixados das releases oficiais
no Kaggle, e o [CLI do Kaggle](https://github.com/Kaggle/kaggle-cli) (Apache-2.0).

## Ideias aproveitadas

- [abdullahhsamir/kagllm](https://github.com/abdullahhsamir/kagllm) (MIT): servir GGUF com llama.cpp
  num notebook do Kaggle e configurar agentes automaticamente.
- [safioeddine/local-ai-hosting](https://github.com/safioeddine/local-ai-hosting): ligar o llama.cpp
  direto à `libcuda` do Kaggle, compilar com `-j2` e as opções do túnel da Cloudflare.
