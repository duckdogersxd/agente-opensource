#!/usr/bin/env python3
"""Testa o harness em situações difíceis de provocar com provedores reais: 429 e compactação.

Roda o OpenCode de verdade (pelo ./iniciar.sh, com os plugins e a configuração do projeto) contra
o bench/provedor_falso.py, um servidor local que segue um roteiro: ler o README.md e responder
CONCLUIDO. Não usa rede nem chave, não gasta cota e dá o mesmo resultado sempre.

  normal          o roteiro sem incidentes (base de tempo)
  429             o provedor recusa a primeira chamada: o retry-429 espera 15 s e segue
  429-duplo       recusa as duas primeiras: esperas de 15 e 30 s
  compactacao     o primeiro passo declara 50 mil tokens (corte em 36 mil): resume e segue
  resumo-invalido o resumo não segue o modelo de títulos do OpenCode: a compactação falha
                  (comportamento do OpenCode 2.5.1 e 2.6.4 que vale conhecer; ver docs/contexto.md)
  repeticao       o modelo lê o mesmo arquivo 3 vezes seguidas: o plugin repeticao anexa o
                  lembrete ao 3º resultado, e o modelo o recebe
  reserva         o modelo principal está sem cota: o agente run continua a mesma sessão no
                  modelo de reserva (scripts/run_reserva.py) e conclui
  poda            8 leituras de um arquivo grande enchem o contexto além de 40%: o plugin poda
                  corta as saídas antigas no pedido, e o modelo as recebe cortadas

A CI roda este teste no OpenCode fixado em ci/opencode (job "Resiliência no OpenCode real").

Grava em bench/resultados/resiliencia-*.md|json.

Uso:
  python3 bench/resiliencia.py
  python3 bench/resiliencia.py --cenarios 429,compactacao
"""

import argparse
import datetime
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from provedor_falso import RESPOSTA_FINAL, Provedor, servidor  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
RESULTADOS = ROOT / "bench" / "resultados"
MODELO = "falso/agente"
MODELO_RESERVA = "falso/reserva"
CONTEXTO = 60_000  # corte em 60% (buffer de 40% do opencode.jsonc): 36 mil tokens
CAMADAS = (
    "OPENCODE_MODEL",
    "OPENCODE_STRONG_MODEL",
    "OPENCODE_FAST_MODEL",
    "OPENCODE_SMALL_MODEL",
    "OPENCODE_COMPACTION_MODEL",
    "OPENCODE_AUX_MODEL",
)

# cenário -> (parâmetros do provedor falso, o que se espera)
CENARIOS = {
    "normal": ({}, {"ok": True, "retries": 0, "resumos": 0}),
    "429": ({"falhas_429": 1}, {"ok": True, "retries": 1, "espera_min": 14}),
    "429-duplo": ({"falhas_429": 2}, {"ok": True, "retries": 2, "espera_min": 44}),
    "compactacao": ({"tokens_entrada": 50_000}, {"ok": True, "resumos": 1}),
    "resumo-invalido": ({"tokens_entrada": 50_000, "resumo_valido": False}, {"ok": False, "erro": "compaction.failed"}),
    "repeticao": ({"leituras": 3}, {"ok": True, "lembrete": "[repetição]"}),
    "poda": ({"leituras": 8}, {"ok": True, "podadas_min": 1}),
    "reserva": ({"sem_cota": "agente"}, {"ok": True, "modelos": ["agente", "reserva"]}),
}


def config_do_provedor(porta: int) -> dict:
    return {
        "providers": {
            "falso": {
                "name": "Provedor falso (bench/provedor_falso.py)",
                "package": "aisdk:@ai-sdk/openai-compatible",
                "settings": {"baseURL": f"http://127.0.0.1:{porta}/v1", "apiKey": "falso"},
                "models": {
                    "agente": {
                        "name": "Roteiro fixo",
                        "capabilities": {"tools": True},
                        "limit": {"context": CONTEXTO, "output": 1000},
                    },
                    "reserva": {
                        "name": "Roteiro fixo (reserva)",
                        "capabilities": {"tools": True},
                        "limit": {"context": CONTEXTO, "output": 1000},
                    },
                },
            }
        }
    }


def resumir_execucao(saida_json: str, registros: list[dict]) -> dict:
    """Junta o que o opencode run --format json mostrou e o que o plugin uso gravou."""
    texto, erros = "", []
    for linha in saida_json.splitlines():
        if not linha.startswith("{"):
            continue
        e = json.loads(linha)
        if e.get("type") == "text":
            texto += e.get("part", {}).get("text", "")
        elif e.get("type") == "error":
            erros.append((e.get("error") or {}).get("type") or "erro")
    eventos = [r.get("nome", "") for r in registros if r.get("tipo") == "evento"]
    return {
        "resposta": texto.strip(),
        "erros": erros,
        "retries": sum(1 for r in registros if r.get("tipo") == "retry"),
        "resumos": sum(1 for n in eventos if n.endswith("compaction.ended")),
        "resumos_falhos": sum(1 for n in eventos if n.endswith("compaction.failed")),
    }


