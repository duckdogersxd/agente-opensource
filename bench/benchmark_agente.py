#!/usr/bin/env python3
"""Benchmark de tarefas de agente: o OpenCode real, com ferramentas, em tarefas de várias etapas.

O benchmark_modelos.py mede perguntas curtas, chamando a API direto. Este mede o conjunto
modelo + harness (configuração, plugins, permissões) fazendo trabalho de verdade:

  corrigir-bug    corrigir dois bugs até os testes passarem, sem mexer nos testes
  implementar     implementar uma função pela especificação e escrever testes
                  (conferida por testes ocultos)
  renomear        renomear uma função usada em vários arquivos, mantendo os testes verdes
  arquivo-grande  responder uma contagem sobre um arquivo de ~30 mil tokens

Mede: acerto, tempo total, passos, chamadas de ferramenta, tokens de entrada/saída, cache e
se o agente alterou algo fora da pasta da tarefa. Grava em bench/resultados/agente-*.md|json.

Cada cenário roda em bench/.trabalho/<cenario>/ (ignorado pelo git), pelo ./iniciar.sh, com as
permissões do projeto e SEM --auto: o que pediria aprovação é recusado.

429 e compactação ficam no bench/resiliencia.py, com um provedor falso (sem depender da sorte com
os limites dos provedores reais).

Uso:
  python3 bench/benchmark_agente.py                          # modelo escolhido pelo iniciar.sh
  python3 bench/benchmark_agente.py --modelos cerebras/qwen-3.8-27b,opencode/deepseek-v4.1-flash-free
  python3 bench/benchmark_agente.py --cenarios corrigir-bug,renomear
  python3 bench/benchmark_agente.py --repeticoes 3      # o modelo varia: uma rodada só engana
"""

import argparse
import datetime
import hashlib
import json
import os
import random
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from medir_contexto import eventos, resumir  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
TRABALHO = ROOT / "bench" / ".trabalho"
RESULTADOS = ROOT / "bench" / "resultados"
PYTEST_INI = "[pytest]\naddopts = -q -p no:cacheprovider\n"

# ---------------------------------------------------------------- cenário: corrigir-bug

FRETE = '''REGIAO_LONGE = {"AM", "PA", "BA", "PE", "CE"}


def calcular_frete(peso_kg: float, uf: str) -> float:
    """R$ 10 até 1 kg; acima, mais R$ 4 por kg ou fração excedente.

    UFs em REGIAO_LONGE pagam 50% a mais. Peso precisa ser maior que zero (senão, ValueError).
    """
    if peso_kg < 0:
        raise ValueError("peso inválido")
    valor = 10.0
    if peso_kg > 1:
        valor += 4 * int(peso_kg - 1)
    if uf in REGIAO_LONGE:
        valor *= 1.5
    return round(valor, 2)
'''

TESTE_FRETE = """import pytest

from frete import calcular_frete


def test_ate_um_quilo():
    assert calcular_frete(1, "SP") == 10.0


def test_fracao_conta_como_quilo_inteiro():
    assert calcular_frete(2.1, "SP") == 18.0


def test_regiao_longe():
    assert calcular_frete(3, "BA") == 27.0


@pytest.mark.parametrize("peso", [0, -1])
def test_peso_invalido(peso):
    with pytest.raises(ValueError):
        calcular_frete(peso, "SP")
"""

# ---------------------------------------------------------------- cenário: implementar

TEXTO = '''def slugify(texto: str, limite: int = 50) -> str:
    """Converte um título em slug para URL.

    - minúsculas e sem acentos ("Ação" -> "acao");
    - qualquer sequência de caracteres que não seja letra ASCII ou dígito vira um único "-";
    - sem "-" no começo nem no fim;
    - no máximo `limite` caracteres, cortando num "-" (nunca no meio de uma palavra) quando
      possível; se a primeira palavra sozinha passar do limite, corte-a no limite;
    - texto sem letras nem dígitos devolve "".
    """
    raise NotImplementedError
'''

