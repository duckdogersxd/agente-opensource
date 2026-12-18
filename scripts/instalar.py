#!/usr/bin/env python3
"""Instala o comando `agente`, o OpenCode e a pasta de chaves (o ./instalar.sh chama este script).

- Confere o que o agente precisa: git (obrigatório) e bwrap (recomendado, isola o terminal do agente).
- Instala o OpenCode na versão testada (VERSAO_OPENCODE): no Linux, baixa o binário oficial do GitHub
  e confere o SHA-256 antes de usar; se o OpenCode veio do npm, atualiza pelo npm. Antes de trocar uma
  versão já instalada, copia o banco de sessões e recusa se houver um OpenCode aberto (a versão nova
  migra o banco na primeira execução, e as migrações não voltam).
- Cria ~/.config/agente-chaves/ (700) e, se ainda não houver, o .env a partir do .env.example (600).
  Nunca lê nem mostra valores de chaves (para preencher: `agente configurar`).
- Cria o link ~/.local/bin/agente -> scripts/agente deste repositório. Não substitui um `agente`
  que não seja deste repositório.

Uso:
  python3 scripts/instalar.py                       # instala (pode rodar de novo: não estraga nada)
  python3 scripts/instalar.py --remover             # tira o link ~/.local/bin/agente (as chaves ficam)
  python3 scripts/instalar.py --atualizar-opencode  # só o OpenCode
"""

import argparse
import hashlib
import io
import os
import platform
import re
import shutil
import sqlite3
import stat
import subprocess
import sys
import tarfile
import urllib.request
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LANCADOR = ROOT / "scripts" / "agente"
# Versão em que os plugins (ganchos sem documentação), a compactação e o make resiliencia foram
# testados. Atualize junto com ci/opencode/package.json (a CI roda a resiliência nela) e BINARIOS.
VERSAO_OPENCODE = "2.6.4"
# Binários oficiais (github.com/anomalyco/opencode/releases) e o SHA-256 publicado pelo GitHub.
BINARIOS = {
    "x86_64": ("opencode-linux-x64.tar.gz", "df2551f1e95cb7f2a2582643303693faf09d0cda16689d5f9f7b1ff380bdd170"),
    "aarch64": ("opencode-linux-arm64.tar.gz", "14416c34a8b777a9f4f1631eb17b6c4d075c0c7b9a715d45eb7782217437af19"),
}
URL_BINARIO = "https://github.com/anomalyco/opencode/releases/download/v{versao}/{arquivo}"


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
    git = shutil.which("git")
    itens = [(bool(git), "git" if git else "git não encontrado (sudo apt install git)")]
    bwrap = shutil.which("bwrap")
    itens.append(
        (
            True,
            "bwrap (isola o terminal do agente)"
            if bwrap
            else "bwrap ausente: recomendado (sudo apt install bubblewrap); sem ele o terminal do agente não fica isolado",
        )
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
    return f"criei {env} (preencha com: agente configurar)"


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


def _baixar(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "agente-opensource-instalador"})
    with urllib.request.urlopen(req, timeout=300) as r:
        return r.read()


def baixar_opencode(bin_dir: Path, maquina: str, baixar=_baixar) -> Path:
    """Baixa o binário oficial, confere o SHA-256 e o põe em bin_dir/opencode (troca atômica)."""
    if maquina not in BINARIOS:
        raise RuntimeError(f"processador {maquina} sem binário do OpenCode; instale com npm install -g @opencode/cli")
    arquivo, sha = BINARIOS[maquina]
    dados = baixar(URL_BINARIO.format(versao=VERSAO_OPENCODE, arquivo=arquivo))
    if hashlib.sha256(dados).hexdigest() != sha:
        raise RuntimeError("o arquivo baixado não confere com o SHA-256 esperado; nada foi instalado")
    with tarfile.open(fileobj=io.BytesIO(dados), mode="r:gz") as tar:
        membro = next((m for m in tar.getmembers() if m.isfile() and Path(m.name).name == "opencode"), None)
        if membro is None:
            raise RuntimeError("o pacote do OpenCode não tem o executável esperado")
        conteudo = tar.extractfile(membro).read()
    bin_dir.mkdir(parents=True, exist_ok=True)
    destino = bin_dir / "opencode"
    temporario = bin_dir / ".opencode.novo"
    temporario.write_bytes(conteudo)
    temporario.chmod(0o755)
    temporario.replace(destino)
    return destino


