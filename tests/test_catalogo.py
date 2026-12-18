import json
import sys

from conftest import ROOT

sys.path.insert(0, str(ROOT / "scripts"))
import catalogo  # noqa: E402

SAIDA = """opencode/deepseek-v4.1-flash-free
opencode/big-pickle
openrouter/z-ai/glm-5.3:free
openrouter/openai/gpt-6
google/gemini-3.8-flash
google/gemini-3.1-pro-preview
google/gemma-4-31b-it
zai/glm-4.7-flash
zai/glm-5.3-flash
zai/glm-5.3-flashx
zai/glm-5.4
cerebras/qwen-3.8-27b
amazon-bedrock/anthropic.claude
kaggle/qwen3.6-35b-a3b
"""


def test_filtra_so_os_gratuitos():
    assert catalogo.modelos_gratuitos(SAIDA) == [
        "cerebras/qwen-3.8-27b",
        "google/gemini-3.8-flash",
        "google/gemma-4-31b-it",
        "opencode/deepseek-v4.1-flash-free",
        "openrouter/z-ai/glm-5.3:free",
        "zai/glm-4.7-flash",
    ]


def test_aviso_lista_novos_e_saidas_com_o_comando_do_benchmark():
    novos, saiu = catalogo.comparar(["a/x", "b/y"], ["a/x", "c/z-free"])
    assert (novos, saiu) == (["c/z-free"], ["b/y"])
    linha = catalogo.aviso(novos, saiu, "10/12/2026")
    assert "desde 10/12/2026" in linha and "novos: c/z-free" in linha and "saíram: b/y" in linha
    assert "benchmark_agente.py --modelos c/z-free" in linha
    assert catalogo.aviso([], [], "10/12/2026") == ""
    assert "e mais 2" in catalogo.aviso([f"p/m{i}" for i in range(7)], [], "x")


def test_detalhe_marca_novos_camadas_e_camada_fora_da_lista():
    texto = catalogo.detalhe(
        ["cerebras/qwen-3.8-27b", "opencode/a-free"],
        ["opencode/a-free"],
        {"OPENCODE_FAST_MODEL": "cerebras/qwen-3.8-27b", "OPENCODE_MODEL": "nvidia/pago", "OUTRA": "x/y"},
    )
    assert "cerebras/qwen-3.8-27b  [camada rápido]" in texto
    assert "opencode/a-free  [NOVO]" in texto
    assert "nvidia/pago (execução)" in texto


def test_primeira_vez_guarda_calado_e_depois_avisa_uma_vez(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(catalogo, "ESTADO", tmp_path)
    saida = tmp_path / "cat.txt"
    saida.write_text("opencode/a-free\n")
    assert catalogo.main(["--arquivo", str(saida)]) == 0
    assert capsys.readouterr().out == ""
    assert json.loads((tmp_path / "catalogo.json").read_text())["modelos"] == ["opencode/a-free"]

    saida.write_text("opencode/a-free\nopencode/b-free\n")
    catalogo.main(["--arquivo", str(saida)])
    assert "novos: opencode/b-free" in capsys.readouterr().out
    catalogo.main(["--arquivo", str(saida)])  # já guardado: não repete
    assert capsys.readouterr().out == ""


def test_catalogo_vazio_ou_ilegivel_nao_apaga_o_historico(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(catalogo, "ESTADO", tmp_path)
    (tmp_path / "catalogo.json").write_text('{"data": "1/1", "modelos": ["opencode/a-free"]}')
    vazio = tmp_path / "vazio.txt"
    vazio.write_text("")
    assert catalogo.main(["--arquivo", str(vazio)]) == 0
    assert catalogo.main(["--arquivo", str(tmp_path / "nao-existe")]) == 0
    assert "a-free" in (tmp_path / "catalogo.json").read_text()
    (tmp_path / "catalogo.json").write_text("lixo")
    vazio.write_text("opencode/a-free\n")
    assert catalogo.main(["--arquivo", str(vazio)]) == 0  # histórico corrompido: recomeça calado
    assert capsys.readouterr().out == ""
