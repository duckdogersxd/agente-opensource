---
name: mapa-repo
description: Mapa compacto de arquivos e símbolos (classes, funções, com a linha) de um repositório. Use antes de planejar ou explorar código que você ainda não conhece, ou quando o grep devolver resultados demais para saber onde olhar.
---

# Mapa do repositório

O OpenCode 2 não tem LSP. Este mapa dá uma visão do código inteiro gastando poucos tokens, para
você escolher o que ler em vez de abrir arquivos às cegas.

## Como usar

O script fica na pasta desta skill (`scripts/mapa_repo.py`, relativo ao diretório base que aparece
quando a skill é carregada) e roda na pasta do projeto, só com o Python 3:

```bash
python3 <pasta da skill>/scripts/mapa_repo.py                     # o repositório todo (até 300 linhas)
python3 <pasta da skill>/scripts/mapa_repo.py src/pagamentos      # só uma pasta
python3 <pasta da skill>/scripts/mapa_repo.py . --filtro frete    # só arquivos/símbolos com "frete"
python3 <pasta da skill>/scripts/mapa_repo.py . --max-linhas 120  # saída menor
```

- Cada símbolo aparece como `linha: nome(argumentos)`. Leia o arquivo a partir dessa linha, não
  inteiro.
- Se a saída vier cortada, rode de novo numa subpasta ou com `--filtro` em vez de aumentar o limite.
- O mapa usa `git ls-files` (respeita o `.gitignore`) e nunca abre `.env`, chaves ou certificados.
- Python é lido com `ast`; JS/TS, shell, Go e Rust com expressões regulares, que podem perder
  símbolos escritos de forma incomum. Confirme com `grep` antes de concluir que algo não existe.

## Quando não usar

- Para achar uma string ou um nome conhecido: `grep` é mais direto.
- Em repositórios pequenos (menos de ~20 arquivos de código): liste os arquivos e leia.
