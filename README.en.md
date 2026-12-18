# agente-opensource

*[Leia em português](README.md)*

A **terminal coding assistant**, in the style of Claude Code and Codex, built only from open and
**free** pieces. You describe what you want and it reads, writes, runs and tests code in your
project folder.

- **Program:** [OpenCode 2](https://github.com/anomalyco/opencode) (MIT), preconfigured.
- **Models:** the best open models on free tiers (OpenCode Zen, NVIDIA, Kilo, Google, Groq…), picked
  per kind of task from our own tests.
- **Safe by default:** keys stay out of the agent's reach, and its shell commands can only write to
  the project folder (Linux/WSL, via `bwrap`).

## Install

**Windows:** follow the [step-by-step guide](docs/instalacao-windows.md) (Portuguese; it sets up the
Ubuntu that runs inside Windows, WSL).

**Ubuntu/Linux** (or Ubuntu on WSL):

```bash
git clone https://github.com/duckdogersxd/agente-opensource.git ~/agente-opensource && ~/agente-opensource/instalar.sh
```

The installer downloads OpenCode (checking its SHA-256), creates the `agente` command and walks you
through the free accounts (`agente configurar`).

## Use

```bash
cd ~/projects/my-project
agente                 # opens the assistant here
agente configurar      # create the free accounts and store the keys
agente doctor          # diagnostics without secrets
agente atualizar       # update this project and OpenCode
```

Inside the assistant: `/models` switches model (e.g. when a free quota runs out), `/undo` reverts the
last answer including file changes, `/planejar` plans before editing, `/exit` quits.

Free tiers may log your prompts: don't use them with confidential code. Developers: `make venv && make check`;
see [CONTRIBUTING.md](CONTRIBUTING.md).

## License

[MIT](LICENSE). Includes skills from [mattpocock/skills](https://github.com/mattpocock/skills) (MIT) and
rules adapted from [Ponytail](https://github.com/DietrichGebert/ponytail) (MIT); see
[docs/skills-origem.md](docs/skills-origem.md).
