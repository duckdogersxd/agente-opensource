#!/usr/bin/env python3
"""Mapa compacto de um repositório: arquivos e símbolos (classes, funções), com número da linha.

Substitui em parte o LSP, que o OpenCode 2 não tem: dá ao agente uma visão do código inteiro
gastando poucos tokens, para ele saber o que ler antes de abrir arquivos.

Uso:
  python3 .opencode/skills/mapa-repo/scripts/mapa_repo.py                      # repositório atual
  python3 .opencode/skills/mapa-repo/scripts/mapa_repo.py src/ --max-linhas 150
  python3 .opencode/skills/mapa-repo/scripts/mapa_repo.py . --filtro frete     # só arquivos/símbolos com "frete"

Só biblioteca padrão. Python é lido com `ast`; JS/TS, shell, Go e Rust com expressões regulares
(rápido e sem dependências, mas pode perder símbolos escritos de forma incomum).
Nunca abre arquivos de credenciais (.env, chaves, certificados).
"""

import argparse
import ast
import fnmatch
import re
import subprocess
import sys
from pathlib import Path

IGNORAR_PASTAS = {
    ".git",
    "node_modules",
    ".venv",
    "venv",
    "__pycache__",
    "dist",
    "build",
    ".mypy_cache",
    ".pytest_cache",
    ".ruff_cache",
    "target",
    ".next",
    "vendor",
}
SEGREDOS = [".env", ".env.*", "*.pem", "*.key", "*.p12", "*.pfx", "id_rsa*", "id_ed25519*", "*.kdbx", "credentials*"]
TAMANHO_MAXIMO = 300_000  # bytes; arquivos maiores costumam ser gerados

REGEX = {
    (".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs"): [
        re.compile(r"^\s*(?:export\s+)?(?:default\s+)?(?:async\s+)?function\*?\s+(\w+)\s*\(([^)]*)\)?"),
        re.compile(r"^\s*(?:export\s+)?(?:default\s+)?(?:abstract\s+)?class\s+(\w+)()"),
        re.compile(r"^\s*(?:export\s+)?(?:interface|type|enum)\s+(\w+)()"),
        re.compile(r"^\s*export\s+const\s+(\w+)\s*=\s*(?:async\s*)?(?:\(([^)]*)\)|\w+)\s*=>"),
    ],
    (".sh", ".bash"): [re.compile(r"^\s*(?:function\s+)?([A-Za-z_][\w-]*)\s*\(\)()\s*\{?")],
    (".go",): [
        re.compile(r"^func\s+(?:\([^)]*\)\s*)?(\w+)\s*\(([^)]*)\)"),
        re.compile(r"^type\s+(\w+)\s+(?:struct|interface)()"),
    ],
    (".rs",): [
        re.compile(r"^\s*(?:pub(?:\([^)]*\))?\s+)?(?:async\s+)?fn\s+(\w+)\s*(?:<[^>]*>)?\(([^)]*)\)?"),
        re.compile(r"^\s*(?:pub(?:\([^)]*\))?\s+)?(?:struct|enum|trait)\s+(\w+)()"),
    ],
}


def e_segredo(caminho: Path) -> bool:
    return any(fnmatch.fnmatch(caminho.name, p) for p in SEGREDOS)


