# Changelog

Todas as mudanças relevantes deste projeto ficam registradas aqui.
O formato segue o [Keep a Changelog](https://keepachangelog.com/pt-BR/1.1.0/) e o projeto usa
[Versionamento Semântico](https://semver.org/lang/pt-BR/).

## [Não lançado]

## [1.0.0] - 2026-12-18

Primeira versão pensada para quem não programa: instalação com um comando, contas criadas com um
assistente e um guia passo a passo para Windows. O detalhe de cada mudança está no histórico do git
(PRs #8 a #33).

### Adicionado

- `instalar.sh`: instala pelo apt o que falta (git, python3, bubblewrap), baixa o OpenCode 2.6.4
  oficial conferindo o SHA-256 (sem precisar de Node), cria o comando `agente` e a pasta de chaves.
- `agente configurar`: explica cada conta gratuita (OpenCode Zen, NVIDIA, Kilo, Google, Groq), recebe
  a chave sem mostrá-la, grava em `~/.config/agente-chaves/.env` (600) e testa cada uma pelo OpenCode;
  cota esgotada aparece como "chave aceita, cota no fim", não como erro.
- `agente atualizar` (projeto e OpenCode) e `docs/instalacao-windows.md` (WSL, contas, primeiro uso,
  problemas comuns).
- Terminal do agente isolado pelo `bwrap`: só grava no projeto, em `/tmp` e nos caches, e não vê as
  pastas de credenciais.
- Modelos por camada de tarefa (Zen DeepSeek V4.1 Flash; reservas NVIDIA e Kilo), escolhidos por
  testes reais de agente; `make catalogo` e um aviso na abertura quando o catálogo gratuito muda.
- Fluxo `/planejar` → `/executar-plano` → `/entregar` com critérios de aceite; memória entre sessões
  com aprovação; `/uso` com limites e orçamento; lint devolvido ao modelo depois de cada edição.
- Resumo da conversa que não trava (90 s sem dados ou 6 min por resposta) e teste de resiliência no
  OpenCode real na CI.

### Removido

- Servidor próprio no Kaggle e o modo privado sem rede (pouco usados e difíceis de configurar).
- Ferramentas de benchmark, comparador de modelos (`agente comparar`), simulador de compactação,
  medidor de contexto, `make uso-csv`, `testar_provedores.py` e `verificar_chaves.sh`. Os resultados
  que guiaram as escolhas ficam em `docs/modelos.md`.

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
