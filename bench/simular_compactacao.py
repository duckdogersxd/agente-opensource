#!/usr/bin/env python3
"""Simula o custo de cada ponto de corte da compactação com o crescimento real das suas sessões.

Lê os passos gravados pelo plugin `uso`, mede quanto o contexto cresce a cada passo e repete esse
crescimento numa sessão longa. Para cada ponto de corte (a fração do limite em que o resumo entra,
ou seja, 100% - compaction.buffer), mostra:

  resumos     quantas vezes a conversa foi resumida
  ctx médio   contexto médio enviado por passo
  enviado     total de tokens enviados ao modelo principal (cache incluído)
  sem cache   tokens que não vieram do cache (depois de cada resumo, o passo seguinte paga tudo)
  ao resumo   tokens enviados ao modelo de resumo

Corte mais baixo: contexto menor e menos tokens por passo, mas mais resumos (cada um perde detalhe
e zera o cache). Use para escolher o compaction.buffer do opencode.jsonc.

Uso:
  python3 bench/simular_compactacao.py
  python3 bench/simular_compactacao.py --modelo deepseek-v4.1-flash-free --limite 200000
"""

import argparse
import json
import os
import random
import statistics
import sys
from pathlib import Path

ESTADO = Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local" / "state")
USO = Path(os.environ.get("AGENTE_USO_ARQUIVO") or ESTADO / "agente-opensource" / "uso.jsonl")


def crescimentos(registros: list[dict], modelo: str | None = None, maximo: int = 40_000) -> list[int]:
    """Quanto o contexto cresceu a cada passo, por sessão; ignora quedas (resumos) e saltos enormes."""
    por_sessao: dict[str, list[int]] = {}
    for r in registros:
        if r.get("tipo") != "passo" or (modelo and r.get("modelo") != modelo):
            continue
        por_sessao.setdefault(r.get("sessao") or "?", []).append((r.get("entrada") or 0) + (r.get("cacheLido") or 0))
    return [b - a for ctxs in por_sessao.values() for a, b in zip(ctxs, ctxs[1:], strict=False) if 0 < b - a < maximo]


def simular(deltas: list[int], limite: int, corte: float, apos_resumo: int = 17_000) -> dict:
    """Repete a sequência de crescimentos; ao passar de corte*limite, o contexto volta para apos_resumo."""
    contexto, enviado, sem_cache, ao_resumo, resumos, recem_resumido = apos_resumo, 0, 0, 0, 0, False
    for d in deltas:
        contexto += d
        enviado += contexto
        sem_cache += contexto if recem_resumido else d
        recem_resumido = False
        if contexto >= corte * limite:
            ao_resumo += contexto
            contexto, resumos, recem_resumido = apos_resumo, resumos + 1, True
    n = max(len(deltas), 1)
    return {
        "resumos": resumos,
        "ctx_medio": enviado / n,
        "enviado": enviado,
        "sem_cache": sem_cache,
        "ao_resumo": ao_resumo,
    }


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--modelo", default="deepseek-v4.1-flash-free", help="só os passos deste modelo")
    ap.add_argument("--limite", type=int, default=200_000, help="contexto máximo do modelo (padrão 200000)")
    ap.add_argument("--passos", type=int, default=300, help="tamanho da sessão simulada (padrão 300)")
    ap.add_argument("--arquivo", type=Path, default=USO)
    a = ap.parse_args(argv)

    registros = []
    if a.arquivo.exists():
        for linha in a.arquivo.read_text(encoding="utf-8").splitlines():
            try:
                registros.append(json.loads(linha))
            except ValueError:
                continue
    deltas = crescimentos(registros, a.modelo)
    if len(deltas) < 10:
        print(f"Poucos passos do modelo {a.modelo} em {a.arquivo} ({len(deltas)}): use o agente mais um pouco.")
        return 1
    print(
        f"{len(deltas)} passos observados; crescimento por passo: mediana {statistics.median(deltas) / 1000:.1f}k, "
        f"média {statistics.mean(deltas) / 1000:.1f}k. Sessão simulada de {a.passos} passos.\n"
    )
    rnd = random.Random(1)  # noqa: S311 (amostragem reproduzível, não criptografia)
    seq = [rnd.choice(deltas) for _ in range(a.passos)]
    base = simular(seq, a.limite, 0.75)
    print(
        f"{'corte':>6} {'buffer':>7} {'resumos':>7} {'ctx médio':>9} {'enviado':>14} {'sem cache':>15} {'ao resumo':>9}"
    )
    for corte in (0.40, 0.50, 0.60, 0.70, 0.75, 0.85):
        r = simular(seq, a.limite, corte)
        print(
            f"{corte:>6.0%} {1 - corte:>7.0%} {r['resumos']:>7} {r['ctx_medio'] / 1000:>8.0f}k "
            f"{r['enviado'] / 1e6:>6.1f}M ({r['enviado'] / base['enviado'] - 1:>+4.0%}) "
            f"{r['sem_cache'] / 1e6:>6.2f}M ({r['sem_cache'] / base['sem_cache'] - 1:>+4.0%}) {r['ao_resumo'] / 1e6:>8.2f}M"
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
