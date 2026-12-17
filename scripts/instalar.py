#!/usr/bin/env python3
"""Instala o comando `agente` e prepara a pasta de chaves (o `make install` chama este script).

- Confere o que o agente precisa: OpenCode 2, Node 18+ (instala o OpenCode), git; e o bwrap (opcional,
  para o modo privado sem rede).
- Cria ~/.config/agente-chaves/ (700) e, se ainda não houver, o .env a partir do .env.example
  (600), para você preencher. Nunca lê nem mostra valores de chaves.
- Cria o link ~/.local/bin/agente -> scripts/agente deste repositório. Não substitui um `agente`
  que não seja deste repositório.

Uso:
  python3 scripts/instalar.py             # instala (pode rodar de novo: não estraga nada)
  python3 scripts/instalar.py --remover   # tira o link ~/.local/bin/agente (as chaves ficam)
"""

import argparse
import os
import re
import shutil
import stat
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LANCADOR = ROOT / "scripts" / "agente"


def versao(cmd: list[str]) -> tuple[int, ...] | None:
    """Versão numérica que o comando imprime (ex.: "opencode v2.5.1" -> (2, 5, 1)), ou None."""
    if not shutil.which(cmd[0]):
        return None
    try:
        saida = subprocess.run(cmd, capture_output=True, text=True, timeout=20).stdout
    except (OSError, subprocess.TimeoutExpired):
        return None
    m = re.search(r"(\d+)\.(\d+)(?:\.(\d+))?", saida)
    return tuple(int(x) for x in m.groups() if x is not None) if m else None


def conferir_dependencias() -> list[tuple[bool, str]]:
    """(ok, mensagem) para cada dependência; as obrigatórias que faltam viram ok=False."""
    itens = []
    oc = versao(["opencode", "--version"])
    itens.append((bool(oc and oc >= (2,)), f"OpenCode {'.'.join(map(str, oc))}" if oc else "OpenCode não encontrado"))
    node = versao(["node", "--version"])
    itens.append(
        (
            bool(node and node >= (18,)),
            f"Node {'.'.join(map(str, node))}" if node else "Node não encontrado (precisa do 18 ou mais novo)",
        )
    )
    itens.append((bool(shutil.which("git")), "git" if shutil.which("git") else "git não encontrado"))
    bwrap = shutil.which("bwrap")
    itens.append(
        (True, "bwrap (modo privado sem rede)" if bwrap else "bwrap ausente: opcional, só para o modo privado sem rede")
    )
    return itens


def preparar_chaves(pasta: Path) -> str:
    pasta.mkdir(parents=True, exist_ok=True)
    pasta.chmod(stat.S_IRWXU)
    env = pasta / ".env"
    if env.exists():
        env.chmod(stat.S_IRUSR | stat.S_IWUSR)
        return f"{env} já existe (não foi alterado)"
    shutil.copyfile(ROOT / ".env.example", env)
    env.chmod(stat.S_IRUSR | stat.S_IWUSR)
    return f"criei {env} a partir do .env.example: preencha ao menos uma chave"


def instalar_link(bin_dir: Path) -> tuple[bool, str]:
    bin_dir.mkdir(parents=True, exist_ok=True)
    link = bin_dir / "agente"
    if link.is_symlink() and link.resolve() == LANCADOR.resolve():
        return True, f"{link} já aponta para este repositório"
    if link.exists() or link.is_symlink():
        return False, f"{link} já existe e não é deste repositório; não mexi (remova-o e rode de novo)"
    link.symlink_to(LANCADOR)
    return True, f"criei {link} -> {LANCADOR}"


def remover_link(bin_dir: Path) -> str:
    link = bin_dir / "agente"
    if link.is_symlink() and link.resolve() == LANCADOR.resolve():
        link.unlink()
        return f"removi {link} (a pasta de chaves continua onde está)"
    return f"{link} não é deste repositório (ou não existe); nada removido"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--remover", action="store_true", help="tira o link ~/.local/bin/agente")
    a = ap.parse_args(argv)
    home = Path(os.environ.get("HOME", str(Path.home())))
    bin_dir = home / ".local" / "bin"
    if a.remover:
        print(remover_link(bin_dir))
        return 0

    print("Dependências:")
    faltando = False
    for ok, msg in conferir_dependencias():
        print(f"  [{'ok' if ok else 'FALTA'}] {msg}")
        faltando |= not ok
    chaves = Path(os.environ.get("AGENTE_CHAVES_DIR") or home / ".config" / "agente-chaves")
    print(f"Chaves: {preparar_chaves(chaves)}")
    ok_link, msg = instalar_link(bin_dir)
    print(f"Comando: {msg}")
    if str(bin_dir) not in os.environ.get("PATH", "").split(os.pathsep):
        print(f'  {bin_dir} não está no PATH: acrescente ao ~/.bashrc: export PATH="$HOME/.local/bin:$PATH"')
    if faltando:
        print("\nInstale o que falta (OpenCode: npm install -g @opencode/cli) e rode `make install` de novo.")
        return 1
    print("\nPronto. Próximos passos:\n  1. preencha as chaves no .env acima\n  2. agente modelos   (confere)")
    print("  3. cd <seu projeto> && agente init && agente")
    return 0 if ok_link else 1


if __name__ == "__main__":
    sys.exit(main())
