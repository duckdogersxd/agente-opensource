#!/usr/bin/env python3
"""Compara modelos na mesma tarefa, cada um no seu git worktree, e mostra qual se saiu melhor.

Para cada modelo: cria um worktree com uma branch própria a partir do HEAD do projeto, roda o
agente nele (pelo ./iniciar.sh, com a configuração e as permissões do projeto, sem --auto), depois
roda o comando de verificação e mede o diff. Os modelos rodam em paralelo (de provedores
diferentes, cada um gasta a sua cota). No fim, você escolhe o vencedor e faz o merge da branch dele.

  python3 bench/comparar.py "adicione --json ao relatório" \\
      --modelos opencode/deepseek-v4.1-flash-free,cerebras/qwen-3.8-27b --verificar "make check"
  agente comparar "..." --modelos a,b --verificar "npm test"      # o mesmo, pelo comando agente
  python3 bench/comparar.py --limpar 20261216-2230                 # apaga worktrees e branches

O que fica fora do git (.venv, node_modules) entra em cada worktree por link simbólico, para o
agente e a verificação acharem as ferramentas. Mudanças não commitadas do projeto NÃO entram nos
worktrees (eles saem do HEAD).
"""

import argparse
import concurrent.futures
import contextlib
import datetime
import os
import re
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from benchmark_agente import eventos, resumir, texto_final  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
CACHE = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "agente-opensource" / "comparar"
LIGAR = (".venv", "node_modules")  # pastas fora do git que o agente e a verificação costumam precisar
# Resíduos de execução que não fazem parte da solução, mesmo sem .gitignore no projeto.
RESIDUOS = ("**/__pycache__/**", "**/.pytest_cache/**", "**/.ruff_cache/**", "**/*.pyc")


def git(*args: str, cwd: Path, check: bool = True) -> str:
    r = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, timeout=120)
    if check and r.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)}: {r.stderr.strip()}")
    return r.stdout.strip()


def apelido(modelo: str) -> str:
    """Nome curto e seguro para pasta e branch: 'opencode/deepseek-v4.1-flash-free' -> 'deepseek-v4.1-flash-free'."""
    nome = modelo.rsplit("/", 1)[-1]
    return re.sub(r"[^A-Za-z0-9._-]+", "-", nome).strip("-.") or "modelo"


def criar_worktrees(projeto: Path, modelos: list[str], rodada: str, base: Path = CACHE) -> dict[str, Path]:
    """Um worktree e uma branch comparar/<rodada>/<apelido> por modelo, a partir do HEAD."""
    pastas = {}
    usados: set[str] = set()
    for modelo in modelos:
        nome = apelido(modelo)
        while nome in usados:  # dois modelos com o mesmo nome final
            nome += "-2"
        usados.add(nome)
        pasta = base / rodada / nome
        pasta.parent.mkdir(parents=True, exist_ok=True)
        git("worktree", "add", "-q", "-b", f"comparar/{rodada}/{nome}", str(pasta), "HEAD", cwd=projeto)
        for item in LIGAR:
            origem = projeto / item
            if origem.is_dir() and not (pasta / item).exists():
                (pasta / item).symlink_to(origem)
        pastas[modelo] = pasta
    return pastas


def limpar(projeto: Path, rodada: str, base: Path = CACHE) -> list[str]:
    """Remove os worktrees e as branches de uma rodada. Devolve o que foi removido."""
    removidos = []
    for linha in git("worktree", "list", "--porcelain", cwd=projeto).splitlines():
        if linha.startswith("worktree ") and Path(linha[9:]).parent == base / rodada:
            git("worktree", "remove", "--force", linha[9:], cwd=projeto)
            removidos.append(linha[9:])
    for branch in git(
        "branch", "--list", f"comparar/{rodada}/*", "--format=%(refname:short)", cwd=projeto
    ).splitlines():
        git("branch", "-D", branch, cwd=projeto)
        removidos.append(branch)
    (base / rodada / "relatorio.md").unlink(missing_ok=True)
    with contextlib.suppress(OSError):  # só some se ficou vazia (nada além do que a rodada criou)
        (base / rodada).rmdir()
    return removidos


def registrar(pasta: Path, modelo: str, base: str) -> dict:
    """Faz commit do que o modelo mudou na branch dele (para o merge trazer a solução) e mede o diff
    em relação ao ponto de partida: arquivos, linhas + e − (sem os links de LIGAR)."""
    fora = [f":(exclude){item}" for item in LIGAR] + [f":(exclude,glob){r}" for r in RESIDUOS]
    git("add", "-A", "--", ".", *fora, cwd=pasta)
    if git("diff", "--cached", "--name-only", cwd=pasta):
        identidade = (
            []
            if git("config", "user.email", cwd=pasta, check=False)
            else ["-c", "user.name=agente-opensource", "-c", "user.email=agente@localhost"]
        )
        git(*identidade, "commit", "-q", "--no-verify", "-m", f"comparar: solução de {modelo}", cwd=pasta)
    stat = git("diff", "--numstat", base, "HEAD", cwd=pasta)
    arquivos = mais = menos = 0
    for linha in stat.splitlines():
        a, r, _ = linha.split("\t", 2)
        arquivos += 1
        mais += int(a) if a.isdigit() else 0
        menos += int(r) if r.isdigit() else 0
    return {"arquivos": arquivos, "mais": mais, "menos": menos}


