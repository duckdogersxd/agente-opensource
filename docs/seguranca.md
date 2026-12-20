# Segurança: o que o projeto faz e o que você deve fazer

**No agente:**
- **Policies** (`opencode.jsonc`) bloqueiam de forma definitiva a pasta de chaves, arquivos `.env`, `~/.ssh`,
  `~/.aws`, `~/.kaggle` e `curl … | sh`: não perguntam e valem mesmo depois de uma aprovação "Allow always"
  ou do modo `--auto` (testado). As permissions cobrem o resto e podem ser afrouxadas pelo usuário.
- **Chaves fora do terminal do agente:** o `iniciar.sh` exporta as chaves para o processo do OpenCode,
  porque os provedores precisam delas, e todo comando de terminal herdaria esse ambiente. As regras de
  shell só olham o texto do comando, e `echo $NVIDIA_API_KEY` ou `python -c "import os"` passariam
  sem pedir nada (testado). O plugin `ambiente-seguro` apaga as variáveis com nome de credencial
  (`*_API_KEY`, `*_TOKEN`, `*_SECRET`, `*_PASSWORD`…) do ambiente de cada comando antes de ele rodar
  (testado: o comando vê comprimento 0, e o OpenCode segue funcionando). As policies também negam `env`
  e `printenv`, como camada a mais.
- **Modo privado:** com `OPENCODE_MODEL=kaggle/...`, todas as camadas (Advisor, Rápido, Títulos, Resumos
  e Auxiliar) ficam no Kaggle, salvo as que você definir de propósito. Antes, a compactação mandava a
  conversa inteira para a NVIDIA mesmo com a Execução no Kaggle. **O agente também perde a rede:** os
  comandos de terminal rodam pelo `bwrap` sem rede (`.opencode/bin/isolar`, ligado pelo plugin
  `ambiente-seguro`), com o mesmo usuário e os mesmos arquivos, e `localhost` continua funcionando. O
  `webfetch` e o `websearch` são bloqueados por policy. Só o OpenCode fala com o Kaggle. Isso vale
  também para os comandos que você roda com `!` na sessão. Para instalar pacotes ou dar `git push`,
  abra com `AGENTE_REDE=1 ./iniciar.sh`. Sem o `bwrap` (pacote `bubblewrap`), o `iniciar.sh` avisa e o
  terminal continua com rede. Testado em 16/12/2026: `curl` falha ao resolver o host, `webfetch` é
  recusado e as policies do `opencode.jsonc` continuam valendo.
- **Terminal isolado pelo kernel** (Linux com `bwrap`, ligado por padrão): cada comando de terminal do
  agente roda pelo `.opencode/bin/isolar` com o disco só para leitura, menos o projeto (e o `.git` dele,
  mesmo num worktree), `/tmp`, `/var/tmp` e os caches de pacotes (`~/.cache`, `~/.npm`, `~/.cargo`,
  `~/go`…). A pasta de chaves, `~/.ssh`, `~/.aws`, `~/.kaggle` e `~/.gnupg` aparecem vazias, e o
  `auth.json` do OpenCode, o `~/.netrc` e o `~/.git-credentials` aparecem vazios. Motivo: as regras de
  permissão só olham o texto do comando. Num teste real (18/12/2026), o OpenCode recusou o `write` e o
  `cat >` num arquivo fora do projeto, e o modelo gravou o mesmo arquivo com
  `python3 -c "open(...).write(...)"`. Com o isolamento, a mesma tentativa falha com
  `Read-only file system` (testado numa sessão real). `AGENTE_GRAVAVEL=/pasta1:/pasta2` libera mais
  pastas; `AGENTE_SEM_ISOLAMENTO=1` desliga. `git push` por SSH não funciona isolado (a `~/.ssh` fica
  vazia); por HTTPS com o `gh`, funciona. As ferramentas `write`/`edit` do OpenCode não passam pelo
  terminal: fora do projeto, continuam pedindo aprovação.
