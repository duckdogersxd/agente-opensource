# Política de segurança

## Versões suportadas

Só a versão mais recente do branch `main` recebe correções.

## Como relatar uma vulnerabilidade

**Não abra uma issue pública.** Use a aba **Security → Report a vulnerability** do repositório
(consultoria de segurança privada do GitHub). Inclua:

- o que pode ser explorado e o impacto;
- como reproduzir (sem chaves ou tokens reais);
- a versão ou o commit afetado.

Você deve receber uma resposta inicial em até 7 dias.

## Modelo de ameaças (resumo)

Este projeto roda um agente de código que executa comandos na sua máquina e um servidor de LLM
exposto por túnel. Os cuidados embutidos e seus limites:

| Risco | Proteção | Limite conhecido |
|---|---|---|
| Vazamento de chaves de API | As chaves ficam em `~/.config/agente-chaves/` (700/600), fora do repositório; o agente tem leitura, edição, `grep` e terminal negados nessa pasta; `gitleaks` no pre-commit e na CI | Regras de terminal não são barreira completa (`sh -c`, caminhos absolutos) |
| Servidor do Kaggle exposto | `llama-server` só em `127.0.0.1`; chave obrigatória em `/v1`, gerada a cada deploy; script privado no Kaggle | A URL do túnel é pública; quem tiver URL e chave usa o servidor até ele desligar |
| Binários baixados | llama.cpp e cloudflared de releases oficiais, com SHA-256 conferido pela API do GitHub | Confia na integridade do GitHub |
| Injeção de prompt | `AGENTS.md` manda tratar conteúdo externo como dado; comandos destrutivos pedem confirmação | Nenhum agente é imune: use em projetos de confiança |
| Planos gratuitos registram prompts | Documentado no README | Não use código confidencial fora do servidor próprio |
