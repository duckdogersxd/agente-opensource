#!/usr/bin/env python3
"""Deixa as skills deste repositório disponíveis para outros agentes (Claude Code e outros que leem
~/.claude/skills ou ~/.agents/skills), por links simbólicos: um `agente atualizar` (git pull) já
atualiza todas, sem copiar de novo.

  agente skills                  mostra onde cada skill está exportada
  agente skills exportar         cria os links em ~/.claude/skills e ~/.agents/skills
  agente skills exportar --para claude
  agente skills remover          apaga só os links que apontam para este repositório

O OpenCode também lê essas duas pastas (testado no 2.6.4). Com a mesma skill no projeto e numa
delas, ele mostra uma só ao modelo, então exportar não duplica nada. Uma skill de mesmo nome que já
exista no destino e não seja um link nosso fica como está.
"""

from __future__ import annotations

import argparse
import os
from pathlib import Path

ORIGEM = Path(__file__).resolve().parent.parent / ".opencode" / "skills"
DESTINOS = {"claude": Path("~/.claude/skills"), "agents": Path("~/.agents/skills")}


def skills(origem: Path = ORIGEM) -> list[Path]:
    """As pastas de skill (as que têm SKILL.md), em ordem."""
    return sorted(p for p in origem.iterdir() if (p / "SKILL.md").is_file())


def nosso(link: Path, origem: Path = ORIGEM) -> bool:
    """O caminho é um link para uma skill deste repositório?"""
    if not link.is_symlink():
        return False
    alvo = Path(os.path.realpath(link))
    return alvo.parent == origem.resolve()


def exportar(destino: Path, origem: Path = ORIGEM) -> list[str]:
    """Cria os links que faltam; devolve uma linha por skill dizendo o que aconteceu."""
    destino.mkdir(parents=True, exist_ok=True)
    linhas = []
    for skill in skills(origem):
        link = destino / skill.name
        if nosso(link, origem):
            linhas.append(f"  {skill.name}: já exportada")
        elif link.exists() or link.is_symlink():
            linhas.append(f"  {skill.name}: já existe outra skill com esse nome em {destino}; não mexi")
        else:
            link.symlink_to(skill.resolve(), target_is_directory=True)
            linhas.append(f"  {skill.name}: exportada")
    return linhas


def remover(destino: Path, origem: Path = ORIGEM) -> list[str]:
    """Apaga só os links que apontam para este repositório."""
    if not destino.is_dir():
        return []
    linhas = []
    for link in sorted(destino.iterdir()):
        if nosso(link, origem):
            link.unlink()
            linhas.append(f"  {link.name}: removida")
    return linhas


def situacao(destinos: dict[str, Path], origem: Path = ORIGEM) -> list[str]:
    linhas = []
    for skill in skills(origem):
        onde = [nome for nome, pasta in destinos.items() if nosso(pasta / skill.name, origem)]
        linhas.append(f"  {skill.name}: {', '.join(onde) if onde else 'só neste repositório'}")
    return linhas


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="agente skills", description=__doc__.split("\n\n")[0])
    ap.add_argument("acao", nargs="?", choices=["exportar", "remover"])
    ap.add_argument("--para", default="claude,agents", help="claude, agents ou os dois (padrão)")
    a = ap.parse_args(argv)
    escolhidos = [n.strip() for n in a.para.split(",") if n.strip()]
    if invalidos := [n for n in escolhidos if n not in DESTINOS]:
        ap.error(f"destino desconhecido: {', '.join(invalidos)} (use claude ou agents)")
    destinos = {n: DESTINOS[n].expanduser() for n in escolhidos}

    if a.acao is None:
        print("Skills deste repositório e onde estão exportadas:")
        print("\n".join(situacao({n: p.expanduser() for n, p in DESTINOS.items()})))
        print("Para exportar: agente skills exportar")
        return 0
    for nome, pasta in destinos.items():
        linhas = exportar(pasta) if a.acao == "exportar" else remover(pasta)
        print(f"{pasta} ({nome}):")
        print("\n".join(linhas) if linhas else "  nada a fazer")
    if a.acao == "exportar":
        print("Abra uma sessão nova do outro agente para ele ver as skills.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
