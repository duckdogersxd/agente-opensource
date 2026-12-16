"""O mapa do repositório lista símbolos com a linha certa, respeita limites e nunca abre segredos."""

import subprocess

import mapa_repo as m


def escrever(raiz, rel, texto):
    p = raiz / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(texto)
    return p


def test_python_com_ast(tmp_path):
    escrever(
        tmp_path,
        "app/frete.py",
        "import os\n\n\ndef calcular(peso, *, uf='SP', **extra):\n    pass\n\n\n"
        "class Tabela:\n    def __init__(self, x):\n        pass\n\n    def _interno(self):\n        pass\n\n"
        "    async def buscar(self, uf):\n        pass\n",
    )
    saida = m.mapa(tmp_path)
    assert "app/frete.py:" in saida
    assert "  4: def calcular(peso, uf, **extra)" in saida
    assert "  8: class Tabela" in saida
    assert "  9:   .__init__(self, x)" in saida
    assert "_interno" not in saida
    assert "  15:   .buscar(self, uf)" in saida


def test_ts_shell_go(tmp_path):
    escrever(
        tmp_path,
        "web/a.ts",
        "export async function carregar(url: string) {}\nexport class Loja {}\n"
        "export type Id = string\nexport const soma = (a: number, b: number) => a + b\nconst interno = 1\n",
    )
    escrever(tmp_path, "s.sh", "#!/bin/sh\npick() {\n  :\n}\nfunction limpar {\n  :\n}\n")
    escrever(tmp_path, "m.go", "package m\nfunc (s *S) Rodar(n int) error {\n}\ntype S struct {}\n")
    saida = m.mapa(tmp_path)
    assert "  1: carregar(url: string)" in saida
    assert "  2: Loja" in saida and "  3: Id" in saida
    assert "  4: soma(a: number, b: number)" in saida
    assert "interno" not in saida
    assert "  2: pick" in saida
    assert "  2: Rodar(n int)" in saida and "  4: S" in saida


def test_nunca_le_segredos_nem_pastas_ignoradas(tmp_path):
    escrever(tmp_path, ".env", "API_KEY=segredo\n")
    escrever(tmp_path, "config/.env.local", "X=1\n")
    escrever(tmp_path, "chave.pem", "-----BEGIN " + "PRIVATE KEY-----\n")
    escrever(tmp_path, "node_modules/lib/index.js", "function vazar() {}\n")
    escrever(tmp_path, "ok.py", "def ok():\n    pass\n")
    saida = m.mapa(tmp_path)
    assert "ok.py" in saida
    for proibido in (".env", "chave.pem", "node_modules", "vazar", "segredo"):
        assert proibido not in saida


def test_respeita_o_gitignore_num_repo_git(tmp_path):
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    escrever(tmp_path, ".gitignore", "gerado/\n")
    escrever(tmp_path, "gerado/x.py", "def gerado():\n    pass\n")
    escrever(tmp_path, "fonte.py", "def fonte():\n    pass\n")
    saida = m.mapa(tmp_path)
    assert "fonte.py" in saida and "gerado" not in saida


def test_corta_a_saida_e_filtra(tmp_path):
    for i in range(30):
        escrever(tmp_path, f"m{i:02}.py", f"def f{i}():\n    pass\n")
    saida = m.mapa(tmp_path, max_linhas=10)
    assert len(saida.splitlines()) == 11
    assert "linhas cortadas" in saida.splitlines()[-1]
    filtrado = m.mapa(tmp_path, filtro="f7")
    assert "m07.py:" in filtrado and "m08.py" not in filtrado


def test_arquivos_sem_suporte_ou_invalidos(tmp_path):
    escrever(tmp_path, "README.md", "# oi\n")
    escrever(tmp_path, "quebrado.py", "def (:\n")
    (tmp_path / "bin.py").write_bytes(b"\xff\xfe\x00")
    saida = m.mapa(tmp_path)
    assert "quebrado.py:\n  (sem símbolos)" in saida
    assert "Outros arquivos: " in saida and "README.md" in saida


def test_cli(tmp_path, capsys):
    escrever(tmp_path, "a.py", "def a():\n    pass\n")
    assert m.main([str(tmp_path)]) == 0
    assert "1: def a()" in capsys.readouterr().out
    assert m.main([str(tmp_path / "nao-existe")]) == 1
