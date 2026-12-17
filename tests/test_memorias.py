"""O exportador de memórias lê só as chaves do plugin memoria, em modo somente leitura."""

import json
import sqlite3
import sys

from conftest import ROOT

sys.path.insert(0, str(ROOT / "scripts"))
import memorias  # noqa: E402

DIA = 86_400_000


def banco(tmp_path, linhas):
    caminho = tmp_path / "opencode.db"
    con = sqlite3.connect(caminho)
    con.execute("create table kv (key text primary key, value text, time_created int, time_updated int)")
    con.execute("create table project (id text, worktree text)")
    con.execute("insert into project values ('abc', '/home/eu/app')")
    con.executemany("insert into kv values (?, ?, 0, 0)", linhas)
    con.commit()
    con.close()
    return caminho


def test_le_memorias_de_projeto_e_globais_e_ignora_o_resto(tmp_path):
    caminho = banco(
        tmp_path,
        [
            ("plugin:ff:projeto-abc/m1", json.dumps({"texto": "testes com make check", "criada": 10 * DIA})),
            ("plugin:ff:global/m2", json.dumps({"texto": "responder em português", "criada": DIA, "tags": ["idioma"]})),
            ("plugin:ff:outra-coisa", json.dumps({"texto": "não é memória"})),
            ("plugin:ff:projeto-abc/m3", "não é json"),
            ("auth:token", json.dumps({"texto": "nunca"})),
        ],
    )
    lidas = memorias.ler(caminho)
    assert sorted(m["id"] for m in lidas) == ["m1", "m2"]
    md = memorias.markdown(lidas, 20 * DIA)
    assert "## Projeto /home/eu/app" in md and "## Globais (todos os projetos)" in md
    assert "**m2** responder em português" in md and "tags: idioma" in md
    assert "não é memória" not in md and "nunca" not in md


def test_marca_validade_e_vencidas(tmp_path):
    caminho = banco(
        tmp_path,
        [
            ("plugin:ff:global/m1", json.dumps({"texto": "servidor fora", "criada": DIA, "expira": 5 * DIA})),
            ("plugin:ff:global/m2", json.dumps({"texto": "feriado", "criada": DIA, "expira": 50 * DIA})),
        ],
    )
    md = memorias.markdown(memorias.ler(caminho), 10 * DIA)
    assert "servidor fora" in md and "venceu em" in md
    assert "vale até" in md


def test_sem_memorias_e_sem_banco(tmp_path, capsys):
    assert "Nenhuma memória salva" in memorias.markdown(memorias.ler(banco(tmp_path, [])), 0)
    assert memorias.main(["--banco", str(tmp_path / "nao-existe.db")]) == 1
    assert "não encontrado" in capsys.readouterr().err
