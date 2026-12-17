#!/usr/bin/env python3
"""Lista em Markdown o que o agente lembra (plugin memoria), para conferir ou guardar uma cópia.

As memórias ficam no armazenamento de plugins do OpenCode (tabela kv do opencode.db), com a chave
plugin:<id do plugin>:projeto-<id do projeto>/<id> ou ...:global/<id>. Este script só lê essas
linhas, em modo somente leitura; não toca no resto do banco.

Uso:
  python3 scripts/memorias.py                 # todas, agrupadas por escopo
  python3 scripts/memorias.py > memorias.md   # exporta
  python3 scripts/memorias.py --banco outro.db
"""

import argparse
import datetime
import json
import re
import sqlite3
import sys
from pathlib import Path

BANCO = Path.home() / ".local/share/opencode/opencode.db"
CHAVE = re.compile(r"^plugin:[^:]+:(global|projeto-([^/]+))/(m[0-9a-z]+)$")


def ler(banco: Path) -> list[dict]:
    """As memórias do banco, com o escopo e a pasta do projeto (se o OpenCode a conhecer)."""
    con = sqlite3.connect(f"file:{banco}?mode=ro", uri=True)
    try:
        pastas = dict(con.execute("select id, worktree from project").fetchall())
    except sqlite3.Error:
        pastas = {}
    memorias = []
    for chave, valor in con.execute("select key, value from kv where key like 'plugin:%'"):
        m = CHAVE.match(chave)
        if not m:
            continue
        try:
            dado = json.loads(valor)
        except (TypeError, ValueError):
            continue
        if not isinstance(dado, dict) or not isinstance(dado.get("texto"), str):
            continue
        projeto = m.group(2)
        memorias.append(
            {
                **dado,
                "id": m.group(3),
                "grupo": "Globais (todos os projetos)" if not projeto else f"Projeto {pastas.get(projeto) or projeto}",
            }
        )
    con.close()
    return memorias


def _data(ms) -> str:
    return datetime.datetime.fromtimestamp(ms / 1000).strftime("%Y-%m-%d") if ms else "?"


def markdown(memorias: list[dict], agora_ms: float) -> str:
    if not memorias:
        return "# Memórias do agente\n\nNenhuma memória salva.\n"
    linhas = ["# Memórias do agente", ""]
    for grupo in sorted({m["grupo"] for m in memorias}):
        linhas += [f"## {grupo}", ""]
        for m in sorted((m for m in memorias if m["grupo"] == grupo), key=lambda m: m.get("criada") or 0):
            extra = [f"salva em {_data(m.get('criada'))}"]
            if m.get("expira"):
                extra.append(("venceu em " if m["expira"] <= agora_ms else "vale até ") + _data(m["expira"]))
            if m.get("tags"):
                extra.append("tags: " + ", ".join(map(str, m["tags"])))
            linhas.append(f"- **{m['id']}** {m['texto']} ({'; '.join(extra)})")
        linhas.append("")
    return "\n".join(linhas)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--banco", type=Path, default=BANCO, help=f"padrão: {BANCO}")
    a = ap.parse_args(argv)
    if not a.banco.exists():
        print(f"Banco do OpenCode não encontrado: {a.banco}", file=sys.stderr)
        return 1
    print(markdown(ler(a.banco), datetime.datetime.now().timestamp() * 1000), end="")
    return 0


if __name__ == "__main__":
    sys.exit(main())
