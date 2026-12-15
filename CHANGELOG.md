# Changelog

Todas as mudanças relevantes deste projeto ficam registradas aqui.
O formato segue o [Keep a Changelog](https://keepachangelog.com/pt-BR/1.1.0/) e o projeto usa
[Versionamento Semântico](https://semver.org/lang/pt-BR/).

## [Não lançado]

## [0.1.0] - 2026-12-15

### Adicionado

- `iniciar.sh`: abre o OpenCode 2 escolhendo um modelo por camada (Advisor, Execução, Rápido,
  Auxiliar, Títulos) a partir das chaves gratuitas configuradas.
- `opencode.jsonc`: provedor `kaggle`, subagentes `explore`, `raciocinio`, `rapido`, `revisor` e
  `testador`, comando `/pensar`, compaction e permissões que bloqueiam segredos.
- `kaggle_llm.py` e `kaggle/servidor_llm.py`: servidor llama.cpp próprio no Kaggle (2× T4), com
  túnel, chave por deploy, desligamento por ociosidade e respeito à cota semanal de GPU.
- `bench/`: benchmark dos modelos gratuitos em três níveis e medição de tokens por passo.
- `scripts/`: verificação de chaves e teste dos provedores sem expor valores.
- Skills (`tdd`, `diagnosing-bugs`, `grilling`, `handoff`) e comandos `/planejar`, `/revisar`, `/testar`.
- Plugin experimental `memoria` (desligado).
- Testes com pytest, lint com ruff e shellcheck, pre-commit com gitleaks e CI no GitHub Actions.

### Corrigido

- Seis IDs de modelo inexistentes no `iniciar.sh` e o Groq como modelo de execução (o plano
  gratuito, de 8 mil tokens/min, não comporta um passo do agente).
- Leitura da cota de GPU do Kaggle com valores no formato `"1601.269887.0s"`.

[Não lançado]: https://github.com/duckdogersxd/agente-opensource/compare/v0.1.0...HEAD
[0.1.0]: https://github.com/duckdogersxd/agente-opensource/releases/tag/v0.1.0