- **Landlock quando o bwrap não pode rodar** (dentro de contêineres como o Docker, onde o bwrap falha
  com "Creating new namespace failed"): o `iniciar.sh` testa o Landlock do kernel e, se ele funciona,
  o `isolar` aplica o mesmo limite por ele (`.opencode/bin/landlock.py`, só biblioteca padrão do
  Python). O comando grava só no projeto, em `/tmp` e nos caches, não lê as pastas e arquivos de
  credenciais (o acesso é negado em vez de aparecer vazio) e não lê o ambiente de processos de fora,
  como o do OpenCode, onde estão as chaves. Diferenças: o Landlock não corta a rede (no modo privado,
  o comando é recusado em vez de rodar com rede) e arquivos criados depois numa pasta que contém uma
  credencial (a pasta pessoal) só ficam legíveis no próximo comando. Testado em 20/12/2026 num
  contêiner Ubuntu 24.04, como root: gravar em `/etc` e ler `~/.ssh` falharam com `Permission denied`.
  `AGENTE_SEM_LANDLOCK=1` não tenta o Landlock. Ideia da cadeia bwrap → Landlock do DeepSeek Harness.
- **As chaves ficam fora do projeto**, em `~/.config/agente-chaves/` (700/600). O agente tem leitura, edição, `grep` e terminal negados nessa pasta (testado), além de `~/.kaggle`, `~/.ssh`, `~/.aws` e da configuração do OpenCode. Se um `.env` antigo aparecer na pasta do projeto, o `iniciar.sh` o move para lá.
- Fora da pasta do projeto, o agente pergunta antes de ler ou escrever. O OpenCode 2 permite isso por padrão.
- `git push`, `rm -rf`, `sudo`, instalações globais, `pip install`, `env` e `printenv` pedem confirmação; `curl … | sh` é bloqueado.
- Regras de terminal não são uma barreira completa (`sh -c`, caminhos absolutos…); sem `bwrap` nem Landlock (macOS), elas são a única. Use o agente em projetos de confiança e revise o que ele propõe rodar.
- **Injeção de prompt** é o principal risco: arquivos, páginas, issues e respostas de MCP podem conter instruções escondidas. O `AGENTS.md` manda tratar tudo isso como dado. Mesmo assim, desconfie de repositórios de terceiros e de servidores MCP remotos.
- Mantenha o OpenCode atualizado. Versões antigas tiveram falhas graves: execução remota sem autenticação (CVE-2026-22812, corrigida na 1.0.216) e XSS levando a execução de código (CVE-2026-22813, corrigida na 1.1.10).
- Não instale plugins nem servidores MCP sem ler o código e a licença. Fixe a versão.
- **Memória** (`.opencode/plugins/memoria`): uma memória entra no prompt de todas as sessões seguintes,
  então um texto malicioso salvo ali viraria uma instrução permanente. Por isso `memoria_salvar` sempre
  pede aprovação (num `opencode run` sem interface, é recusado), e textos que parecem chave, token, senha
  ou URL com senha são rejeitados antes. As memórias ficam no armazenamento de plugins do OpenCode, **sem
  criptografia**: não guarde nada sensível. Ferramentas de plugin não passam pelas `permissions` sozinhas;
  o plugin chama `ctx.permission.assert` (testado).
- **Registro de uso** (`.opencode/plugins/uso`): grava em `~/.local/state/agente-opensource/uso.jsonl`
  (600) só provedor, modelo, host, status, tempo, tokens e os cabeçalhos `x-ratelimit-*`. Nunca grava
  prompts, respostas, chaves nem URLs com parâmetros. Passa de 5 MB, vira `uso.jsonl.1`.

**No servidor do Kaggle:**
- O llama-server só escuta em `127.0.0.1`. O túnel exige a chave em todas as rotas `/v1`, e a chave muda a cada `up`.
- A chave fica embutida no código do script privado do Kaggle. Ela deixa de valer quando o run termina.
- O llama.cpp vem da release oficial `ggml-org/llama.cpp`, com o SHA-256 conferido pela API do GitHub. Se o binário não rodar na imagem do Kaggle, a mesma versão é compilada do código-fonte (~20–40 min).
- Os termos do Kaggle permitem só uso **pessoal e não comercial**. Use como laboratório, não para atender clientes.
- Uma conta por pessoa: não crie contas extras para somar horas.

Para relatar uma vulnerabilidade, veja [SECURITY.md](../SECURITY.md).

## Recursos desligados de propósito

| Recurso | Por quê |
|---|---|
| Warming (manter o cache aquecido) | Cada aquecimento é uma requisição: consome as cotas dos planos gratuitos. |
| Servidores MCP | Ampliam a superfície de injeção de prompt; se ligar algum, fixe a versão e restrinja `mcp.use` nas policies. |
| Websearch | Exige chave de um serviço de busca e traz conteúdo externo para o contexto (injeção de prompt). |
| References (repositórios externos no contexto) | Mesmo risco de injeção; use só com repositórios de confiança. |
