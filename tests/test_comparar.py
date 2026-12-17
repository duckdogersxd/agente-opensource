"""Comparador de modelos em worktrees: git de verdade em pasta temporária, agente falso."""

import json
import subprocess
import sys

import pytest
from conftest import ROOT

sys.path.insert(0, str(ROOT / "bench"))
import comparar as c  # noqa: E402

IDENT = ["-c", "user.name=t", "-c", "user.email=t@t"]


@pytest.fixture
def projeto(tmp_path):
    p = tmp_path / "projeto"
    p.mkdir()
    subprocess.run(["git", "init", "-q"], cwd=p, check=True)
    (p / "README.md").write_text("# teste\n")
    (p / ".venv").mkdir()  # fora do git, como de costume
    (p / ".gitignore").write_text(".venv/\n")
    subprocess.run(["git", "add", "."], cwd=p, check=True)
    subprocess.run(["git", *IDENT, "commit", "-qm", "inicial"], cwd=p, check=True)
    return p


def test_apelido_vira_nome_seguro():
    assert c.apelido("opencode/deepseek-v4.1-flash-free") == "deepseek-v4.1-flash-free"
    assert c.apelido("groq/openai/gpt-oss-20b") == "gpt-oss-20b"
    assert c.apelido("x/modelo:free") == "modelo-free"
    assert c.apelido("x/..") == "modelo"


def test_worktrees_com_branch_por_modelo_links_e_limpeza(projeto, tmp_path):
    base = tmp_path / "cache"
    pastas = c.criar_worktrees(projeto, ["a/m1", "b/m1", "c/m2"], "r1", base)
    assert [p.name for p in pastas.values()] == ["m1", "m1-2", "m2"]
    for p in pastas.values():
        assert (p / "README.md").exists()
        assert (p / ".venv").is_symlink() and (p / ".venv").resolve() == (projeto / ".venv").resolve()
    branches = c.git("branch", "--list", "comparar/r1/*", "--format=%(refname:short)", cwd=projeto).split()
    assert branches == ["comparar/r1/m1", "comparar/r1/m1-2", "comparar/r1/m2"]

    (base / "r1" / "relatorio.md").write_text("x")
    removidos = c.limpar(projeto, "r1", base)
    assert len(removidos) == 6
    assert not (base / "r1").exists()
    assert c.git("branch", "--list", "comparar/*", cwd=projeto) == ""


def test_registrar_faz_commit_da_solucao_sem_residuos(projeto, tmp_path):
    pasta = c.criar_worktrees(projeto, ["a/m"], "r2", tmp_path / "cache")["a/m"]
    base = c.git("rev-parse", "HEAD", cwd=pasta)
    (pasta / "soma.py").write_text("def soma(a, b):\n    return a + b\n")
    (pasta / "README.md").write_text("# outro\n")
    (pasta / "__pycache__").mkdir()
    (pasta / "__pycache__" / "soma.cpython-312.pyc").write_bytes(b"\0")
    (pasta / ".pytest_cache").mkdir()
    (pasta / ".pytest_cache" / "x").write_text("x")
    assert c.registrar(pasta, "a/m", base) == {"arquivos": 2, "mais": 3, "menos": 1}
    no_commit = c.git("show", "--name-only", "--format=", "HEAD", cwd=pasta).split()
    assert sorted(no_commit) == ["README.md", "soma.py"]
    # sem mudanças: nenhum commit novo, diff zerado
    outra = c.criar_worktrees(projeto, ["b/m"], "r3", tmp_path / "cache")["b/m"]
    base2 = c.git("rev-parse", "HEAD", cwd=outra)
    assert c.registrar(outra, "b/m", base2) == {"arquivos": 0, "mais": 0, "menos": 0}
    assert c.git("rev-parse", "HEAD", cwd=outra) == base2


def test_verificar_usa_as_ferramentas_do_agente_e_resume_a_saida(tmp_path):
    assert c.verificar(tmp_path, None, 10) == (None, "")
    assert c.verificar(tmp_path, "echo um; echo tudo certo", 10) == (True, "tudo certo")
    ok, detalhe = c.verificar(tmp_path, "echo falhou >&2; exit 3", 10)
    assert not ok and detalhe == "falhou"
    if (ROOT / ".venv/bin").is_dir():
        assert c.verificar(
            tmp_path, 'case ":$PATH:" in *":' + str(ROOT / ".venv/bin") + ':"*) exit 0;; esac; exit 1', 10
        )[0]


def test_ordenar_e_tabela():
    def r(modelo, ok, mais, segundos):
        return {
            "modelo": modelo,
            "verificacao": ok,
            "mais": mais,
            "menos": 0,
            "segundos": segundos,
            "passos": 1,
            "tokens": 10,
            "arquivos": 1,
            "branch": f"comparar/x/{modelo}",
            "detalhe": "",
        }

    ordem = c.ordenar(
        [r("falhou", False, 1, 1), r("grande", True, 50, 1), r("enxuto", True, 5, 30), r("sem", None, 0, 1)]
    )
    assert [x["modelo"] for x in ordem] == ["enxuto", "grande", "sem", "falhou"]
    t = c.tabela(ordem)
    assert "| enxuto | ✅ | 30 s |" in t and "| sem | — |" in t and "| falhou | ❌ |" in t


def test_rodar_modelo_com_agente_falso(projeto, tmp_path, monkeypatch):
    """O iniciar.sh falso escreve no projeto que recebeu em AGENTE_PROJETO e emite eventos JSON."""
    falso = tmp_path / "repo"
    falso.mkdir()
    passo = {
        "type": "step_finish",
        "part": {"type": "step-finish", "tokens": {"input": 100, "output": 5, "reasoning": 0, "cache": {"read": 20}}},
    }
    texto = {"type": "text", "part": {"type": "text", "text": "feito", "messageID": "m1"}}
    (falso / "iniciar.sh").write_text(
        "#!/bin/sh\n"
        'echo "Execução:  x"\n'
        'printf "def f():\\n    return 1\\n" > "$AGENTE_PROJETO/f.py"\n'
        f"echo '{json.dumps(passo)}'\n"
        f"echo '{json.dumps(texto)}'\n"
    )
    (falso / "iniciar.sh").chmod(0o755)
    monkeypatch.setattr(c, "ROOT", falso)
    pasta = c.criar_worktrees(projeto, ["a/m"], "r4", tmp_path / "cache")["a/m"]
    r = c.rodar_modelo("a/m", pasta, "crie f.py", "test -f f.py", 30)
    assert r["verificacao"] is True and r["detalhe"] == ""
    assert (r["arquivos"], r["mais"], r["passos"], r["tokens"]) == (1, 2, 1, 125)
    assert r["branch"] == "comparar/r4/m" and r["resposta"] == "feito"
    assert c.git("log", "-1", "--format=%s", r["branch"], cwd=projeto) == "comparar: solução de a/m"
