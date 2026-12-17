#!/usr/bin/env python3
"""Exporta o registro do plugin uso (uso.jsonl e o .1 girado) em CSV, para planilha ou análise.

Uma linha por registro: requisições (status, latência), passos (tokens), novas tentativas e eventos
de resumo. O registro não guarda prompts, respostas nem chaves, então o CSV também não.

Uso:
  python3 scripts/uso_csv.py > uso.csv
  python3 scripts/uso_csv.py --horas 24 --tipo passo > passos.csv
"""

import argparse
import csv
import json
import os
import sys
import time
from datetime import datetime
from pathlib import Path

ESTADO = Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local" / "state")
USO = Path(os.environ.get("AGENTE_USO_ARQUIVO") or ESTADO / "agente-opensource" / "uso.jsonl")
COLUNAS = [
    "quando",
    "tipo",
    "sessao",
    "provedor",
    "modelo",
    "agente",
    "tipoChamada",
    "status",
    "ms",
    "entrada",
    "cacheLido",
    "saida",
    "raciocinio",
    "limite",
    "erro",
    "nome",
]


def registros(arquivo: Path, desde_ms: float = 0, tipo: str | None = None):
    for caminho in (arquivo.with_name(arquivo.name + ".1"), arquivo):
        if not caminho.exists():
            continue
        for linha in caminho.read_text(encoding="utf-8", errors="replace").splitlines():
            try:
                r = json.loads(linha)
            except ValueError:
                continue
            if not isinstance(r, dict) or not isinstance(r.get("t"), (int, float)) or r["t"] < desde_ms:
                continue
            if tipo and r.get("tipo") != tipo:
                continue
            yield r


def escrever(regs, saida) -> int:
    w = csv.DictWriter(saida, fieldnames=COLUNAS, extrasaction="ignore")
    w.writeheader()
    n = 0
    for r in regs:
        w.writerow({**r, "quando": datetime.fromtimestamp(r["t"] / 1000).isoformat(timespec="seconds")})
        n += 1
    return n


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--arquivo", type=Path, default=USO, help=f"padrão: {USO}")
    ap.add_argument("--horas", type=float, help="só as últimas N horas")
    ap.add_argument("--tipo", choices=["requisicao", "passo", "retry", "evento"], help="só um tipo de registro")
    a = ap.parse_args(argv)
    desde = (time.time() - a.horas * 3600) * 1000 if a.horas else 0
    n = escrever(registros(a.arquivo, desde, a.tipo), sys.stdout)
    print(f"{n} registros exportados de {a.arquivo}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
