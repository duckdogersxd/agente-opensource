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
  python3 scripts/instalar.py --atualizar-opencode
      # instala a versão do OpenCode testada com este repositório (VERSAO_OPENCODE), depois de
      # copiar o banco de sessões; recusa se houver um OpenCode aberto (a versão nova migra o banco
      # na primeira execução, e as migrações não voltam)
"""

import argparse
import os
import re
import shutil
import sqlite3
import stat
import subprocess
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LANCADOR = ROOT / "scripts" / "agente"
# Versão em que os plugins (ganchos sem documentação), a compactação e o make resiliencia foram
# testados. Atualize junto com ci/opencode/package.json (a CI roda a resiliência nela).
VERSAO_OPENCODE = "2.6.4"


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
    testada = tuple(int(x) for x in VERSAO_OPENCODE.split("."))
    if oc:
        msg = f"OpenCode {'.'.join(map(str, oc))}"
        if oc < testada:
            msg += f" (testado com o {VERSAO_OPENCODE}: make atualizar-opencode)"
    else:
        msg = "OpenCode não encontrado"
    itens.append((bool(oc and oc >= (2,)), msg))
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


def processos_do_opencode(listagem: str) -> list[str]:
    """PIDs dos OpenCode abertos, a partir de `ps -eo pid=,args=` (ignora o opencode-pty e afins)."""
    pids = []
    for linha in listagem.splitlines():
        partes = linha.split(None, 2)
        if len(partes) >= 2 and Path(partes[1]).name in ("opencode", "opencode.exe"):
            pids.append(partes[0])
    return pids


def copiar_banco(dados: Path, versao_atual: str) -> Path | None:
    """Cópia consistente do opencode.db (API de backup do SQLite, segura com o WAL). None sem banco."""
    banco = dados / "opencode.db"
    if not banco.exists():
        return None
    destino = dados / "backup" / f"opencode-{versao_atual}-{datetime.now():%Y%m%d-%H%M%S}.db"
    destino.parent.mkdir(parents=True, exist_ok=True)
    origem = sqlite3.connect(f"file:{banco}?mode=ro", uri=True)
    copia = sqlite3.connect(destino)
    try:
        origem.backup(copia)
    finally:
        copia.close()
        origem.close()
    destino.chmod(stat.S_IRUSR | stat.S_IWUSR)
    return destino


def atualizar_opencode(home: Path) -> int:
    atual = versao(["opencode", "--version"])
    atual_txt = ".".join(map(str, atual)) if atual else "nenhuma"
    if atual_txt == VERSAO_OPENCODE:
        print(f"O OpenCode já está no {VERSAO_OPENCODE}.")
        return 0
    if not shutil.which("npm"):
        print("npm não encontrado: instale o Node 18+ e rode de novo.")
        return 1
    ps = subprocess.run(["ps", "-eo", "pid=,args="], capture_output=True, text=True).stdout
    if pids := processos_do_opencode(ps):
        print(f"Há OpenCode aberto (PID {', '.join(pids)}). Feche as sessões e rode de novo: a versão nova")
        print("migra o banco de sessões na primeira execução, e uma sessão antiga aberta continuaria escrevendo nele.")
        return 1
    dados = Path(os.environ.get("XDG_DATA_HOME") or home / ".local" / "share") / "opencode"
    if copia := copiar_banco(dados, atual_txt):
        print(f"Cópia do banco de sessões: {copia} ({copia.stat().st_size // 2**20} MB)")
    print(f"Instalando o OpenCode {VERSAO_OPENCODE} (era {atual_txt})...")
    r = subprocess.run(["npm", "install", "-g", f"@opencode/cli@{VERSAO_OPENCODE}", "--no-fund", "--no-audit"])
    nova = versao(["opencode", "--version"])
    if r.returncode != 0 or ".".join(map(str, nova or ())) != VERSAO_OPENCODE:
        print("A instalação falhou; o banco não foi tocado (a cópia acima fica de reserva).")
        return 1
    print(
        f"Pronto: OpenCode {VERSAO_OPENCODE}. Para voltar: npm install -g @opencode/cli@{atual_txt} e restaure a cópia."
    )
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--remover", action="store_true", help="tira o link ~/.local/bin/agente")
    ap.add_argument("--atualizar-opencode", action="store_true", help=f"instala o OpenCode {VERSAO_OPENCODE}")
    a = ap.parse_args(argv)
    home = Path(os.environ.get("HOME", str(Path.home())))
    if a.atualizar_opencode:
        return atualizar_opencode(home)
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
