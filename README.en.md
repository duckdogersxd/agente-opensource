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
  with checkable answers, cross-checked with public benchmarks.
- **Secrets out of the agent's reach**: API keys live outside the repository, and reading, `grep` and
  shell access to that folder are denied.
- **Engineering workflow built in**: a short `AGENTS.md`, `/planejar` (plan) → approve → execute →
  `/revisar` (review), TDD and debugging skills, compaction tuned for 64k contexts.
- **Kaggle server without surprises**: respects the weekly GPU quota, creates a new key per deploy and
  shuts down after 20 idle minutes.

## Quick start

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

## Model layers (with an NVIDIA key)

| Layer | Model | Used by | Benchmark (simple / complex / hard) |
|---|---|---|---|
| Advisor | `step-5-preview` | `plan`, `revisor`, `raciocinio`, `/pensar` | 3/3 · 4/4 · 4/4 |
| Execution | `nemotron-3.5-super-vl-120b-a12b` | `build`, `testador` | 3/3 · 4/4 · 3/4 |
| Fast | `nemotron-3.5-lightning-30b-a3b` | `rapido` | 3/3 · 3/4 · 2/4 |
| Auxiliary | Kaggle `qwen3.6-35b-a3b` or the fast model | `explore` | 3/3 · 3/4 · 2/4 |
| Titles | Groq `gpt-oss-20b` | session titles | — |

To keep the Advisor open-weight only, set
`OPENCODE_STRONG_MODEL=nvidia/nvidia/nemotron-3-ultra-550b-a55b` in `~/.config/agente-chaves/.env`.

## Security

Keys never enter the repository and the agent cannot read them; CI and pre-commit run `gitleaks`.
Free tiers may log your prompts: use the Kaggle server for confidential code. To report a
vulnerability, see [SECURITY.md](SECURITY.md).

## Contributing and license

See [CONTRIBUTING.md](CONTRIBUTING.md) (`make venv && make check`, Conventional Commits).
[MIT](LICENSE). Includes skills from [mattpocock/skills](https://github.com/mattpocock/skills) (MIT) and
rules adapted from [Ponytail](https://github.com/DietrichGebert/ponytail) (MIT). The Kaggle server
follows the [Kaggle terms](https://www.kaggle.com/terms): personal, non-commercial use.
