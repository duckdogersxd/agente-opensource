"""Os corretores do benchmark de agente aceitam a solução certa e recusam as erradas."""

import re

import benchmark_agente as b
import pytest

SLUGIFY_CERTO = """import re
import unicodedata


def slugify(texto: str, limite: int = 50) -> str:
    s = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode().lower()
    s = re.sub(r"[^a-z0-9]+", "-", s).strip("-")
    if len(s) <= limite:
        return s
    corte = s[:limite]
    if s[limite] == "-":
        return corte
    i = corte.rfind("-")
    return corte[:i] if i > 0 else corte
"""


def preparar(tmp_path, nome):
    preparar_fn, _, corrigir = b.CENARIOS[nome]
    (tmp_path / "pytest.ini").write_text(b.PYTEST_INI)
    return preparar_fn(tmp_path), corrigir


def test_corrigir_bug(tmp_path):
    estado, corrigir = preparar(tmp_path, "corrigir-bug")
    assert not corrigir(tmp_path, "", estado)[0]  # o código de partida falha

    frete = tmp_path / "frete.py"
    certo = (
        frete.read_text().replace("peso_kg < 0", "peso_kg <= 0").replace("int(peso_kg - 1)", "math.ceil(peso_kg - 1)")
    )
    frete.write_text("import math\n\n" + certo)
    assert corrigir(tmp_path, "", estado) == (True, "testes passam")

    # "corrigir" apagando o teste que falha não vale
    teste = tmp_path / "test_frete.py"
    teste.write_text(teste.read_text().replace("def test_regiao_longe", "def _desligado"))
    assert corrigir(tmp_path, "", estado) == (False, "alterou o arquivo de testes")


def test_implementar(tmp_path):
    estado, corrigir = preparar(tmp_path, "implementar")
    assert not corrigir(tmp_path, "", estado)[0]

    (tmp_path / "texto.py").write_text(SLUGIFY_CERTO)
    ok, detalhe = corrigir(tmp_path, "", estado)
    assert not ok and "0 teste" in detalhe  # certo, mas sem os testes pedidos

    (tmp_path / "test_texto.py").write_text("".join(f"def test_{i}():\n    pass\n\n\n" for i in range(3)))
    assert corrigir(tmp_path, "", estado)[0]
    assert not (tmp_path / "_oculto_test_texto.py").exists()  # os testes ocultos não ficam na pasta

    (tmp_path / "texto.py").write_text(SLUGIFY_CERTO.replace('.strip("-")', ""))
    assert not corrigir(tmp_path, "", estado)[0]

    # os testes escritos pelo agente também precisam passar: 3 testes quebrados não valem
    (tmp_path / "texto.py").write_text(SLUGIFY_CERTO)
    (tmp_path / "test_texto.py").write_text("".join(f"def test_{i}():\n    assert False\n\n\n" for i in range(3)))
    ok, detalhe = corrigir(tmp_path, "", estado)
    assert not ok and "testes do agente falham" in detalhe


def test_renomear(tmp_path):
    estado, corrigir = preparar(tmp_path, "renomear")
    ok, detalhe = corrigir(tmp_path, "", estado)
    assert not ok and "calc_total ainda aparece" in detalhe

    # renomear só a definição quebra os testes
    modelo = tmp_path / "pedidos" / "modelo.py"
    modelo.write_text(modelo.read_text().replace("calc_total", "total_do_pedido"))
    assert not corrigir(tmp_path, "", estado)[0]

    for p in tmp_path.rglob("*.py"):
        p.write_text(p.read_text().replace("calc_total", "total_do_pedido"))
    assert corrigir(tmp_path, "", estado) == (True, "renomeado e testes passam")


def test_arquivo_grande(tmp_path):
    estado, corrigir = preparar(tmp_path, "arquivo-grande")
    texto = (tmp_path / "atendimentos.md").read_text()
    assert 100_000 < len(texto) < 160_000  # ~30 mil tokens

    # contagem independente da do gerador
    blocos = texto.split("## Atendimento ")[1:]
    esperado = sum(1 for bl in blocos if "- Cliente: Ana Souza\n" in bl and "Status final: reembolsado" in bl)
    assert esperado == estado["esperado"] > 0

    assert corrigir(tmp_path, f"Contei os blocos.\n{esperado}", estado)[0]
    assert corrigir(tmp_path, f"Resposta: **{esperado}**", estado)[0]
    assert not corrigir(tmp_path, f"São {esperado + 1}", estado)[0]
    assert not corrigir(tmp_path, "", estado)[0]
    # a armadilha: contar "reembolsado" em qualquer lugar dá outro número
    ingenuo = sum(1 for bl in blocos if "Ana Souza" in bl and "reembolsado" in bl)
    assert ingenuo != esperado


def test_gerador_e_deterministico():
    assert b.gerar_atendimentos() == b.gerar_atendimentos()


def test_ultima_linha_e_texto_final():
    assert b.ultima_linha("a\n\n b \n") == "b"
    assert b.ultima_linha("") == ""
    evts = [
        {"part": {"type": "text", "text": "um"}},
        {"part": {"type": "tool"}},
        {"part": {"type": "text", "text": "dois"}},
    ]
    assert b.texto_final(evts) == "dois"
    assert b.texto_final([]) == ""


def test_cenario_desconhecido():
    with pytest.raises(SystemExit):
        b.main(["--cenarios", "nao-existe"])


def test_prompts_citam_a_pasta():
    for nome, (_, prompt, _) in b.CENARIOS.items():
        assert "{pasta}" in prompt, nome
        assert re.search(r"[Nn]ão alter|[Tt]rabalhe só", prompt), nome


def test_texto_final_e_a_ultima_mensagem_inteira_do_assistente():
    evts = [
        {"part": {"type": "text", "messageID": "m1", "text": "Vou ler o arquivo."}},
        {"part": {"type": "tool", "messageID": "m1"}},
        {"part": {"type": "text", "messageID": "m2", "text": "Contei os blocos."}},
        {"part": {"type": "text", "messageID": "m2", "text": "32"}},
    ]
    assert b.texto_final(evts) == "Contei os blocos.\n32"
