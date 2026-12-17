#!/usr/bin/env python3
"""agente init: cria um AGENTS.md inicial no projeto, com o comando de verificação detectado.

Não sobrescreve um AGENTS.md (nem um CLAUDE.md, que o OpenCode também lê) que já exista.

Uso: python3 scripts/agente_init.py [pasta]   (o comando `agente init` chama este script)
"""

import json
import sys
from pathlib import Path

MODELO = Path(__file__).resolve().parent.parent / "modelos" / "AGENTS.modelo.md"


def comando_de_verificacao(pasta: Path) -> str:
    """O comando que verifica o projeto, pelo que existe na pasta (o primeiro que servir)."""
    makefile = pasta / "Makefile"
    if makefile.exists():
        alvos = {linha.split(":", 1)[0].strip() for linha in makefile.read_text(errors="ignore").splitlines()}
        for alvo in ("check", "test"):
            if alvo in alvos:
                return f"`make {alvo}`"
    pacote = pasta / "package.json"
    if pacote.exists():
        try:
            scripts = json.loads(pacote.read_text()).get("scripts") or {}
        except ValueError:
            scripts = {}
        if "test" in scripts:
            return "`npm test`" + (" e `npm run lint`" if "lint" in scripts else "")
    if (pasta / "pyproject.toml").exists() or (pasta / "pytest.ini").exists() or (pasta / "tests").is_dir():
        return "`python3 -m pytest -q`"
    if (pasta / "Cargo.toml").exists():
        return "`cargo test`"
    if (pasta / "go.mod").exists():
        return "`go test ./...`"
    return "(preencha: o comando que roda os testes e o lint)"


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    pasta = Path(argv[0] if argv else ".").resolve()
    if not pasta.is_dir():
        print(f"Pasta não encontrada: {pasta}", file=sys.stderr)
        return 1
    for existente in ("AGENTS.md", "CLAUDE.md"):
        if (pasta / existente).exists():
            print(f"{existente} já existe em {pasta}; nada foi alterado.")
            return 0
    verificacao = comando_de_verificacao(pasta)
    (pasta / "AGENTS.md").write_text(MODELO.read_text().replace("{{VERIFICACAO}}", verificacao))
    print(f"Criei {pasta / 'AGENTS.md'} (verificação: {verificacao}).")
    print("Revise o arquivo e acrescente os comandos do projeto. Depois: agente")
    return 0


if __name__ == "__main__":
    sys.exit(main())