def verificar(pasta: Path, comando: str | None, timeout: int) -> tuple[bool | None, str]:
    if not comando:
        return None, ""
    # As mesmas ferramentas que o agente teve (o iniciar.sh põe o .venv deste repositório no PATH).
    env = dict(os.environ)
    if (ROOT / ".venv" / "bin").is_dir():
        env["PATH"] = f"{ROOT / '.venv' / 'bin'}{os.pathsep}{env.get('PATH', '')}"
    try:
        # O comando vem do usuário na linha de comando (como um alvo do make), nunca do modelo.
        r = subprocess.run(  # noqa: S602
            comando, shell=True, cwd=pasta, env=env, capture_output=True, text=True, timeout=timeout
        )
    except subprocess.TimeoutExpired:
        return False, "tempo esgotado"
    ultimas = [linha for linha in (r.stdout + r.stderr).splitlines() if linha.strip()][-1:] or [""]
    return r.returncode == 0, ultimas[0][:120]


def rodar_modelo(modelo: str, pasta: Path, tarefa: str, comando: str | None, timeout: int) -> dict:
    env = {**os.environ, "AGENTE_PROJETO": str(pasta)}
    base = git("rev-parse", "HEAD", cwd=pasta)
    inicio = time.monotonic()
    erro = ""
    try:
        r = subprocess.run(
            [str(ROOT / "iniciar.sh"), "run", "--archived", "--format", "json", "--model", modelo, tarefa],
            env=env,
            capture_output=True,
            text=True,
            timeout=timeout,
        )
        saida = r.stdout
        if r.returncode != 0:
            erro = f"o agente terminou com código {r.returncode}"
    except subprocess.TimeoutExpired as e:
        saida = e.stdout.decode(errors="replace") if isinstance(e.stdout, bytes) else (e.stdout or "")
        erro = "tempo esgotado"
    segundos = time.monotonic() - inicio
    evts = list(eventos(saida.splitlines()))
    _, passos = resumir(evts)
    diff = registrar(pasta, modelo, base)  # antes da verificação, que gera __pycache__ e afins
    ok, detalhe = verificar(pasta, comando, timeout)
    return {
        "modelo": modelo,
        "pasta": str(pasta),
        "branch": git("branch", "--show-current", cwd=pasta),
        "verificacao": ok,
        "detalhe": erro or detalhe,
        "segundos": round(segundos),
        "passos": len(passos),
        "tokens": sum(p[0] + p[1] + p[2] + p[3] for p in passos),
        "resposta": texto_final(evts)[-300:],
        **diff,
    }


def tabela(resultados: list[dict]) -> str:
    def marca(v):
        return "—" if v is None else ("✅" if v else "❌")

    linhas = [
        "| Modelo | Verificação | Tempo | Passos | Tokens | Diff | Branch | Detalhe |",
        "|---|:-:|---:|---:|---:|---|---|---|",
    ]
    for r in resultados:
        linhas.append(
            f"| {r['modelo']} | {marca(r['verificacao'])} | {r['segundos']} s | {r['passos']} | {r['tokens']} | "
            f"{r['arquivos']} arq. +{r['mais']} −{r['menos']} | `{r['branch']}` | {r['detalhe']} |"
        )
    return "\n".join(linhas)


def ordenar(resultados: list[dict]) -> list[dict]:
    """Quem passou na verificação primeiro; depois o menor diff (menos risco) e o mais rápido."""
    return sorted(resultados, key=lambda r: (r["verificacao"] is not True, r["mais"] + r["menos"], r["segundos"]))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("tarefa", nargs="?", help="o pedido ao agente, igual para todos os modelos")
    ap.add_argument("--modelos", default="", help="provedor/modelo separados por vírgula (2 ou mais)")
    ap.add_argument("--verificar", help='comando que diz se a solução serve (ex.: "make check")')
    ap.add_argument("--projeto", type=Path, default=Path.cwd(), help="repositório git (padrão: a pasta atual)")
    ap.add_argument("--timeout", type=int, default=900, help="segundos por modelo (padrão 900)")
    ap.add_argument("--limpar", metavar="RODADA", help="remove os worktrees e as branches de uma rodada")
    a = ap.parse_args(argv)
    projeto = Path(git("rev-parse", "--show-toplevel", cwd=a.projeto.resolve()))

    if a.limpar:
        removidos = limpar(projeto, a.limpar)
        print("\n".join(f"removido: {r}" for r in removidos) or "nada a remover")
        return 0
    modelos = [m.strip() for m in a.modelos.split(",") if m.strip()]
    if not a.tarefa or len(modelos) < 2:
        ap.error("informe a tarefa e pelo menos dois modelos em --modelos")
    if git("status", "--porcelain", cwd=projeto):
        print("Aviso: há mudanças não commitadas; os worktrees saem do HEAD e não as incluem.")

    rodada = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    pastas = criar_worktrees(projeto, modelos, rodada)
    print(f"Rodada {rodada}: {len(modelos)} modelos em paralelo em {CACHE / rodada}", flush=True)
    with concurrent.futures.ThreadPoolExecutor(max_workers=len(modelos)) as ex:
        futuros = {ex.submit(rodar_modelo, m, p, a.tarefa, a.verificar, a.timeout): m for m, p in pastas.items()}
        resultados = []
        for f in concurrent.futures.as_completed(futuros):
            r = f.result()
            print(f"  {r['modelo']}: {r['segundos']} s, verificação {r['verificacao']}", flush=True)
            resultados.append(r)

    resultados = ordenar(resultados)
    relatorio = f"# Comparação {rodada}\n\nTarefa: {a.tarefa}\n\n{tabela(resultados)}\n"
    (CACHE / rodada / "relatorio.md").write_text(relatorio)
    print("\n" + tabela(resultados))
    melhor = resultados[0]
    print(f"\nVer o diff:  git -C {projeto} diff HEAD...{melhor['branch']}")
    print(f"Ficar com ele:  git -C {projeto} merge {melhor['branch']}")
    print(f"Apagar a rodada:  python3 {ROOT / 'bench/comparar.py'} --projeto {projeto} --limpar {rodada}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