def listar(raiz: Path) -> list[Path]:
    """Arquivos versionados (git ls-files) ou, fora do git, todos menos as pastas ignoradas."""
    try:
        r = subprocess.run(
            ["git", "-C", str(raiz), "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
            capture_output=True,
            text=True,
            timeout=30,
            check=True,
        )
        arquivos = [raiz / p for p in r.stdout.split("\0") if p]
    except (OSError, subprocess.SubprocessError):
        arquivos = [
            p for p in raiz.rglob("*") if not any(parte in IGNORAR_PASTAS for parte in p.relative_to(raiz).parts)
        ]
    return sorted(
        p
        for p in arquivos
        if p.is_file()
        and not p.is_symlink()
        and not e_segredo(p)
        and not any(parte in IGNORAR_PASTAS for parte in p.relative_to(raiz).parts)
    )


def _args_py(no: ast.AST) -> str:
    a = no.args
    nomes = [x.arg for x in a.posonlyargs + a.args]
    if a.vararg:
        nomes.append("*" + a.vararg.arg)
    nomes += [x.arg for x in a.kwonlyargs]
    if a.kwarg:
        nomes.append("**" + a.kwarg.arg)
    return ", ".join(nomes)


def simbolos_python(texto: str) -> list[tuple[int, str]]:
    try:
        arvore = ast.parse(texto)
    except (SyntaxError, ValueError):
        return []
    out = []
    for no in arvore.body:
        if isinstance(no, (ast.FunctionDef, ast.AsyncFunctionDef)):
            out.append((no.lineno, f"def {no.name}({_args_py(no)})"))
        elif isinstance(no, ast.ClassDef):
            out.append((no.lineno, f"class {no.name}"))
            for m in no.body:
                if isinstance(m, (ast.FunctionDef, ast.AsyncFunctionDef)) and (
                    not m.name.startswith("_") or m.name == "__init__"
                ):
                    out.append((m.lineno, f"  .{m.name}({_args_py(m)})"))
    return out


def simbolos_regex(texto: str, padroes: list[re.Pattern]) -> list[tuple[int, str]]:
    out = []
    for n, linha in enumerate(texto.splitlines(), 1):
        for p in padroes:
            m = p.match(linha)
            if m:
                nome, args = m.group(1), (m.group(2) or "").strip()
                args = re.sub(r"\s+", " ", args)
                if len(args) > 60:
                    args = args[:59].rstrip() + "…"
                out.append((n, f"{nome}({args})" if args else nome))
                break
    return out


def simbolos(caminho: Path) -> list[tuple[int, str]] | None:
    """Lista de (linha, símbolo); None se o arquivo não é de código suportado ou não é texto."""
    sufixo = caminho.suffix.lower()
    padroes = next((v for k, v in REGEX.items() if sufixo in k), None)
    if sufixo != ".py" and padroes is None:
        return None
    try:
        if caminho.stat().st_size > TAMANHO_MAXIMO:
            return None
        texto = caminho.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return None
    return simbolos_python(texto) if sufixo == ".py" else simbolos_regex(texto, padroes)


def mapa(raiz: Path, max_linhas: int = 300, filtro: str = "") -> str:
    raiz = raiz.resolve()
    filtro = filtro.lower()
    linhas, outros = [], []
    for arq in listar(raiz):
        rel = arq.relative_to(raiz).as_posix()
        sims = simbolos(arq)
        if filtro:
            if sims is None:
                if filtro in rel.lower():
                    outros.append(rel)
                continue
            if filtro not in rel.lower():
                sims = [s for s in sims if filtro in s[1].lower()]
                if not sims:
                    continue
        if sims is None:
            outros.append(rel)
            continue
        linhas.append(f"{rel}:")
        linhas += [f"  {n}: {s}" for n, s in sims] or ["  (sem símbolos)"]
    if outros:
        linhas.append("Outros arquivos: " + ", ".join(outros))
    if len(linhas) > max_linhas:
        corte = len(linhas) - max_linhas
        linhas = linhas[:max_linhas] + [
            f"... mais {corte} linhas cortadas. Rode de novo numa subpasta ou com --filtro <palavra>."
        ]
    return "\n".join(linhas)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("pasta", nargs="?", default=".")
    ap.add_argument("--max-linhas", type=int, default=300, help="limite de linhas da saída (padrão 300)")
    ap.add_argument("--filtro", default="", help="mostra só arquivos ou símbolos que contêm este texto")
    a = ap.parse_args(argv)
    raiz = Path(a.pasta)
    if not raiz.is_dir():
        print(f"Pasta não encontrada: {raiz}", file=sys.stderr)
        return 1
    print(mapa(raiz, max(10, a.max_linhas), a.filtro))
    return 0


if __name__ == "__main__":
    sys.exit(main())