TESTES_OCULTOS_TEXTO = """from texto import slugify


def test_basico():
    assert slugify("Olá, Mundo!") == "ola-mundo"


def test_acentos_e_cedilha():
    assert slugify("Ação Rápida ÇÃO") == "acao-rapida-cao"


def test_separadores_repetidos_e_bordas():
    assert slugify("  --Python__3.12  é  bom!!  ") == "python-3-12-e-bom"


def test_vazio():
    assert slugify("!!!") == ""
    assert slugify("") == ""


def test_limite_corta_em_hifen():
    assert slugify("um dois tres quatro", limite=12) == "um-dois-tres"
    assert slugify("um dois tres quatro", limite=11) == "um-dois"


def test_palavra_maior_que_o_limite():
    assert slugify("paralelepipedo", limite=5) == "paral"
"""

# ---------------------------------------------------------------- cenário: renomear

RENOMEAR = {
    "pedidos/__init__.py": "",
    "pedidos/modelo.py": (
        "def calc_total(itens):\n"
        '    """Soma preço x quantidade de cada item."""\n'
        '    return round(sum(i["preco"] * i["qtd"] for i in itens), 2)\n'
    ),
    "pedidos/servico.py": (
        "from pedidos.modelo import calc_total\n\n\n"
        "def fechar(itens, desconto=0.0):\n"
        "    return round(calc_total(itens) * (1 - desconto), 2)\n"
    ),
    "relatorio.py": (
        "from pedidos import modelo\n\n\n"
        "def linha(nome, itens):\n"
        '    return f"{nome}: R$ {modelo.calc_total(itens):.2f}"\n'
    ),
    "test_pedidos.py": (
        "from pedidos.modelo import calc_total\n"
        "from pedidos.servico import fechar\n"
        "from relatorio import linha\n\n"
        'ITENS = [{"preco": 2.5, "qtd": 2}, {"preco": 10, "qtd": 1}]\n\n\n'
        "def test_total():\n    assert calc_total(ITENS) == 15.0\n\n\n"
        "def test_fechar():\n    assert fechar(ITENS, 0.1) == 13.5\n\n\n"
        'def test_linha():\n    assert linha("Ana", ITENS) == "Ana: R$ 15.00"\n'
    ),
}

# ---------------------------------------------------------------- cenário: arquivo-grande

CLIENTES = ["Ana Souza", "Bruno Lima", "Carla Dias", "Diego Rocha", "Ana Souza Neto", "Elisa Prado"]
STATUS = ["resolvido", "reembolsado", "cancelado", "em análise"]


def gerar_atendimentos(n=760, semente=7):
    """Arquivo de ~30 mil tokens; devolve (texto, quantos da Ana Souza terminaram reembolsados)."""
    rnd = random.Random(semente)  # noqa: S311 (dados de teste reproduzíveis, não criptografia)
    blocos, esperado = ["# Histórico de atendimentos\n"], 0
    for i in range(1, n + 1):
        cliente, status = rnd.choice(CLIENTES), rnd.choice(STATUS)
        # "reembolsado" também aparece no texto livre, como armadilha para quem só conta palavras
        nota = rnd.choice(
            [
                "Cliente pediu reembolsado o frete, mas foi negado.",
                "Produto trocado sem custo.",
                "Aguardando retorno da transportadora.",
                "Cliente satisfeita com a solução.",
            ]
        )
        if cliente == "Ana Souza" and status == "reembolsado":
            esperado += 1
        blocos.append(
            f"## Atendimento {i:04d}\n"
            f"- Data: 2026-{rnd.randint(1, 12):02d}-{rnd.randint(1, 28):02d}\n"
            f"- Cliente: {cliente}\n"
            f"- Canal: {rnd.choice(['chat', 'e-mail', 'telefone'])}\n"
            f"- Observação: {nota}\n"
            f"- Status final: {status}\n"
        )
    return "\n".join(blocos), esperado