def instalar_opencode(home: Path) -> int:
    """Deixa o OpenCode na versão testada. 0 se ficou (ou já estava), 1 se não deu."""
    atual = versao(["opencode", "--version"])
    atual_txt = ".".join(map(str, atual)) if atual else ""
    if atual_txt == VERSAO_OPENCODE:
        print(f"OpenCode: já está no {VERSAO_OPENCODE}.")
        return 0
    caminho = shutil.which("opencode")
    if atual:  # trocar de versão: nada aberto e o banco copiado
        ps = subprocess.run(["ps", "-eo", "pid=,args="], capture_output=True, text=True).stdout
        if pids := processos_do_opencode(ps):
            print(f"Há OpenCode aberto (PID {', '.join(pids)}). Feche as sessões e rode de novo: a versão nova")
            print(
                "migra o banco de sessões na primeira execução, e uma sessão antiga aberta continuaria escrevendo nele."
            )
            return 1
        dados = Path(os.environ.get("XDG_DATA_HOME") or home / ".local" / "share") / "opencode"
        if copia := copiar_banco(dados, atual_txt):
            print(f"Cópia do banco de sessões: {copia} ({copia.stat().st_size // 2**20} MB)")
    print(f"Instalando o OpenCode {VERSAO_OPENCODE}{f' (era {atual_txt})' if atual else ''}...")
    if caminho and "node_modules" in str(Path(caminho).resolve()):  # veio do npm: continua pelo npm
        r = subprocess.run(["npm", "install", "-g", f"@opencode/cli@{VERSAO_OPENCODE}", "--no-fund", "--no-audit"])
        if r.returncode != 0:
            print("A instalação pelo npm falhou; o banco não foi tocado.")
            return 1
    elif platform.system() == "Linux":
        try:
            destino = baixar_opencode(home / ".local" / "bin", platform.machine())
        except (OSError, RuntimeError) as erro:
            print(f"Não consegui instalar o OpenCode: {erro}")
            return 1
        print(f"OpenCode instalado em {destino} (SHA-256 conferido).")
    else:
        print(f"Instale o OpenCode {VERSAO_OPENCODE} com: npm install -g @opencode/cli@{VERSAO_OPENCODE}")
        return 1
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--remover", action="store_true", help="tira o link ~/.local/bin/agente")
    ap.add_argument("--atualizar-opencode", action="store_true", help=f"instala o OpenCode {VERSAO_OPENCODE}")
    a = ap.parse_args(argv)
    home = Path(os.environ.get("HOME", str(Path.home())))
    bin_dir = home / ".local" / "bin"
    if a.atualizar_opencode:
        return instalar_opencode(home)
    if a.remover:
        print(remover_link(bin_dir))
        return 0

    print("Dependências:")
    faltando = False
    for ok, msg in conferir_dependencias():
        print(f"  [{'ok' if ok else 'FALTA'}] {msg}")
        faltando |= not ok
    if faltando:
        print("\nInstale o que falta e rode de novo.")
        return 1
    chaves = Path(os.environ.get("AGENTE_CHAVES_DIR") or home / ".config" / "agente-chaves")
    print(f"Chaves: {preparar_chaves(chaves)}")
    ok_link, msg = instalar_link(bin_dir)
    print(f"Comando: {msg}")
    ok_opencode = os.environ.get("AGENTE_SEM_OPENCODE") == "1" or instalar_opencode(home) == 0
    if str(bin_dir) not in os.environ.get("PATH", "").split(os.pathsep):
        print(f"  {bin_dir} ainda não está no PATH deste terminal: feche e abra o terminal.")
    if not (ok_link and ok_opencode):
        return 1
    print("\nPronto. Próximo passo: agente configurar   (cria as contas gratuitas e guarda as chaves)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
