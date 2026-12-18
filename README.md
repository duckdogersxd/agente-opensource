# agente-opensource

[![CI](https://github.com/duckdogersxd/agente-opensource/actions/workflows/ci.yml/badge.svg)](https://github.com/duckdogersxd/agente-opensource/actions/workflows/ci.yml)
[![Licença: MIT](https://img.shields.io/badge/licen%C3%A7a-MIT-blue.svg)](LICENSE)
[![OpenCode 2](https://img.shields.io/badge/OpenCode-2.6-black)](https://opencode.ai)

*[Read in English](README.en.md)*

Um **assistente de programação no terminal**, no estilo do Claude Code e do Codex, feito só com peças
abertas e **gratuitas**. Você escreve em português o que quer ("crie uma página de contato", "por que
esse teste falha?") e ele lê, escreve, roda e testa o código na pasta do seu projeto.

- **Programa:** [OpenCode 2](https://github.com/anomalyco/opencode) (MIT), já configurado.
- **Modelos:** os melhores modelos abertos dos planos gratuitos (OpenCode Zen, NVIDIA, Kilo, Google,
  Groq…), escolhidos por tipo de tarefa a partir de testes próprios.
- **Seguro por padrão:** as chaves ficam fora do alcance do agente, e os comandos dele só conseguem
  mexer na pasta do projeto.

## Começar

**No Windows:** siga o **[guia passo a passo](docs/instalacao-windows.md)**, feito para quem nunca
usou terminal (uns 30 minutos, uma vez só).

**No Ubuntu/Linux** (ou no Ubuntu do WSL), cole no terminal:

```bash
git clone https://github.com/duckdogersxd/agente-opensource.git ~/agente-opensource && ~/agente-opensource/instalar.sh
```

O instalador baixa o OpenCode (conferindo se o arquivo é o original), cria o comando `agente` e abre
o passo a passo das contas gratuitas. No macOS, instale antes o OpenCode
(`npm install -g @opencode/cli@2.6.4`) e rode `python3 scripts/instalar.py`.

## Uso no dia a dia

```bash
cd ~/projetos/meu-projeto   # entre na pasta do projeto
agente                      # abre o assistente aqui
```

| Comando | O que faz |
|---|---|
| `agente` | Abre o assistente na pasta atual |
| `agente configurar` | Cria as contas gratuitas e guarda (ou troca) as chaves, com teste no fim |
| `agente run "explique o main.py"` | Uma tarefa rápida, sem abrir a interface |
| `agente init` | Cria um `AGENTS.md` com as regras do projeto para o assistente |
| `agente modelos` | Mostra qual modelo faz cada tipo de tarefa |
| `agente doctor` | Diagnóstico para quando algo der errado (não mostra as chaves) |
| `agente atualizar` | Baixa a versão mais nova deste projeto e do OpenCode |

Dentro do assistente:

| Digite | O que faz |
|---|---|
| `/models` | Troca o modelo (por exemplo, quando um chega no limite gratuito) |
| `/undo` e `/redo` | Desfaz e refaz a última resposta, inclusive os arquivos que ela mudou |
| `/planejar <tarefa>` | Monta um plano com critérios de aceite e espera seu "ok" antes de mexer |
| `/executar-plano` e `/entregar` | Executa o plano aprovado, confere cada critério e propõe o commit |
| `/revisar` e `/testar` | Revisa o que mudou procurando bugs; escreve e roda testes |
| `/pensar <tarefa>` | Usa o modelo mais forte para um problema difícil |
| `/uso` | Pedidos, limites e erros de cada provedor |
| `/new`, `/sessions`, `/exit` | Nova conversa, conversas anteriores, sair |

O assistente também **lembra** de fatos entre conversas quando você pede ("lembre que…"; ele sempre
pede sua aprovação antes de guardar) e espera e tenta de novo sozinho quando um provedor gratuito
limita o uso.

## Quando algo dá errado

| O que aparece | O que fazer |
|---|---|
| `Free usage limit reached` ou `429` | A cota gratuita daquele modelo acabou por enquanto. `/models` → `kilo/kilo-auto/free` ou um `nvidia/…` |
| `Nenhuma chave de provedor` | `agente configurar` |
| Chave recusada (`401`, `Invalid credential`) | Gere outra no site do serviço e troque com `agente configurar` |
| `Read-only file system` | Proteção: o agente só grava na pasta do projeto. Abra-o na pasta certa (ou libere outra com `AGENTE_GRAVAVEL=/caminho`) |
| "Modelo fora do catálogo" ao abrir | O serviço renomeou um modelo gratuito: `agente atualizar` |
| Qualquer outra coisa | `agente doctor` (o relatório não mostra chaves e dá para compartilhar) |

## Para saber mais

- [Modelos e provedores](docs/modelos.md): limites dos planos gratuitos, qual modelo faz o quê e por quê, resultados dos testes.
- [Segurança](docs/seguranca.md): o que o projeto protege e o que fica com você.
- [Contexto e resumos](docs/contexto.md): como a conversa é resumida quando fica longa.
- [Problemas com provedores](docs/provedores.md).

**Cuidados:** os planos gratuitos podem guardar o que você envia; não use com código ou dados
confidenciais. O agente pode errar: peça para explicar e testar antes de usar algo importante.

## Para desenvolvedores

```bash
make venv && make check     # lint + testes (o mesmo que a CI)
make resiliencia            # o OpenCode real contra um provedor falso: 429 e compactação (~2 min)
make catalogo               # modelos gratuitos do catálogo, marcando os novos
make acompanhar             # ao vivo: contexto, resumos e trocas de modelo de uma sessão
```

```
instalar.sh            instalação (apt + scripts/instalar.py + agente configurar)
iniciar.sh             escolhe um modelo por camada de tarefa e abre o OpenCode
opencode.jsonc         agentes, comandos, permissões, policies e compactação
AGENTS.md              instruções para o agente (convenções, fluxo, segurança)
scripts/               comando agente, instalador, configurar, diagnóstico, catálogo, memórias, mapa
.opencode/             comandos, skills e plugins (memoria, uso, retry-429, ambiente-seguro, verificar-edicao)
bench/                 teste de resiliência com um provedor falso (roda na CI)
docs/                  guia do Windows, modelos, segurança, contexto, provedores, origem das skills
tests/                 pytest e node --test, sem rede e sem chaves
```

Limitações conhecidas: não há troca automática de provedor no meio da conversa (use `/models`); o
OpenCode não tem LSP (no lugar, o plugin `verificar-edicao` roda `ruff`/`shellcheck` depois de cada
edição); o isolamento do terminal precisa do `bwrap` (Linux e WSL; no macOS não existe).

Veja [CONTRIBUTING.md](CONTRIBUTING.md): `make check`, commits no padrão Conventional Commits e o
[CHANGELOG.md](CHANGELOG.md).

## Créditos e licença

[MIT](LICENSE). Inclui skills do [mattpocock/skills](https://github.com/mattpocock/skills) (MIT) e
regras adaptadas do [Ponytail](https://github.com/DietrichGebert/ponytail) (MIT); veja
[docs/skills-origem.md](docs/skills-origem.md).
