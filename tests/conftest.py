import json
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "bench"))
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / ".opencode" / "skills" / "mapa-repo" / "scripts"))


def strip_jsonc(texto: str) -> str:
    """Remove comentários // e /* */ (fora de strings) e vírgulas finais, para validar JSONC."""
    saida, i, n, em_string = [], 0, len(texto), False
    while i < n:
        c = texto[i]
        if em_string:
            saida.append(c)
            if c == "\\":
                saida.append(texto[i + 1])
                i += 2
                continue
            if c == '"':
                em_string = False
        elif c == '"':
            em_string = True
            saida.append(c)
        elif texto.startswith("//", i):
            while i < n and texto[i] != "\n":
                i += 1
            continue
        elif texto.startswith("/*", i):
            i = texto.index("*/", i) + 2
            continue
        else:
            saida.append(c)
        i += 1
    return re.sub(r",(\s*[}\]])", r"\1", "".join(saida))


@pytest.fixture(scope="session")
def config():
    return json.loads(strip_jsonc((ROOT / "opencode.jsonc").read_text()))
