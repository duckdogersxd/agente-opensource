# agente-opensource

[![CI](https://github.com/duckdogersxd/agente-opensource/actions/workflows/ci.yml/badge.svg)](https://github.com/duckdogersxd/agente-opensource/actions/workflows/ci.yml)
[![Licença: MIT](https://img.shields.io/badge/licen%C3%A7a-MIT-blue.svg)](LICENSE)
[![OpenCode 2](https://img.shields.io/badge/OpenCode-2.5-black)](https://opencode.ai)

*[Read in English](README.en.md)*

Um agente de código no terminal, no estilo Claude Code, Codex e Kiro, montado só com peças abertas e
gratuitas:

- **Agente:** [OpenCode 2](https://github.com/anomalyco/opencode) (MIT).
- **Modelos:** modelos abertos em provedores com **chave gratuita** (NVIDIA, OpenRouter, OpenCode Zen,
  Cerebras, Google, Z.AI e Groq), escolhidos por **camada de tarefa** a partir de um benchmark próprio.
- **Servidor próprio (opcional):** llama.cpp + Qwen3.6-35B-A3B num notebook do **Kaggle** (2× T4,
  grátis), privado, para buscas e código que não pode sair da sua conta.

```
Sua máquina                                     Kaggle (2× T4, cota semanal de GPU)
┌────────────────────────────────────┐          ┌──────────────────────────────────────┐
│ ./iniciar.sh → OpenCode 2          │          │ kaggle/servidor_llm.py               │
│  build/testador ─► Execução (API)  │          │  llama.cpp oficial (SHA-256)         │
│  plan/revisor   ─► Advisor  (API)  │  HTTPS + │  Qwen3.6-35B-A3B Q4 (22 GB)          │
│  rapido         ─► Rápido   (API)  │  chave   │  túnel Cloudflare / localhost.run    │
│  explore        ─► Kaggle ─────────┼─────────►│  desliga sozinho quando ocioso       │
└────────────────────────────────────┘          └──────────────────────────────────────┘
      chaves em ~/.config/agente-chaves/ (fora do repositório)
```

## Destaques

- **Um modelo por camada de tarefa**: Advisor (raciocínio difícil), Execução, Rápido, Auxiliar e
  Títulos. O agente delega sozinho os problemas difíceis ao subagente `raciocinio`.
- **Benchmark reproduzível** dos modelos gratuitos ([`bench/`](bench/)), em tarefas simples, complexas
  e difíceis com resposta verificável, cruzado com benchmarks públicos.
- **Segredos fora do alcance do agente**: as chaves ficam fora do repositório, e leitura, `grep` e
  terminal nessa pasta são negados.
- **Fluxo de engenharia embutido**: `AGENTS.md` enxuto, `/planejar` → aprovar → executar → `/revisar`,
  skills de TDD e de depuração, compaction ajustada para contextos de 64k.
- **Servidor no Kaggle sem surpresas**: respeita a cota semanal, gera chave nova a cada deploy e
  desliga após 20 min sem uso.

## Início rápido

Requisitos: Linux ou macOS, Node 18+, Python 3.10+ e `curl`.

```bash
git clone https://github.com/duckdogersxd/agente-opensource.git && cd agente-opensource
npm install -g @opencode/cli                     # OpenCode 2
mkdir -p ~/.config/agente-chaves && chmod 700 ~/.config/agente-chaves
cp .env.example ~/.config/agente-chaves/.env     # preencha ao menos uma chave (ex.: NVIDIA)
./scripts/verificar_chaves.sh                    # confere quais chaves estão preenchidas
./iniciar.sh                                     # mostra os modelos escolhidos e abre o OpenCode
```

Onde gerar cada chave, limites dos planos gratuitos e o porquê de cada modelo:
[docs/modelos.md](docs/modelos.md).

## Uso

```bash
./iniciar.sh                     # abre o OpenCode neste projeto
./iniciar.sh ~/outro-projeto     # em outro projeto (copie o opencode.jsonc para lá)
./iniciar.sh run "explique o iniciar.sh"   # uma tarefa sem abrir a interface
AGENTE_SO_MOSTRAR=1 ./iniciar.sh # só mostra quais modelos serão usados
```

Dentro do OpenCode:

| Comando | O que faz |
|---|---|
| `/planejar <tarefa>` | Cria um plano em `.opencode/plans/` e espera sua aprovação antes de editar |
| `/pensar <tarefa>` | Resolve a tarefa no modelo Advisor (mais forte, mais lento) |
| `/revisar [alvo]` | Revisa o diff atual procurando bugs e falhas de segurança, sem editar |
| `/testar <alvo>` | Escreve e roda testes com `pytest` |
| `/models` | Troca o modelo da sessão |

Servidor próprio no Kaggle (opcional), com a cota e os comandos: [docs/kaggle.md](docs/kaggle.md).

```bash
python3 kaggle_llm.py up        # sobe o servidor (até 4 h, limitado à cota; desliga após 20 min ocioso)
python3 kaggle_llm.py status    # estado e saúde da URL
```

## Camadas de modelo (com chave NVIDIA)

| Camada | Modelo | Usada por | Benchmark (simples / complexo / difícil) |
|---|---|---|---|
| Advisor | `step-5-preview` | `plan`, `revisor`, `raciocinio`, `/pensar` | 3/3 · 4/4 · 4/4 |
| Execução | `nemotron-3.5-super-vl-120b-a12b` | `build`, `testador` | 3/3 · 4/4 · 3/4 |
| Rápido | `nemotron-3.5-lightning-30b-a3b` | `rapido` | 3/3 · 3/4 · 2/4 |
| Auxiliar | Kaggle `qwen3.6-35b-a3b` ou o rápido | `explore` | 3/3 · 3/4 · 2/4 |
| Títulos | Groq `gpt-oss-20b` | títulos de sessão | — |

Para usar só modelos de pesos abertos no Advisor:
`OPENCODE_STRONG_MODEL=nvidia/nvidia/nemotron-3-ultra-550b-a55b` em `~/.config/agente-chaves/.env`.
Detalhes e resultados completos: [docs/modelos.md](docs/modelos.md) e [`bench/resultados/`](bench/resultados/).

## Estrutura

```
iniciar.sh               escolhe os modelos por camada e abre o OpenCode
opencode.jsonc           provedor kaggle, agentes, comandos, permissões, compaction
AGENTS.md                instruções para o agente (convenções, fluxo, segurança)
kaggle_llm.py            CLI local do servidor no Kaggle
kaggle/servidor_llm.py   script que roda no Kaggle (llama.cpp + túnel)
bench/                   benchmark dos modelos e medição de contexto
scripts/                 verificação de chaves e teste dos provedores
.opencode/               comandos, skills e o plugin experimental memoria (desligado)
docs/                    modelos, Kaggle, segurança, provedores, origem das skills
tests/                   testes (pytest), sem rede e sem chaves
```

## Segurança

As chaves nunca entram no repositório, e o agente não consegue lê-las. A CI e o pre-commit rodam o
`gitleaks`. Os planos gratuitos podem registrar seus prompts: para código confidencial, use o
servidor do Kaggle. Detalhes: [docs/seguranca.md](docs/seguranca.md). Para relatar uma
vulnerabilidade: [SECURITY.md](SECURITY.md).

## Limitações conhecidas

- Os limites e os modelos gratuitos mudam com frequência: confira com `opencode models` e rode o benchmark de novo.
- Não há troca automática de provedor durante a sessão; se um falhar, use `/models`.
- O túnel rápido da Cloudflare às vezes recusa IPs do Kaggle (erro 429): o servidor tenta 4 vezes e depois usa o localhost.run.
- A URL do túnel muda a cada `up` (o `.env.kaggle` é atualizado sozinho; reabra o `./iniciar.sh`).
- T4 não tem bf16, e um prompt longo (30 mil tokens ou mais) leva dezenas de segundos até o primeiro token.
- O OpenCode 2 não roda servidores de linguagem (LSP).
- O plugin `memoria` é experimental e não está ligado ([README do plugin](.opencode/plugins/memoria/README.md)).

## Contribuindo

Veja [CONTRIBUTING.md](CONTRIBUTING.md). Em resumo: `make venv && make check`, commits no padrão
Conventional Commits e atualização do [CHANGELOG.md](CHANGELOG.md).

## Créditos e licença

[MIT](LICENSE). Inclui skills do [mattpocock/skills](https://github.com/mattpocock/skills) (MIT) e
regras adaptadas do [Ponytail](https://github.com/DietrichGebert/ponytail) (MIT); veja
[docs/skills-origem.md](docs/skills-origem.md). O servidor do Kaggle segue os
[termos do Kaggle](https://www.kaggle.com/terms): uso pessoal e não comercial.
