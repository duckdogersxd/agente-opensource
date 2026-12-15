# Segurança: o que o projeto faz e o que você deve fazer

**No agente:**
- **Policies** (`opencode.jsonc`) bloqueiam de forma definitiva a pasta de chaves, arquivos `.env`, `~/.ssh`,
  `~/.aws`, `~/.kaggle` e `curl … | sh`: não perguntam e valem mesmo depois de uma aprovação "Allow always"
  ou do modo `--auto` (testado). As permissions cobrem o resto e podem ser afrouxadas pelo usuário.
- **As chaves ficam fora do projeto**, em `~/.config/agente-chaves/` (700/600). O agente tem leitura, edição, `grep` e terminal negados nessa pasta (testado), além de `~/.kaggle`, `~/.ssh`, `~/.aws` e da configuração do OpenCode. Se um `.env` antigo aparecer na pasta do projeto, o `iniciar.sh` o move para lá.
- Fora da pasta do projeto, o agente pergunta antes de ler ou escrever. O OpenCode 2 permite isso por padrão.
- `git push`, `rm -rf`, `sudo`, instalações globais, `pip install`, `env` e `printenv` pedem confirmação; `curl … | sh` é bloqueado.
- Regras de terminal não são uma barreira completa (`sh -c`, caminhos absolutos…). Use o agente em projetos de confiança e revise o que ele propõe rodar.
- **Injeção de prompt** é o principal risco: arquivos, páginas, issues e respostas de MCP podem conter instruções escondidas. O `AGENTS.md` manda tratar tudo isso como dado. Mesmo assim, desconfie de repositórios de terceiros e de servidores MCP remotos.
- Mantenha o OpenCode atualizado. Versões antigas tiveram falhas graves: execução remota sem autenticação (CVE-2026-22812, corrigida na 1.0.216) e XSS levando a execução de código (CVE-2026-22813, corrigida na 1.1.10).
- Não instale plugins nem servidores MCP sem ler o código e a licença. Fixe a versão.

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
| Plugin `memoria` | Não funciona no OpenCode 2 (veja `experimental/memoria/README.md`). |
