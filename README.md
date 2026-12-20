# agente-opensource

[![CI](https://github.com/duckdogersxd/agente-opensource/actions/workflows/ci.yml/badge.svg)](https://github.com/duckdogersxd/agente-opensource/actions/workflows/ci.yml)
[![Licença: MIT](https://img.shields.io/badge/licen%C3%A7a-MIT-blue.svg)](LICENSE)
[![OpenCode 2](https://img.shields.io/badge/OpenCode-2.6-black)](https://opencode.ai)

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
  e difíceis com resposta verificável, cruzado com benchmarks públicos, e um benchmark de tarefas de
  agente (corrigir bug, implementar com testes, renomear em vários arquivos, arquivo grande).
- **Segredos fora do alcance do agente**: as chaves ficam fora do repositório, e leitura, `grep` e
  terminal nessa pasta são negados.
- **Terminal isolado pelo kernel** (Linux, `bwrap`, ou o Landlock dentro de contêineres): os comandos do
  agente só gravam no projeto, em `/tmp` e nos caches de pacotes, e não enxergam as pastas de credenciais.
- **Proteções para modelos gratuitos**: o modelo é avisado quando repete a mesma ferramenta em laço
  (plugin `repeticao`) e, com o contexto acima de 40%, as saídas grandes de ferramentas antigas são
  cortadas no pedido (plugin `poda`), adiando o resumo da conversa.
- **Fluxo de engenharia embutido**: `AGENTS.md` enxuto, `/planejar` → aprovar → `/executar-plano` →
  `/revisar` → `/entregar`, skills de TDD e de depuração, compaction ajustada para contextos de 64k.
- **Memória e uso visíveis**: fatos salvos entre sessões (com aprovação) e `/uso` mostrando requisições,
  erros 429, tokens, cache e o limite restante de cada provedor.
- **Servidor no Kaggle sem surpresas**: respeita a cota semanal, gera chave nova a cada deploy e
  desliga após 20 min sem uso.

## Início rápido

Requisitos: Linux ou macOS, Node 18+, Python 3.10+, `git` e `curl` (e, no Linux, o `bwrap`, pacote
`bubblewrap`, para isolar o terminal do agente).

```bash
git clone https://github.com/duckdogersxd/agente-opensource.git && cd agente-opensource
npm install -g @opencode/cli     # OpenCode 2
make install                     # comando `agente`, pasta de chaves e .env para preencher
```

Preencha ao menos uma chave em `~/.config/agente-chaves/.env` (ex.: NVIDIA ou OpenCode Zen) e confira
com `agente modelos`. O `make install` confere as dependências, nunca lê os valores das chaves e pode
rodar de novo sem estragar nada; `make uninstall` tira o comando.

Onde gerar cada chave, limites dos planos gratuitos e o porquê de cada modelo:
[docs/modelos.md](docs/modelos.md).

## Uso

```bash
cd ~/meu-projeto
agente init                      # cria um AGENTS.md inicial (detecta make/npm/pytest/cargo/go)
agente                           # abre o OpenCode aqui, com a configuração deste repositório
agente run "explique o main.py"  # uma tarefa sem abrir a interface (outra pasta: agente run -C pasta "...")
agente modelos                   # só mostra quais modelos serão usados
make atualizar-opencode          # instala a versão do OpenCode testada aqui (copia o banco antes)
make catalogo                    # modelos gratuitos do catálogo, marcando os novos e os das camadas
agente doctor                    # diagnóstico de chaves, provedores e erros, sem segredos
agente comparar "adicione --json ao relatório" \
  --modelos opencode/deepseek-v4.1-flash-free,cerebras/qwen-3.8-27b --verificar "make check"
```

O `agente comparar` roda a mesma tarefa em vários modelos ao mesmo tempo, cada um num git worktree e
numa branch próprios (a partir do HEAD), roda a verificação em cada um e mostra uma tabela com o
resultado, o tempo, os passos, os tokens e o tamanho do diff. Você escolhe e faz `git merge` da branch
vencedora; `bench/comparar.py --limpar <rodada>` apaga o resto.

A configuração, os plugins, os comandos e as skills vêm deste repositório: nada é copiado para o
projeto (nessa sessão, a pasta `.opencode` daqui ocupa o lugar da global, `~/.config/opencode`). Sem
instalar, o equivalente é `AGENTE_PROJETO=~/meu-projeto ./iniciar.sh`.

Dentro do OpenCode:

| Comando | O que faz |
|---|---|
| `/planejar <tarefa>` | Cria a spec (objetivo e critérios de aceite verificáveis) e as tarefas em `.opencode/plans/<tarefa>/` e espera sua aprovação antes de editar |
| `/pensar <tarefa>` | Resolve a tarefa no modelo Advisor (mais forte, mais lento) |
| `/revisar [alvo]` | Revisa o diff atual procurando bugs e falhas de segurança, sem editar |
| `/testar <alvo>` | Escreve e roda testes com `pytest` |
| `/executar-plano [plano]` | Executa as tarefas de um plano aprovado, rodando `make check` a cada uma (até 3 tentativas; para em dúvida; nunca faz commit), e no fim confere cada critério de aceite |
| `/entregar` | Verifica, chama o revisor, confere o plano, resume o diff e propõe commit, PR e o arquivamento do plano; só faz commit com o seu "sim" |
| `/uso [horas]` | Alertas (orçamento, limite do provedor no fim, novas tentativas em sequência), requisições, erros 429/5xx, latência, tokens, cache e limite restante por provedor (registro local). Com `AGENTE_ORCAMENTO=opencode=5M,...` no `.env` das chaves, mostra o orçamento do dia e o agente avisa quando estourar; `make uso-csv` exporta tudo em CSV |
| `/models` | Troca o modelo da sessão (por exemplo, quando um provedor gratuito esgota). No `agente run` a troca é sozinha: veja "Modelos de reserva" abaixo |
| `/undo` e `/redo` | Desfaz e refaz a última resposta, inclusive os arquivos que ela mudou, também pelo terminal. O OpenCode 2.6.4 tira um snapshot do projeto a cada passo, sempre (não há opção para ligar ou desligar) |
| `/compact` | Resume a conversa agora, para liberar contexto |

O agente formata os arquivos que edita (ruff para Python) e espera e tenta de novo quando um provedor
responde 429 (plugin `.opencode/plugins/retry-429`).

**Modelos de reserva no `agente run`.** Quando a cota do modelo acaba (ou o provedor responde 429,
recusa a chave ou cai) e as novas tentativas não resolvem, o `agente run` continua **a mesma sessão** no
modelo de execução do próximo provedor com chave, na ordem da escolha automática (o Groq fica de fora:
o limite gratuito dele não comporta um passo). O que já foi feito continua lá, e o novo modelo recebe o
pedido original mais "continue de onde parou". A lista aparece ao abrir (`Reservas:`);
`AGENTE_RESERVAS="provedor/modelo ..."` define outra e `AGENTE_SEM_RESERVA=1` desliga. No modo privado
não há reservas, porque a conversa não sai do Kaggle. Na interface, a troca continua manual (`/models`):
o OpenCode 2 não deixa um plugin trocar de provedor no meio da sessão.

**Memória entre sessões** (plugin `.opencode/plugins/memoria`): peça "lembre que…" e o agente usa
`memoria_salvar`, que **sempre pede sua aprovação**. As 8 memórias mais recentes entram no contexto de
cada sessão; o resto é buscado com `memoria_buscar`, e `memoria_esquecer` apaga. Textos que parecem
chave, token ou senha são recusados. O escopo padrão é o projeto; `global` vale em todos. Uma memória
quase igual a outra é recusada (o agente atualiza a antiga com `substitui`), fatos temporários podem ter
validade (`validade_dias`; vencidas somem sozinhas) e as antigas aparecem com a idade ("há 3 meses").
Para ver ou exportar tudo o que o agente lembra: `make memorias` (Markdown).

**Acompanhar ao vivo** (`make acompanhar`, num segundo terminal): cada passo do agente com o modelo, o
contexto em relação ao limite e o cache, e os momentos em que o resumo da conversa entra, o modelo muda,
o cache se perde ou um limite estoura. O fluxo completo está em [docs/contexto.md](docs/contexto.md).

**Mapa do repositório** (skill `mapa-repo`): `python3 .opencode/skills/mapa-repo/scripts/mapa_repo.py [pasta] [--filtro palavra]`
lista arquivos e símbolos com a linha, para o agente se orientar sem LSP.

**Skills em outros agentes** (`agente skills exportar`): cria links das skills deste repositório
(`tdd`, `diagnosing-bugs`, `grilling`, `handoff`, `mapa-repo`) em `~/.claude/skills` (Claude Code) e
`~/.agents/skills`; `--para claude` ou `--para agents` escolhe uma pasta só. Por serem links, o
`agente atualizar` já as atualiza. `agente skills` mostra onde estão e `agente skills remover` apaga
só os links deste repositório; uma skill sua de mesmo nome nunca é tocada. O OpenCode também lê essas
pastas e, com a mesma skill no projeto e nelas, mostra uma só (testado no 2.6.4).

Servidor próprio no Kaggle (opcional), com a cota e os comandos: [docs/kaggle.md](docs/kaggle.md).

```bash
python3 kaggle_llm.py up        # sobe o servidor (até 4 h, limitado à cota; desliga após 20 min ocioso)
python3 kaggle_llm.py status    # estado e saúde da URL
```

## Camadas de modelo (com chaves do OpenCode Zen e da NVIDIA)

| Camada | Modelo | Usada por | Por quê |
|---|---|---|---|
| Advisor | Zen `deepseek-v4.1-flash-free` | `plan`, `planejador`, `revisor`, `raciocinio`, `/pensar` | Intelligence Index 41, Terminal-Bench 4.1 53%, ~240 tok/s, pesos abertos (MIT); acertou as armadilhas do nosso benchmark |
| Execução | Zen `deepseek-v4.1-flash-free` | `build`, `testador` | idem; 65% de reaproveitamento de cache num trabalho real |
| Rápido | Cerebras `qwen-3.8-27b` | `rapido` | 3/3 · 3/4 · 4/4 no benchmark, ~950 tok/s, ~216 milhões de tokens/dia grátis (contas antigas; contas novas ganham só crédito de teste) |
| Auxiliar | Kaggle `qwen3.6-35b-a3b` ou o rápido | `explore` | privado, não gasta cota de API |
| Títulos | Cerebras `qwen-3.8-27b` (sem Cerebras: Groq `gpt-oss-20b`) | títulos de sessão | rápido e com folga: o Groq gratuito tem só 100 pedidos/dia |
| Resumos | o mesmo da Execução (Zen `deepseek-v4.1-flash-free`) | compactação da conversa | resume 140 mil tokens em 7,5 s (NVIDIA: 23 s) e reaproveita o cache |

Sem chave do Zen, a NVIDIA assume: Super-VL na Execução e Step-5 no Advisor. Os modelos gratuitos do Zen
mudam com frequência e só funcionam dentro do OpenCode. Para um Advisor mais forte e bem mais lento,
use `OPENCODE_STRONG_MODEL=nvidia/moonshotai/kimi-k3.1-pro` em `~/.config/agente-chaves/.env`.
Detalhes e resultados completos: [docs/modelos.md](docs/modelos.md) e [`bench/resultados/`](bench/resultados/).

## Solução de problemas

**Primeiro passo para qualquer erro:** `make diagnostico` (ou `python3 scripts/diagnosticar.py`, com
`--sessao <id>` para uma sessão específica; os ids aparecem em `opencode session list`). O relatório junta ambiente, modelos, chaves (só os
nomes), situação dos provedores, erros recentes do log do OpenCode e retries por provedor, e aponta a
causa provável dos erros conhecidos. Chaves e a sua pasta pessoal saem redigidas, então dá para colar
numa issue (confira antes).

| Sintoma | O que fazer |
|---|---|
| `Account authentication is unavailable` (503, OpenCode Zen) | Instabilidade do serviço de contas do Zen, não da sua chave. O `retry-429` espera até ~4 min; se continuar, `/models` e troque para a Cerebras ou a NVIDIA. |
| `429` ou "rate limit" | O plugin `retry-429` espera e tenta de novo sozinho (até ~4 min). Se persistir, use `/models` e troque de provedor. |
| `FreeUsageLimitError` (OpenCode Zen) | A cota gratuita do Zen acabou por enquanto: `/models` e escolha um modelo da NVIDIA ou da Cerebras. |
| "Modelo fora do catálogo" ao abrir, ou "Model unavailable" | Os modelos gratuitos mudam: o `./iniciar.sh` confere os escolhidos no catálogo e diz qual sumiu. Veja os disponíveis com `opencode models --standalone`, defina a variável da camada no `.env` das chaves ou atualize o `iniciar.sh` (veja [CONTRIBUTING.md](CONTRIBUTING.md)). `AGENTE_SEM_VALIDAR=1` abre sem conferir. |
| Chave recusada (`401`) | `./scripts/verificar_chaves.sh` e `python3 scripts/testar_provedores.py`; problemas por provedor em [docs/provedores.md](docs/provedores.md). |
| Kaggle fora do ar ou URL nova | `python3 kaggle_llm.py status`; depois de cada `up`, reabra o `./iniciar.sh` (a URL do túnel muda). |
| `Read-only file system` num comando do agente | O terminal do agente só grava no projeto, em `/tmp` e nos caches. Libere a pasta com `AGENTE_GRAVAVEL=/caminho` ou abra com `AGENTE_SEM_ISOLAMENTO=1`. |
| O agente estragou arquivos | `/undo` na sessão desfaz a última mensagem e os arquivos que ela mudou, inclusive pelo terminal (testado no 2.6.4); `/redo` refaz. |
| Agente lento em contexto longo | `/compact` resume a conversa; no Kaggle (T4), prompts acima de ~30 mil tokens demoram. |

## Estrutura

```
iniciar.sh               escolhe os modelos por camada e abre o OpenCode
opencode.jsonc           provedor kaggle, agentes, comandos, permissões, compaction
AGENTS.md                instruções para o agente (convenções, fluxo, segurança)
kaggle_llm.py            CLI local do servidor no Kaggle
kaggle/servidor_llm.py   script que roda no Kaggle (llama.cpp + túnel)
bench/                   benchmarks (modelos e tarefas de agente) e medição de contexto
scripts/                 comando agente, instalador, chaves, provedores, diagnóstico e mapa do repositório
modelos/                 AGENTS.md inicial usado pelo agente init
.opencode/               comandos, skills e plugins (memoria, uso, retry-429, ambiente-seguro, verificar-edicao, repeticao, poda)
docs/                    modelos, contexto e resumos, Kaggle, segurança, provedores, origem das skills
tests/                   testes (pytest), sem rede e sem chaves
```

## Segurança

As chaves nunca entram no repositório, e o agente não consegue lê-las. A CI e o pre-commit rodam o
`gitleaks`. Os planos gratuitos podem registrar seus prompts: para código confidencial, use o
servidor do Kaggle: com `OPENCODE_MODEL=kaggle/...`, todas as camadas ficam nele (modo privado), e o
agente perde a rede: o terminal roda sem rede pelo `bwrap` e `webfetch`/`websearch` são bloqueados
(`AGENTE_REDE=1` libera; veja [docs/seguranca.md](docs/seguranca.md)).
Os comandos de terminal do agente não enxergam as chaves (plugin `ambiente-seguro`) e, no Linux com
`bwrap` (ou com o Landlock, dentro de contêineres), só gravam no projeto, em `/tmp` e nos caches (`AGENTE_SEM_ISOLAMENTO=1` desliga;
`AGENTE_GRAVAVEL=/pasta1:/pasta2` libera mais pastas). Detalhes:
[docs/seguranca.md](docs/seguranca.md). Para relatar uma
vulnerabilidade: [SECURITY.md](SECURITY.md).

## Limitações conhecidas

- Os limites e os modelos gratuitos mudam com frequência. O `./iniciar.sh` avisa quando um modelo escolhido sumiu do catálogo e, numa linha, quando entram ou saem modelos gratuitos (com o comando do benchmark de agente para avaliar os novos); `make catalogo` lista tudo.
- Na interface, não há troca automática de provedor durante a sessão; se um falhar, use `/models` (no `agente run`, a troca é sozinha).
- O túnel rápido da Cloudflare às vezes recusa IPs do Kaggle (erro 429): o servidor tenta 4 vezes e depois usa o localhost.run.
- A URL do túnel muda a cada `up` (o `.env.kaggle` é atualizado sozinho; reabra o `./iniciar.sh`).
- T4 não tem bf16, e um prompt longo (30 mil tokens ou mais) leva dezenas de segundos até o primeiro token.
- O agente não tem LSP (ir para a definição, achar referências). O OpenCode aceita `lsp` na configuração,
  mas não inicia o servidor (testado no 2.5.1 em 16/12/2026; o 2.6.4 também não traz ferramenta de LSP). No lugar, o plugin `verificar-edicao` roda `ruff`/`shellcheck`
  depois de cada edição e mostra os problemas ao modelo no mesmo passo, e o `.opencode/skills/mapa-repo/scripts/mapa_repo.py` lista os símbolos.
- O `/uso` só vê o que passa por este OpenCode, e o Zen não informa o limite restante nos cabeçalhos.

## Contribuindo

Veja [CONTRIBUTING.md](CONTRIBUTING.md). Em resumo: `make venv && make check`, commits no padrão
Conventional Commits e atualização do [CHANGELOG.md](CHANGELOG.md).

## Créditos e licença

[MIT](LICENSE). Inclui skills do [mattpocock/skills](https://github.com/mattpocock/skills) (MIT) e
regras adaptadas do [Ponytail](https://github.com/DietrichGebert/ponytail) (MIT); veja
[docs/skills-origem.md](docs/skills-origem.md) (inclui as licenças e as ideias aproveitadas de outros projetos). O servidor do Kaggle segue os
[termos do Kaggle](https://www.kaggle.com/terms): uso pessoal e não comercial.
