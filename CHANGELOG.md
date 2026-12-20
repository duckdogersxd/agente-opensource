# Changelog

Todas as mudanças relevantes deste projeto ficam registradas aqui.
O formato segue o [Keep a Changelog](https://keepachangelog.com/pt-BR/1.1.0/) e o projeto usa
[Versionamento Semântico](https://semver.org/lang/pt-BR/).

## [Não lançado]

### Adicionado

- **Modelos de reserva no `agente run`**: quando a cota acaba (ou vem 429, chave recusada ou 5xx), a
  mesma sessão continua no modelo de execução do próximo provedor com chave (`scripts/run_reserva.py`).
  A lista aparece ao abrir (`Reservas:`); `AGENTE_RESERVAS` define outra e `AGENTE_SEM_RESERVA=1`
  desliga. Sem reservas no modo privado. Cenário `reserva` no `bench/resiliencia.py`.
- **`agente skills [exportar|remover]`**: links das skills em `~/.claude/skills` e `~/.agents/skills`,
  para o Claude Code e outros agentes (`scripts/exportar_skills.py`).

### Corrigido

- A skill `mapa-repo` mandava rodar `scripts/mapa_repo.py`, que só existe neste repositório: com o
  `agente` em outro projeto ela não funcionava. O script agora fica na pasta da skill.
- README: o `/undo` desfaz também o que mudou pelo terminal (testado no 2.6.4); o OpenCode tira
  snapshots sempre, sem opção de configuração.
- O aviso do `retry-429` sugeria a Cerebras; agora sugere o Kilo ou a NVIDIA e lembra que o
  `agente run` troca sozinho.

- Ideias do DeepSeek Harness (`docs/skills-origem.md`):
  - **Landlock quando o bwrap não pode rodar** (contêineres): o terminal do agente continua gravando só
    no projeto, em `/tmp` e nos caches, sem ler as credenciais nem o ambiente do OpenCode
    (`.opencode/bin/landlock.py`; `AGENTE_SEM_LANDLOCK=1` não tenta). No modo privado, sem o bwrap, o
    comando é recusado em vez de rodar com rede.
  - **Plugin `repeticao`**: avisa o modelo na 3ª, 5ª e 8ª chamada idêntica seguida.
  - **Plugin `poda`**: acima de 40% do contexto, corta no pedido as saídas grandes de ferramentas
    antigas (começo + aviso + fim), adiando o resumo; o histórico fica completo (`AGENTE_SEM_PODA=1`
    desliga).
  - Cenários `repeticao` e `poda` no `bench/resiliencia.py` (provedor falso com chamadas em laço),
    rodados na CI.
- CI também nos pushes para a branch `dev`, a versão completa do projeto; a `main` segue com a v1.0 enxuta.

- Gateways: Kilo entra na escolha automática antes do OpenRouter (`kilo-auto/free` fez 4/4 no benchmark
  de agente, com ~200 req/hora grátis). AIHubMix (GLM-5.3 completo grátis, após depósito de US$ 1) e
  Vercel AI Gateway (US$ 5/mês, só com cartão; tem o DeepSeek do Zen como reserva paga) ficam
  documentados e no `.env.example`, no diagnóstico e no `testar_provedores.py`. O `iniciar.sh` repassa
  `ALIBABA_CLOUD_API_KEY` como `DASHSCOPE_API_KEY`, o nome que o OpenCode lê.
- Benchmark de agente dos modelos gratuitos novos (Zen e NVIDIA) no OpenCode 2.6.4: o DeepSeek V4.1 Flash
  continua o melhor (12/12, 16 s por tarefa) e nenhuma camada mudou (`docs/modelos.md`).
- Catálogo gratuito acompanhado: o `./iniciar.sh` avisa numa linha quando entram ou saem modelos
  gratuitos desde a última abertura, com o comando do benchmark de agente para avaliar os novos;
  `make catalogo` lista todos, marcando os novos e os usados pelas camadas (`scripts/catalogo.py`).
- Benchmark: Gemini 3.8 Flash, 3.6 Flash e 3.5 Flash-Lite (Google AI Studio). Com só a chave do Google,
  o `iniciar.sh` usa o Gemini 3.5 Flash-Lite (10/11, 4,2 s de mediana) no lugar do Gemma 4 31B (0/7,
  só `503`). Avaliada a cota gratuita do Gemini CLI: é do login no próprio CLI, não serve para o
  OpenCode (`docs/provedores.md`).
- OpenCode 2.6.4 testado (plugins, isolamento, lint, compactação e `make resiliencia`, que ficou 2×
  mais rápido). `make atualizar-opencode` instala a versão testada: recusa se houver OpenCode aberto e
  copia o banco de sessões antes (a 2.6 migra o banco, e as migrações não voltam).
- CI: job "Resiliência no OpenCode real" roda `bench/resiliencia.py` no OpenCode fixado em
  `ci/opencode` (com integridade no `package-lock.json`), para pegar uma atualização que quebre os
  plugins.
- `timeout` de 6 min por resposta no Zen e na NVIDIA: um provedor que manda "pings" enquanto trava
  escapava do `chunkTimeout` (o Zen ficou 255 s parado numa sessão).
- README: `/undo` desfaz a última mensagem e os arquivos que ela mudou, inclusive pelo terminal.

- Terminal do agente isolado pelo kernel (Linux com `bwrap`, ligado por padrão): os comandos só gravam
  no projeto, em `/tmp` e nos caches de pacotes, e não enxergam a pasta de chaves, `~/.ssh`, `~/.aws`,
  `~/.kaggle` nem o `auth.json` do OpenCode. Num teste real, o modelo contornou uma recusa de escrita
  com `python3 -c "open(...)"`; isolado, falha. `AGENTE_GRAVAVEL` libera mais pastas e
  `AGENTE_SEM_ISOLAMENTO=1` desliga. O `.opencode/bin/sem-rede` virou `.opencode/bin/isolar`, que faz
  as duas coisas.
- `agente run -C <pasta> "<mensagem>"` roda numa outra pasta; uma pasta solta depois da mensagem dá
  erro (antes virava texto, e o agente trabalhava na pasta atual).
- `python3 kaggle_llm.py status` apaga a URL de um run já encerrado.

- `agente comparar "<tarefa>" --modelos a,b --verificar "<comando>"` (`bench/comparar.py`): a mesma
  tarefa em vários modelos em paralelo, cada um num git worktree e numa branch próprios; verifica,
  mede o diff, faz commit da solução de cada um e ordena (passou na verificação, menor diff, mais
  rápido). `--limpar <rodada>` apaga worktrees e branches.
- Orçamento e alertas de uso: `AGENTE_ORCAMENTO=opencode=5M,cerebras=100M` (tokens por dia) no `.env`
  das chaves. O `/uso` ganhou a seção "Alertas" (orçamento perto ou excedido, limite do provedor
  abaixo de 10%, 3+ novas tentativas na última hora) e o orçamento do dia; o `make acompanhar` mostra
  ORÇAMENTO ao cruzar 80% e 100%; ao estourar, o agente avisa o usuário na sessão. `make uso-csv`
  exporta o registro em CSV.
- Instalador: `make install` confere as dependências, prepara a pasta de chaves (com o `.env` para
  preencher) e cria o comando `agente` em `~/.local/bin`. `agente [pasta]`, `agente run`, `agente init`
  (AGENTS.md inicial com o comando de verificação detectado), `agente doctor` e `agente modelos`. A
  configuração, os plugins e os comandos deste repositório valem em qualquer projeto, sem copiar nada
  (`AGENTE_PROJETO` no `iniciar.sh`).
- Memória: recusa texto quase igual a outro do mesmo escopo (`substitui` atualiza a antiga),
  `validade_dias` para fatos temporários (as vencidas somem e são apagadas), idade das antigas no
  contexto ("há 3 meses") e `make memorias` para ver ou exportar tudo em Markdown.
- `bench/resiliencia.py` (`make resiliencia`): roda o OpenCode real contra um provedor falso local
  (`bench/provedor_falso.py`), sem rede e sem chave, e confere 429 (esperas do `retry-429`),
  compactação e resumo fora do modelo de títulos que o OpenCode exige (a compactação falha).
- `/planejar` cria uma spec com critérios de aceite verificáveis (`spec.md`) e as tarefas ligadas a
  eles (`tarefas.md`) em `.opencode/plans/<tarefa>/`; `/executar-plano` confere cada critério no fim
  e `/entregar` arquiva o plano em `.opencode/plans/arquivo/` junto com o commit. Planos de arquivo
  único continuam funcionando.
- Agente `planejador` para o `/planejar`: o `plan` embutido do OpenCode é mandado gravar planos em
  `~/.opencode/plan` (fora do projeto), e o `/planejar` antigo ficava sem conseguir salvar o plano.
- Plugin `verificar-edicao`: depois de cada `edit`/`write` em Python ou shell, roda `ruff check` ou
  `shellcheck` e anexa os problemas ao resultado, para o modelo corrigir no mesmo passo (o OpenCode
  2.5.1 aceita `lsp` na configuração, mas não inicia o servidor).

### Corrigido

- Títulos de sessão vão para a Cerebras quando há chave dela: o Groq gratuito tem só 100 pedidos/dia
  (restavam 13 numa medição), contra 648 mil/dia da Cerebras.
- `make catalogo` não conta mais o `zai/glm-5.3-flash` como gratuito (só os `glm-4.x-flash` são).
- Limites dos planos gratuitos revistos em `docs/modelos.md` (Cerebras em conta antiga e nova, NVIDIA,
  Groq, OpenRouter com US$ 10 de crédito, uso dos prompts pelo Google).
- A abertura caiu de ~6 s para ~2 s com o Kaggle fora do ar: o `iniciar.sh` esperava a resolução do
  nome de um túnel que já tinha caído (agora `--connect-timeout 2`).
- O `iniciar.sh` não enche mais o log do OpenCode com "configuration normalization diagnostic" a cada
  abertura, e o diagnóstico explica esse aviso quando o OpenCode é aberto sem o `iniciar.sh`.

### Documentação

- `docs/provedores.md`: avaliação do gateway de fallback (claude-code-router, LiteLLM) e por que foi
  adiado: o DeepSeek gratuito do Zen não passa por gateway e todas as falhas registradas foram no Zen.

### Corrigido

- O `./iniciar.sh` confere os modelos escolhidos no catálogo do OpenCode (com as chaves do ambiente)
  e, se algum sumiu, diz qual e em que camada, em vez de abrir com um modelo inexistente. A consulta
  roda em paralelo com o teste do Kaggle; `AGENTE_SEM_VALIDAR=1` pula.
- Os planos antigos estão marcados como histórico (e foram para `.opencode/plans/arquivo/`); o de orquestração prometia um
  fallback automático entre provedores que não existe.
- README: a limitação de LSP ficou mais precisa.
- Sessão parada em "compactando": o resumo ia para a NVIDIA, que às vezes para de mandar a resposta no
  meio, e o OpenCode esperava até 15 minutos. Agora o resumo usa o próprio modelo de execução (3x mais
  rápido e com cache), NVIDIA e Zen desistem depois de 90 s sem dados e tentam de novo, e o
  `acompanhar` mostra quando um resumo falha.

### Segurança

- Modo privado sem rede: com a Execução no Kaggle, os comandos de terminal do agente rodam pelo `bwrap`
  sem rede (mesmo usuário e arquivos; `localhost` continua) e `webfetch`/`websearch` são bloqueados.
  `AGENTE_REDE=1` libera. Sem o `bwrap`, o `iniciar.sh` avisa.
- Plugin `ambiente-seguro`: os comandos de terminal do agente não herdam mais as chaves de API. Antes,
  qualquer comando (`echo $NVIDIA_API_KEY`, `python -c ...`) lia as chaves sem pedir aprovação.
- Modo privado: com a Execução no Kaggle, nenhuma outra camada manda a conversa para fora (antes, a
  compactação a enviava inteira para a NVIDIA, e títulos e tarefas rápidas iam para Groq e Cerebras).
- Policies novas: `env`, `printenv`, `~/.aws` no terminal e leitura e edição de `~/.config/opencode` e
  `~/.local/share/opencode` (onde fica o `auth.json`), que antes só tinham `deny` nas permissions.
- `scripts/diagnosticar.py` redige os mesmos formatos de credencial que os plugins (AWS, Slack,
  `github_pat_`, chave privada e senha em URL faltavam).

- Policies do OpenCode 2 bloqueiam de forma definitiva a pasta de chaves, `.env`, `~/.ssh`, `~/.aws`,
  `~/.kaggle` e `curl … | sh`, mesmo com "Allow always" ou `--auto`.

- Branch `main` protegida: só por pull request, com a CI passando, conversas resolvidas e sem
  force-push nem exclusão. Fluxo de fork e PR documentado no `CONTRIBUTING.md`.

### Alterado

- Compactação com corte em 60% do contexto (`buffer: "40%"`, antes 25%): −16% de volume enviado e +3% de
  tokens sem cache na simulação com sessões reais (`bench/simular_compactacao.py`, novo).
- `AGENTS.md`: juntar chamadas de ferramenta independentes numa resposta e disparar vários `explore` em
  paralelo para buscas amplas (testado: os subagentes rodam ao mesmo tempo na 2.5.1).

- Cerebras `qwen-3.8-27b` nos níveis Rápido e Auxiliar; compactação no Nemotron 3.5 Super-VL (contexto
  de 1 milhão de tokens), poupando o limite do Zen.

- Execução e Advisor agora usam o DeepSeek V4.1 Flash gratuito do OpenCode Zen quando há
  `OPENCODE_API_KEY` (Intelligence Index 41 e Terminal-Bench 4.1 de 53%, contra 14 e 0% do
  Nemotron 3.5 Super-VL). Com Zen e NVIDIA, as tarefas simples ficam na NVIDIA para poupar o Zen.

### Corrigido

- Benchmark de agente: o cenário `implementar` não rodava os testes escritos pelo agente (3 testes
  quebrados passavam); a resposta final juntava só o último trecho de texto. Novo `--repeticoes`.
- Memória: relê o armazenamento a cada 30 s (o que outra janela salvava não aparecia).
- `/uso` lê também o arquivo girado (`uso.jsonl.1`); o diagnóstico avisa quando a sessão não tem
  registro, e a dica do 429 não casa mais com números como `14290`; o `retry-429` não quebra com um
  erro que não vira JSON.
- O detector de credenciais saiu da pasta da memória para `.opencode/lib/segredos.ts`: o plugin `uso`
  dependia dela.
- `retry-429` pulava a primeira espera (o OpenCode chama o hook com `attempt = 2` na primeira nova
  tentativa): o 429 começava em 30 s e o 5xx tentava só 2 vezes. Agora segue 15/30/60/120 s e 5/10/20 s.
- O erro `503 Account authentication is unavailable` (instabilidade do serviço de contas do Zen) agora
  espera até ~4 min antes de desistir, e todo retry explica o motivo e o que fazer.
- Lista de modelos do benchmark enviava IDs com o prefixo do provedor (`nvidia/nvidia/...`), que as
  APIs recusam; adicionado teste.

### Adicionado

- `scripts/acompanhar.py` (`make acompanhar`): acompanha ao vivo, ou mostra a linha do tempo de uma
  sessão, com o contexto em relação ao limite do modelo, o cache e as marcas de resumo começado e
  aplicado, troca de modelo, cache perdido, retry, erro e limite de requisições quase no fim.
  `docs/contexto.md` explica o fluxo.
- O plugin `uso` grava o limite de contexto do modelo em cada passo e os eventos de compactação do servidor.
- `scripts/diagnosticar.py` (`make diagnostico`): relatório sem segredos com ambiente, modelos, chaves,
  situação dos provedores, erros recentes do log do OpenCode, retries por provedor e a causa provável
  dos erros conhecidos; `--sessao` foca numa sessão. O modelo de issue de bug pede essa saída.
- O plugin `uso` grava a mensagem de erro de cada retry (cortada e sem credenciais), e o `/uso` lista
  os erros mais frequentes.
- Plugin `memoria` reescrito com `Plugin.define`: ferramentas `memoria_salvar` (sempre pede aprovação),
  `memoria_buscar` e `memoria_esquecer`; as 8 memórias mais recentes entram no contexto; recusa textos
  que parecem credenciais. Substitui o protótipo de `experimental/memoria`, que foi removido.
- Plugin `uso` e comando `/uso`: registro local de requisições, erros 429/5xx, latência, tokens, cache e
  limite restante por provedor, sem prompts nem chaves.
- Comandos `/executar-plano` (executa um plano aprovado verificando cada passo, com limite de tentativas)
  e `/entregar` (verificação, revisão, resumo do diff e proposta de commit e PR, com aprovação).
- Benchmark de tarefas de agente (`bench/benchmark_agente.py`) e mapa do repositório
  (`scripts/mapa_repo.py`, skill `mapa-repo`).
- Testes dos plugins com `node --test` (Node 22) no `make check` e na CI.
- Formatador automático (ruff) nos arquivos editados pelo agente.
- Plugin `retry-429`: espera e tenta de novo em erros 429 e 5xx; não insiste quando a cota do Zen acaba.
- README: comandos nativos `/undo`, `/redo` e `/compact` e seção "Solução de problemas".

- Candidatos novos no benchmark: Kimi K3.1 Pro, GLM-5.3 Flash e Qwen4 35B-A3B (NVIDIA), Inkling-2-small,
  Qwen3.8-27B e gpt-oss-120b (Cerebras) e GLM-5.3 (OpenRouter).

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