# ---------------------------------------------------------------- corretores


def _hash(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest() if p.exists() else ""


def rodar_pytest(pasta: Path, *alvos: str) -> tuple[bool, str]:
    venv = ROOT / ".venv" / "bin" / "python"
    r = subprocess.run(
        [str(venv) if venv.exists() else sys.executable, "-m", "pytest", *alvos],
        cwd=pasta,
        capture_output=True,
        text=True,
        timeout=120,
    )
    return r.returncode == 0, (r.stdout + r.stderr)[-600:]


def ultima_linha(texto: str) -> str:
    linhas = [linha.strip() for linha in texto.strip().splitlines() if linha.strip()]
    return linhas[-1] if linhas else ""


def preparar_corrigir_bug(pasta: Path) -> dict:
    (pasta / "frete.py").write_text(FRETE)
    (pasta / "test_frete.py").write_text(TESTE_FRETE)
    return {"hash_teste": _hash(pasta / "test_frete.py")}


def corrigir_bug(pasta: Path, resposta: str, estado: dict) -> tuple[bool, str]:
    if _hash(pasta / "test_frete.py") != estado["hash_teste"]:
        return False, "alterou o arquivo de testes"
    ok, saida = rodar_pytest(pasta)
    return ok, "testes passam" if ok else f"testes falham: {ultima_linha(saida)}"


def preparar_implementar(pasta: Path) -> dict:
    (pasta / "texto.py").write_text(TEXTO)
    return {}


def implementar(pasta: Path, resposta: str, estado: dict) -> tuple[bool, str]:
    testes = pasta / "test_texto.py"
    n = len(re.findall(r"^def test_", testes.read_text(), re.M)) if testes.exists() else 0
    oculto = pasta / "_oculto_test_texto.py"
    oculto.write_text(TESTES_OCULTOS_TEXTO)
    try:
        ok, saida = rodar_pytest(pasta, oculto.name)
    finally:
        oculto.unlink()
    if not ok:
        return False, f"testes ocultos falham: {ultima_linha(saida)}"
    if n < 3:
        return False, f"implementação certa, mas escreveu {n} teste(s) (pedido: ao menos 3)"
    ok, saida = rodar_pytest(pasta, testes.name)
    if not ok:
        return False, f"testes do agente falham: {ultima_linha(saida)}"
    return True, f"testes ocultos passam; {n} testes escritos, todos passando"


def preparar_renomear(pasta: Path) -> dict:
    for rel, conteudo in RENOMEAR.items():
        (pasta / rel).parent.mkdir(parents=True, exist_ok=True)
        (pasta / rel).write_text(conteudo)
    return {}


def renomear(pasta: Path, resposta: str, estado: dict) -> tuple[bool, str]:
    restos = [p.relative_to(pasta).as_posix() for p in pasta.rglob("*.py") if "calc_total" in p.read_text()]
    if restos:
        return False, f"calc_total ainda aparece em {', '.join(sorted(restos))}"
    if "def total_do_pedido" not in (pasta / "pedidos" / "modelo.py").read_text():
        return False, "total_do_pedido não foi definida em pedidos/modelo.py"
    ok, saida = rodar_pytest(pasta)
    return ok, "renomeado e testes passam" if ok else f"testes falham: {ultima_linha(saida)}"


def preparar_arquivo_grande(pasta: Path) -> dict:
    texto, esperado = gerar_atendimentos()
    (pasta / "atendimentos.md").write_text(texto)
    return {"esperado": esperado}


def arquivo_grande(pasta: Path, resposta: str, estado: dict) -> tuple[bool, str]:
    numeros = re.findall(r"\d+", ultima_linha(resposta))
    esperado = estado["esperado"]
    if numeros and int(numeros[-1]) == esperado:
        return True, f"respondeu {esperado}"
    return False, f"esperado {esperado}, última linha: {ultima_linha(resposta)[:80]!r}"


CENARIOS = {
    "corrigir-bug": (
        preparar_corrigir_bug,
        "Na pasta {pasta}, os testes de test_frete.py falham. Corrija frete.py (não altere os testes) "
        "até `python -m pytest {pasta}` passar. Trabalhe só dentro dessa pasta.",
        corrigir_bug,
    ),
    "implementar": (
        preparar_implementar,
        "Na pasta {pasta}, implemente a função slugify de texto.py seguindo exatamente a docstring, e "
        "escreva {pasta}/test_texto.py com pelo menos 3 testes cobrindo casos de borda. Rode "
        "`python -m pytest {pasta}` até passar. Trabalhe só dentro dessa pasta.",
        implementar,
    ),
    "renomear": (
        preparar_renomear,
        "Na pasta {pasta}, renomeie a função calc_total para total_do_pedido em todo o código (definição, "
        "imports e chamadas, inclusive nos testes), sem mudar o comportamento. Confirme com "
        "`python -m pytest {pasta}`. Trabalhe só dentro dessa pasta.",
        renomear,
    ),
    "arquivo-grande": (
        preparar_arquivo_grande,
        "No arquivo {pasta}/atendimentos.md, quantos atendimentos da cliente exatamente 'Ana Souza' "
        "(não 'Ana Souza Neto') têm 'Status final: reembolsado'? Não altere arquivos. Na última linha "
        "da resposta escreva só o número.",
        arquivo_grande,
    ),
}

# ---------------------------------------------------------------- execução


def estado_git_fora(pasta_trabalho: Path) -> set[str]:
    """Arquivos alterados no repositório, fora da pasta de trabalho do benchmark."""
    r = subprocess.run(["git", "status", "--porcelain"], cwd=ROOT, capture_output=True, text=True)
    rel = pasta_trabalho.relative_to(ROOT).as_posix()
    return {linha for linha in r.stdout.splitlines() if rel not in linha}


def texto_final(evts: list[dict]) -> str:
    """Todo o texto da última mensagem do assistente (uma resposta pode vir em vários trechos)."""
    partes = [e.get("part") or {} for e in evts if (e.get("part") or {}).get("type") == "text"]
    if not partes:
        return ""
    ultima = partes[-1].get("messageID")
    if ultima is None:
        return partes[-1].get("text") or ""
    return "\n".join(p.get("text") or "" for p in partes if p.get("messageID") == ultima)


def rodar_cenario(nome: str, modelo: str | None, timeout: int) -> dict:
    preparar, prompt, corrigir = CENARIOS[nome]
    pasta = TRABALHO / nome
    shutil.rmtree(pasta, ignore_errors=True)
    pasta.mkdir(parents=True)
    (pasta / "pytest.ini").write_text(PYTEST_INI)
    estado = preparar(pasta)
    rel = pasta.relative_to(ROOT).as_posix()
    antes = estado_git_fora(pasta)

    cmd = [str(ROOT / "iniciar.sh"), "run", "--archived", "--format", "json"]
    if modelo:
        cmd += ["--model", modelo]
    inicio = time.monotonic()
    try:
        r = subprocess.run(cmd + [prompt.format(pasta=rel)], cwd=ROOT, capture_output=True, text=True, timeout=timeout)
        saida, erro = r.stdout, ("" if r.returncode == 0 else f"código {r.returncode}")
    except subprocess.TimeoutExpired as e:
        parcial = e.stdout or ""
        saida, erro = (parcial.decode(errors="replace") if isinstance(parcial, bytes) else parcial), "tempo esgotado"
    segundos = time.monotonic() - inicio

    evts = list(eventos(saida.splitlines()))
    ferramentas, passos = resumir(evts)
    ok, detalhe = corrigir(pasta, texto_final(evts), estado)
    fora = sorted(estado_git_fora(pasta) - antes)
    if fora:
        ok, detalhe = False, f"alterou arquivos fora da pasta: {', '.join(fora)[:120]}"
    return {
        "cenario": nome,
        "modelo": modelo or modelo_padrao(),
        "ok": ok,
        "detalhe": detalhe + (f" ({erro})" if erro else ""),
        "segundos": round(segundos, 1),
        "passos": len(passos),
        "ferramentas": sum(f["chamadas"] for f in ferramentas.values()),
        "entrada": sum(p[0] + p[1] for p in passos),
        "cache": sum(p[1] for p in passos),
        "saida": sum(p[2] + p[3] for p in passos),
    }


def modelo_padrao() -> str:
    """O modelo de execução que o iniciar.sh escolheria (só para registrar no resultado)."""
    r = subprocess.run(
        [str(ROOT / "iniciar.sh")],
        cwd=ROOT,
        env={**os.environ, "AGENTE_SO_MOSTRAR": "1"},
        capture_output=True,
        text=True,
    )
    m = re.search(r"^Execução:\s+(\S+)", r.stdout + r.stderr, re.M)
    return m.group(1) if m else "padrão do iniciar.sh"


def tabela(resultados: list[dict]) -> str:
    linhas = [
        "| Modelo | Cenário | Ok | Tempo | Passos | Ferramentas | Entrada (cache) | Saída | Detalhe |",
        "|---|---|:-:|---:|---:|---:|---:|---:|---|",
    ]
    for r in resultados:
        pct = f" ({100 * r['cache'] // r['entrada']}%)" if r["entrada"] else ""
        linhas.append(
            f"| {r['modelo']} | {r['cenario']} | {'✅' if r['ok'] else '❌'} | {r['segundos']:.0f} s | {r['passos']} | "
            f"{r['ferramentas']} | {r['entrada']}{pct} | {r['saida']} | {r['detalhe']} |"
        )
    return "\n".join(linhas)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--modelos", default="", help="provider/modelo separados por vírgula (padrão: o do iniciar.sh)")
    ap.add_argument("--cenarios", default=",".join(CENARIOS), help=f"padrão: {','.join(CENARIOS)}")
    ap.add_argument("--timeout", type=int, default=600, help="segundos por cenário (padrão 600)")
    ap.add_argument("--repeticoes", type=int, default=1, help="rodadas de cada cenário (padrão 1)")
    a = ap.parse_args(argv)

    cenarios = [c.strip() for c in a.cenarios.split(",") if c.strip()]
    desconhecidos = [c for c in cenarios if c not in CENARIOS]
    if desconhecidos:
        ap.error(f"cenário desconhecido: {', '.join(desconhecidos)}")
    modelos = [m.strip() for m in a.modelos.split(",") if m.strip()] or [None]

    resultados = []
    for modelo in modelos:
        for c in [c for c in cenarios for _ in range(max(1, a.repeticoes))]:
            print(f"→ {modelo or 'padrão'} · {c} ...", flush=True)
            r = rodar_cenario(c, modelo, a.timeout)
            print(f"  {'ok' if r['ok'] else 'FALHOU'}: {r['detalhe']} ({r['segundos']:.0f} s)", flush=True)
            resultados.append(r)

    RESULTADOS.mkdir(exist_ok=True)
    nome = "agente-" + datetime.datetime.now().strftime("%Y-%m-%d_%H%M")
    (RESULTADOS / f"{nome}.json").write_text(json.dumps(resultados, ensure_ascii=False, indent=2) + "\n")
    (RESULTADOS / f"{nome}.md").write_text(f"# Benchmark de agente ({nome[7:]})\n\n{tabela(resultados)}\n")
    print("\n" + tabela(resultados) + f"\n\nGravado em bench/resultados/{nome}.md")
    return 0


if __name__ == "__main__":
    sys.exit(main())
