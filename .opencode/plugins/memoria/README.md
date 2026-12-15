# Plugin `memoria` (experimental)

> **Experimental e desligado por padrão.** O código está aqui para evolução, mas o plugin não é
> carregado pelo `opencode.jsonc` do projeto e ainda não foi testado de ponta a ponta. A configuração
> mostrada abaixo usa um formato que o OpenCode 2 ignora (ele espera `"plugins": ["<pasta ou pacote>"]`);
> ativar o plugin exige ajustar isso, compilar (`npm ci && npm run build`) e testar.


O projeto inclui um plugin nativo do OpenCode 2 para memória persistente entre sessões, com recall automático, extração de lições e scoping por projeto.

## Arquitetura

- **Storage**: SQLite WAL + FTS5 (BM25 ranking) em `~/.local/share/opencode-memory/memory.db` (criptografado AES-256-GCM)
- **Transcrições**: Exportadas como Markdown criptografado (`.enc`) em `~/.local/share/opencode-memory/transcripts/{scope}/`
- **Chave de criptografia**: `~/.config/opencode-memory/key.bin` (32 bytes, 0600, gerado na primeira execução)
- **Scoping**: `global` (compartilhado) + `{worktree_path}` (isolado por projeto/git root)

## Hooks Automáticos

| Hook | Função |
|------|--------|
| `context` | Antes de cada request: injeta memórias relevantes (pinned + BM25 top-K por projeto + global) |
| `compaction` | Exporta transcrição completa + substitui resumo por ponteiro lossless (~120 tokens) |
| `reflection` | Ao final: pede ao modelo para extrair lições duráveis (kind=lesson) |

## Tools Disponíveis

| Tool | Descrição |
|------|-----------|
| `memory_save` | Salva memória: content, kind (fact/lesson/preference/decision/gotcha), tags, project_scope, pinned, supersedes |
| `memory_search` | Busca semântica BM25/FTS5 com filtros por scope, kind, limit |
| `memory_get` | Recupera memória completa por ID |
| `memory_list` | Lista memórias com paginação e filtros |
| `memory_forget` | Soft delete (lixeira recuperável) ou hard delete |
| `memory_stats` | Estatísticas por tipo, escopo, pinned |
| `memory_session_search` | Grep em transcrições passadas com contexto |
| `memory_session_read` | Lê janela de linhas de transcrição |

## Uso Prático

```bash
# Salvar uma lição aprendida
memory_save content="Sempre use --ocioso 20 no kaggle_llm.py up para poupar cota" kind=lesson tags=["kaggle","cota"] pinned=true

# Buscar memórias relevantes
memory_search query="kaggle cota" scope=auto limit=5

# Ver estatísticas
memory_stats scope=auto

# Buscar em sessões passadas
memory_session_search query="erro de compilação" scope=auto

# Ler transcrição específica
memory_session_read session_id="session_123..." start_line=1 end_line=50
```

## Configuração (opencode.jsonc)

```jsonc
"plugins": {
  "@local/memoria": {
    "retrieval": { "enabled": true, "retentionDays": 0, "keepRecent": 10 },
    "reflection": { "enabled": true, "maxLessonsPerSession": 5 },
    "injection": { "maxEntries": 20, "maxTokens": 8000 },
    "storage": { "path": "~/.local/share/opencode-memory" }
  }
}
```

## Boas Práticas

1. **Salve lições ativamente**: Use `kind=lesson` para erros, gotchas, decisões importantes
2. **Use pinned para invariantes**: Configurações críticas, regras de segurança, convenções do projeto
3. **Tags consistentes**: Use tags padronizadas (ex: `kaggle`, `segurança`, `performance`, `workflow`)
4. **Supersedes para atualizações**: Ao corrigir uma memória, use `supersedes: [id_antigo]`
5. **Scoping automático**: Memórias são isoladas por worktree (git root); use `scope: "global"` para compartilhar

## Limitações Conhecidas

- Requer `better-sqlite3` (binário nativo) - compila no Linux x64
- **Encryption at rest**: AES-256-GCM habilitado por padrão. Chave em `~/.config/opencode-memory/key.bin` (0600).
  - **Backup da chave**: Perda da chave = perda irrecuperável dos dados. Faça backup seguro!
  - Crash sem shutdown limpo: DB temp pode ficar descriptografado em `/tmp/` (limpeza automática no reboot)
- Reflection depende do agente chamar `memory_save` com kind=lesson
- Não há sync cross-host (futuro: mesh/opencode-mesh)
