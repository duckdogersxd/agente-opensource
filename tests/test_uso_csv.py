"""Exportação do registro de uso em CSV."""

import csv
import io
import json
import sys

from conftest import ROOT

sys.path.insert(0, str(ROOT / "scripts"))
import uso_csv  # noqa: E402


def test_exporta_os_dois_arquivos_filtrando_por_tempo_e_tipo(tmp_path):
    arquivo = tmp_path / "uso.jsonl"
    (tmp_path / "uso.jsonl.1").write_text(
        json.dumps({"tipo": "passo", "t": 1000, "provedor": "a", "entrada": 5}) + "\n"
    )
    arquivo.write_text(
        "\n".join(
            [
                json.dumps({"tipo": "requisicao", "t": 2000, "provedor": "b", "status": 429, "limites": {"x": "1"}}),
                "linha quebrada",
                json.dumps({"tipo": "passo", "t": 3000, "provedor": "b", "entrada": 7, "cacheLido": 3, "saida": 1}),
                json.dumps(["não é objeto"]),
            ]
        )
        + "\n"
    )
    saida = io.StringIO()
    assert uso_csv.escrever(uso_csv.registros(arquivo), saida) == 3
    linhas = list(csv.DictReader(io.StringIO(saida.getvalue())))
    assert [linha["tipo"] for linha in linhas] == ["passo", "requisicao", "passo"]  # o .1 (mais antigo) primeiro
    assert linhas[1]["status"] == "429" and "limites" not in linhas[1]
    assert linhas[2]["cacheLido"] == "3"

    so_passos = list(uso_csv.registros(arquivo, desde_ms=1500, tipo="passo"))
    assert [r["t"] for r in so_passos] == [3000]


def test_sem_arquivo_exporta_so_o_cabecalho(tmp_path, capsys):
    assert uso_csv.main(["--arquivo", str(tmp_path / "nada.jsonl")]) == 0
    saida = capsys.readouterr()
    assert saida.out.startswith("quando,tipo,sessao,provedor")
    assert "0 registros" in saida.err