def avaliar(resumo: dict, esperado: dict, segundos: float) -> tuple[bool, str]:
    """O cenário se comportou como esperado? (e um detalhe curto para a tabela)"""
    concluiu = RESPOSTA_FINAL in resumo["resposta"]
    partes = [
        "concluiu" if concluiu else "não concluiu",
        f"{resumo['retries']} retry",
        f"{resumo['resumos']} resumo(s)",
    ]
    if resumo["erros"]:
        partes.append("erro: " + ", ".join(resumo["erros"]))
    falhas = []
    if concluiu != esperado["ok"]:
        falhas.append("esperava " + ("concluir" if esperado["ok"] else "falhar"))
    for chave in ("retries", "resumos"):
        if chave in esperado and resumo[chave] != esperado[chave]:
            falhas.append(f"esperava {esperado[chave]} {chave}")
    if "espera_min" in esperado and segundos < esperado["espera_min"]:
        falhas.append(f"esperou menos de {esperado['espera_min']} s")
    if "erro" in esperado and esperado["erro"] not in resumo["erros"]:
        falhas.append(f"esperava o erro {esperado['erro']}")
    if "modelos" in esperado:
        usados = list(dict.fromkeys(resumo.get("modelos", [])))
        partes.append("modelos: " + " → ".join(usados))
        if usados != esperado["modelos"]:
            falhas.append("esperava " + " → ".join(esperado["modelos"]))
    if "podadas_min" in esperado:
        partes.append(f"{resumo.get('podadas', 0)} saída(s) cortada(s)")
        if resumo.get("podadas", 0) < esperado["podadas_min"]:
            falhas.append("esperava saídas antigas cortadas pelo plugin poda")
    if "lembrete" in esperado:
        recebeu = esperado["lembrete"] in resumo.get("ultimo_resultado", "")
        partes.append("lembrete recebido" if recebeu else "sem lembrete")
        if not recebeu:
            falhas.append(f"esperava {esperado['lembrete']} no último resultado de ferramenta")
    return not falhas, "; ".join(partes + falhas)


def rodar_cenario(nome: str, timeout: int) -> dict:
    parametros, esperado = CENARIOS[nome]
    provedor = Provedor(**parametros)
    srv = servidor(provedor)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    with tempfile.TemporaryDirectory() as tmp:
        uso = Path(tmp) / "uso.jsonl"
        env = {
            **os.environ,
            "OPENCODE_CONFIG_CONTENT": json.dumps(config_do_provedor(srv.server_address[1])),
            "AGENTE_SEM_VALIDAR": "1",
            "AGENTE_USO_ARQUIVO": str(uso),
            # Só o cenário reserva usa a troca de modelo; nos outros, o resultado não depende das chaves.
            "AGENTE_RESERVAS": f"{MODELO_RESERVA}" if nome == "reserva" else "",
            **dict.fromkeys(CAMADAS, MODELO),
        }
        inicio = time.time()
        try:
            r = subprocess.run(
                [
                    str(ROOT / "iniciar.sh"),
                    "run",
                    "--archived",
                    "--format",
                    "json",
                    "Leia o README.md e responda CONCLUIDO.",
                ],
                env=env,
                capture_output=True,
                text=True,
                timeout=timeout,
            )
            saida = r.stdout
        except subprocess.TimeoutExpired as e:
            saida = e.stdout.decode() if isinstance(e.stdout, bytes) else (e.stdout or "")
        segundos = time.time() - inicio
        registros = [json.loads(linha) for linha in uso.read_text().splitlines()] if uso.exists() else []
    srv.shutdown()
    resumo = {
        **resumir_execucao(saida, registros),
        "ultimo_resultado": provedor.ultimo_resultado[-600:],
        "podadas": provedor.podadas,
        "modelos": provedor.modelos,
    }
    ok, detalhe = avaliar(resumo, esperado, segundos)
    return {"cenario": nome, "ok": ok, "segundos": round(segundos, 1), "detalhe": detalhe, **resumo}


def tabela(resultados: list[dict]) -> str:
    linhas = ["| Cenário | Como esperado | Tempo | Detalhe |", "|---|:-:|---:|---|"]
    for r in resultados:
        linhas.append(f"| {r['cenario']} | {'✅' if r['ok'] else '❌'} | {r['segundos']:.0f} s | {r['detalhe']} |")
    return "\n".join(linhas)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--cenarios", default=",".join(CENARIOS), help=f"padrão: {','.join(CENARIOS)}")
    ap.add_argument("--timeout", type=int, default=180, help="segundos por cenário (padrão 180)")
    a = ap.parse_args(argv)
    cenarios = [c.strip() for c in a.cenarios.split(",") if c.strip()]
    desconhecidos = [c for c in cenarios if c not in CENARIOS]
    if desconhecidos:
        ap.error(f"cenário desconhecido: {', '.join(desconhecidos)}")

    resultados = []
    for c in cenarios:
        print(f"→ {c} ...", flush=True)
        r = rodar_cenario(c, a.timeout)
        print(f"  {'como esperado' if r['ok'] else 'DIFERENTE DO ESPERADO'}: {r['detalhe']} ({r['segundos']:.0f} s)")
        resultados.append(r)

    RESULTADOS.mkdir(exist_ok=True)
    nome = "resiliencia-" + datetime.datetime.now().strftime("%Y-%m-%d_%H%M")
    (RESULTADOS / f"{nome}.json").write_text(json.dumps(resultados, ensure_ascii=False, indent=2) + "\n")
    (RESULTADOS / f"{nome}.md").write_text(f"# Resiliência do harness ({nome[12:]})\n\n{tabela(resultados)}\n")
    print("\n" + tabela(resultados) + f"\n\nGravado em bench/resultados/{nome}.md")
    return 0 if all(r["ok"] for r in resultados) else 1


if __name__ == "__main__":
    sys.exit(main())
