#!/usr/bin/env python3
"""Mede quanto contexto cada ferramenta e cada passo do agente consomem.

Roda uma tarefa no OpenCode (via ./iniciar.sh run --format json) e resume:
  - por ferramenta: chamadas, tamanho da saída (caracteres e ~tokens);
  - por passo: tokens de entrada, saída, raciocínio e cache.

Uso:
  python3 bench/medir_contexto.py "Explique como o kaggle_llm.py sobe o servidor"
  python3 bench/medir_contexto.py --modelo groq/openai/gpt-oss-120b "..."
  python3 bench/medir_contexto.py --arquivo eventos.jsonl   # analisa uma saída já gravada
"""

import argparse
import collections
import contextlib
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def eventos(linhas):
    for linha in linhas:
        linha = linha.strip()
        if linha.startswith("{"):
            with contextlib.suppress(ValueError):
                yield json.loads(linha)


def resumir(evts):
    ferramentas = collections.defaultdict(lambda: {"chamadas": 0, "chars": 0, "maior": 0})
    passos = []
    for e in evts:
        p = e.get("part") or {}
        if p.get("type") == "tool":
            st = p.get("state") or {}
            saida = st.get("output") or ""
            f = ferramentas[p.get("tool", "?")]
            f["chamadas"] += 1
            f["chars"] += len(saida)
            f["maior"] = max(f["maior"], len(saida))
        elif p.get("type") == "step-finish":
            t = p.get("tokens") or {}
            c = t.get("cache") or {}
            passos.append((t.get("input", 0), c.get("read", 0), t.get("output", 0), t.get("reasoning", 0)))
    return ferramentas, passos


def imprimir(ferramentas, passos):
    print("\nFerramentas (saída que entra no contexto; ~4 caracteres por token):")
    print(f"  {'ferramenta':14} {'chamadas':>8} {'~tokens':>9} {'maior saída':>12}")
    for nome, f in sorted(ferramentas.items(), key=lambda kv: -kv[1]["chars"]):
        print(f"  {nome:14} {f['chamadas']:>8} {f['chars'] // 4:>9} {f['maior'] // 4:>11}t")
    print("\nPassos (tokens):")
    print(f"  {'#':>2} {'entrada':>8} {'cache':>7} {'total':>7} {'saída':>6} {'racioc.':>7}")
    for i, (ent, cache, out, rac) in enumerate(passos, 1):
        print(f"  {i:>2} {ent:>8} {cache:>7} {ent + cache:>7} {out:>6} {rac:>7}")
    tot_in = sum(p[0] + p[1] for p in passos)
    tot_cache = sum(p[1] for p in passos)
    if passos:
        print(
            f"\n  Total enviado: {tot_in} tokens em {len(passos)} passos; "
            f"cache: {tot_cache} ({100 * tot_cache / max(tot_in, 1):.0f}%)"
        )


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("tarefa", nargs="?")
    ap.add_argument("--modelo", help="provider/modelo (padrão: o escolhido pelo iniciar.sh)")
    ap.add_argument("--arquivo", help="analisa um .jsonl já gravado em vez de rodar")
    ap.add_argument("--salvar", help="grava os eventos brutos neste arquivo")
    a = ap.parse_args()

    if a.arquivo:
        linhas = Path(a.arquivo).read_text().splitlines()
    else:
        if not a.tarefa:
            sys.exit("Informe a tarefa ou --arquivo.")
        cmd = [str(ROOT / "iniciar.sh"), "run", "--archived", "--format", "json"]
        if a.modelo:
            cmd += ["--model", a.modelo]
        r = subprocess.run(cmd + [a.tarefa], cwd=ROOT, capture_output=True, text=True, timeout=900)
        linhas = r.stdout.splitlines()
        if a.salvar:
            Path(a.salvar).write_text(r.stdout)
    imprimir(*resumir(eventos(linhas)))


if __name__ == "__main__":
    main()
