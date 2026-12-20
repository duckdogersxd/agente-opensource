# agente-opensource

[![CI](https://github.com/duckdogersxd/agente-opensource/actions/workflows/ci.yml/badge.svg)](https://github.com/duckdogersxd/agente-opensource/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

*[Leia em português](README.md) — the detailed documentation in `docs/` is in Portuguese.*

A terminal coding agent in the spirit of Claude Code, Codex and Kiro, built only from open and free
parts:

- **Agent:** [OpenCode 2](https://github.com/anomalyco/opencode) (MIT).
- **Models:** open-weight models on providers with a **free API key** (NVIDIA, OpenRouter, OpenCode Zen,
  Cerebras, Google, Z.AI and Groq), picked per **task layer** from our own benchmark.
- **Your own server (optional):** llama.cpp + Qwen3.6-35B-A3B on a free **Kaggle** notebook (2× T4),
  private, for code search and code that must not leave your account.

## Highlights

- **One model per task layer**: Advisor (hard reasoning), Execution, Fast, Auxiliary and Titles. The
  main agent delegates hard problems to the `raciocinio` (reasoning) subagent on its own.
- **Reproducible benchmark** of the free models ([`bench/`](bench/)) on simple, complex and hard tasks
  with checkable answers, cross-checked with public benchmarks, plus an agent-task benchmark
  (`bench/benchmark_agente.py`: fix a bug, implement with tests, multi-file rename, large file).
- **Secrets out of the agent's reach**: API keys live outside the repository, and reading, `grep` and
  shell access to that folder are denied.
- **Engineering workflow built in**: a short `AGENTS.md`, `/planejar` (plan) → approve →
  `/executar-plano` (run the plan, checking each step) → `/revisar` (review) → `/entregar` (verify,
  review and propose the commit), TDD and debugging skills, compaction tuned for 64k contexts.
- **Memory and usage you can see**: facts saved across sessions (each save needs your approval), `/uso`
  showing requests, 429 errors, tokens, cache and each provider's remaining limit, and a repository
  map (`.opencode/skills/mapa-repo/scripts/mapa_repo.py`) to make up for the missing LSP.
- **Kaggle server without surprises**: respects the weekly GPU quota, creates a new key per deploy and
  shuts down after 20 idle minutes.

## Quick start

`make install` adds an `agente` command (`agente init`, `agente`, `agente run "..."`, `agente doctor`) that
runs this configuration in any project without copying files.

Requirements: Linux or macOS, Node 18+, Python 3.10+ and `curl`.

```bash
git clone https://github.com/duckdogersxd/agente-opensource.git && cd agente-opensource
npm install -g @opencode/cli                     # OpenCode 2
mkdir -p ~/.config/agente-chaves && chmod 700 ~/.config/agente-chaves
cp .env.example ~/.config/agente-chaves/.env     # fill in at least one key (e.g. NVIDIA)
./scripts/verificar_chaves.sh                    # shows which keys are filled in
./iniciar.sh                                     # prints the chosen models and opens OpenCode
```

Optional Kaggle server: `python3 kaggle_llm.py up` (see [docs/kaggle.md](docs/kaggle.md)).

## Model layers (with OpenCode Zen and NVIDIA keys)

| Layer | Model | Used by | Benchmark (simple / complex / hard) |
|---|---|---|---|
| Advisor | Zen `deepseek-v4.1-flash-free` | `plan`, `planejador`, `revisor`, `raciocinio`, `/pensar` | Intelligence Index 41 (public) |
| Execution | Zen `deepseek-v4.1-flash-free` | `build`, `testador` | Intelligence Index 41 (public) |
| Fast | Cerebras `qwen-3.8-27b` | `rapido` | 3/3 · 3/4 · 4/4, ~950 tok/s |
| Auxiliary | Kaggle `qwen3.6-35b-a3b` or the fast model | `explore` | 3/3 · 3/4 · 2/4 |
| Titles | Groq `gpt-oss-20b` | session titles | — |
| Summaries | same as Execution (Zen `deepseek-v4.1-flash-free`) | conversation compaction | summarizes 140k tokens in 7.5 s (NVIDIA: 23 s) |

Without a Zen key, NVIDIA takes over (Super-VL for execution, Step-5 as advisor). Zen free models
change often and only work inside OpenCode.

Inside OpenCode, `/undo` and `/redo` revert the last response's file edits, `/compact` summarizes the
conversation, and `/models` switches models when a free provider runs out. Edited files are formatted
(ruff) and HTTP 429 responses are retried with backoff (`.opencode/plugins/retry-429`).

## Security

Keys never enter the repository and the agent cannot read them; CI and pre-commit run `gitleaks`.
Free tiers may log your prompts: use the Kaggle server for confidential code (in private mode the agent's
terminal also runs without network through `bwrap`, and `webfetch`/`websearch` are blocked). On Linux with
`bwrap`, the agent's terminal can only write to the project, `/tmp` and package caches, and cannot see
credential folders (`AGENTE_SEM_ISOLAMENTO=1` turns this off). To report a
vulnerability, see [SECURITY.md](SECURITY.md).

## Contributing and license

See [CONTRIBUTING.md](CONTRIBUTING.md) (`make venv && make check`, Conventional Commits).
[MIT](LICENSE). Includes skills from [mattpocock/skills](https://github.com/mattpocock/skills) (MIT) and
rules adapted from [Ponytail](https://github.com/DietrichGebert/ponytail) (MIT). The Kaggle server
follows the [Kaggle terms](https://www.kaggle.com/terms): personal, non-commercial use.
