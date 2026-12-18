#!/usr/bin/env python3
"""Acompanha o catálogo de modelos gratuitos do OpenCode, que muda toda semana.

O ./iniciar.sh já busca o catálogo a cada abertura (para conferir os modelos das camadas) e passa o
arquivo para cá. Este script guarda a lista dos modelos gratuitos em
~/.local/state/agente-opensource/catalogo.json e, quando ela muda, avisa numa linha o que entrou e o
que saiu, com o comando do benchmark de agente para avaliar os novos. Na primeira vez só guarda.

Gratuito aqui: os `-free` do OpenCode Zen e do AIHubMix, os `:free` do OpenRouter e do Kilo, tudo da NVIDIA, da Cerebras e do
Groq, os Flash e Gemma do Google AI Studio e os `glm-4.x-flash` da Z.AI (os `-flashx` e o `glm-5.3-flash` são pagos).
O catálogo depende das chaves preenchidas: tirar uma chave faz os modelos daquele provedor "saírem".

Uso:
  make catalogo                                   # lista tudo, marcando o que é novo
  python3 scripts/catalogo.py --arquivo <saída de opencode models> [--detalhe]
"""

import argparse
import json
import os
import sys
from datetime import datetime
from pathlib import Path

ESTADO = Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local" / "state") / "agente-opensource"
PROVEDORES_GRATUITOS = ("nvidia", "cerebras", "groq")
CAMADAS = {
    "OPENCODE_STRONG_MODEL": "advisor",
    "OPENCODE_MODEL": "execução",
    "OPENCODE_FAST_MODEL": "rápido",
    "OPENCODE_SMALL_MODEL": "títulos",
    "OPENCODE_COMPACTION_MODEL": "resumos",
    "OPENCODE_AUX_MODEL": "auxiliar",
}


def gratuito(modelo: str) -> bool:
    provedor, _, nome = modelo.partition("/")
    if provedor == "opencode":
        return nome.endswith("-free")
    if provedor in ("openrouter", "kilo"):
        return nome.endswith((":free", "/free", "-free"))
    if provedor == "aihubmix":
        return nome.endswith("-free")
    if provedor == "google":
        return "flash" in nome or nome.startswith("gemma")
    if provedor == "zai":
        # Só os GLM 4.x Flash são gratuitos; o glm-5.3-flash custa US$ 0,15/milhão (models.dev, 12/2026).
        return nome.startswith("glm-4.") and nome.endswith("-flash")
    return provedor in PROVEDORES_GRATUITOS


def modelos_gratuitos(saida: str) -> list[str]:
    return sorted({linha.strip() for linha in saida.splitlines() if "/" in linha and gratuito(linha.strip())})


def ler_anterior(arquivo: Path) -> dict | None:
    try:
        dados = json.loads(arquivo.read_text())
        return dados if isinstance(dados.get("modelos"), list) else None
    except (OSError, ValueError, AttributeError):
        return None


def comparar(anterior: list[str], atual: list[str]) -> tuple[list[str], list[str]]:
    a, b = set(anterior), set(atual)
    return sorted(b - a), sorted(a - b)


def _lista(nomes: list[str], limite: int = 5) -> str:
    extra = f" e mais {len(nomes) - limite}" if len(nomes) > limite else ""
    return ", ".join(nomes[:limite]) + extra


def aviso(novos: list[str], saiu: list[str], desde: str) -> str:
    """Uma linha para a abertura do agente; vazia se nada mudou."""
    if not novos and not saiu:
        return ""
    partes = []
    if novos:
        partes.append(f"novos: {_lista(novos)}")
    if saiu:
        partes.append(f"saíram: {_lista(saiu)}")
    linha = f"(catálogo gratuito mudou desde {desde}; {'; '.join(partes)}"
    if novos:
        # O benchmark de agente roda pelo OpenCode: vale também para os gratuitos do Zen.
        linha += f"; avalie com: python3 bench/benchmark_agente.py --modelos {','.join(novos[:3])}"
    return linha + ")"


def detalhe(atual: list[str], novos: list[str], camadas: dict[str, str]) -> str:
    usados = {}
    for var, nome in CAMADAS.items():
        if modelo := camadas.get(var):
            usados.setdefault(modelo, []).append(nome)
    linhas, provedor = [], None
    for m in atual:
        p = m.split("/", 1)[0]
        if p != provedor:
            provedor = p
            linhas.append(f"\n{p}:")
        marcas = (["NOVO"] if m in novos else []) + [f"camada {c}" for c in usados.get(m, [])]
        linhas.append(f"  {m}" + (f"  [{', '.join(marcas)}]" if marcas else ""))
    fora = [
        f"  {m} ({', '.join(c)})" for m, c in usados.items() if m and m not in atual and not m.startswith("kaggle/")
    ]
    if fora:
        linhas += ["", "Camadas com modelo fora da lista gratuita:", *fora]
    return f"{len(atual)} modelos gratuitos no catálogo:" + "\n".join(linhas)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--arquivo", required=True, help="saída de `opencode models --standalone`")
    ap.add_argument("--detalhe", action="store_true", help="lista todos os modelos gratuitos")
    a = ap.parse_args(argv)
    try:
        atual = modelos_gratuitos(Path(a.arquivo).read_text())
    except OSError:
        return 0
    if not atual:  # catálogo vazio: opencode falhou ou nenhuma chave; não apaga o histórico
        return 0
    arquivo = ESTADO / "catalogo.json"
    anterior = ler_anterior(arquivo)
    novos, saiu = comparar(anterior["modelos"], atual) if anterior else ([], [])
    if a.detalhe:
        print(detalhe(atual, novos, dict(os.environ)))
    if anterior and (linha := aviso(novos, saiu, anterior.get("data", "?"))):
        print(linha)
    if not anterior or novos or saiu:
        ESTADO.mkdir(parents=True, exist_ok=True)
        arquivo.write_text(json.dumps({"data": f"{datetime.now():%d/%m/%Y}", "modelos": atual}, indent=1) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
