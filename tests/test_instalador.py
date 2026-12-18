"""Instalador, comando `agente` e `agente init`, sem rede e com HOME temporário."""

import json
import os
import stat
import subprocess
import sys

import pytest
from conftest import ROOT

sys.path.insert(0, str(ROOT / "scripts"))
import agente_init  # noqa: E402
import instalar  # noqa: E402


@pytest.fixture
def casa(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.delenv("AGENTE_CHAVES_DIR", raising=False)
    return tmp_path


def test_instalar_cria_chaves_e_link_e_pode_rodar_de_novo(casa, monkeypatch, capsys):
    monkeypatch.setattr(instalar, "conferir_dependencias", lambda: [(True, "tudo ok")])
    monkeypatch.setattr(instalar, "instalar_opencode", lambda home: 0)
    assert instalar.main([]) == 0
    env = casa / ".config/agente-chaves/.env"
    assert env.read_text() == (ROOT / ".env.example").read_text()
    assert stat.S_IMODE(env.stat().st_mode) == 0o600
    assert stat.S_IMODE(env.parent.stat().st_mode) == 0o700
    link = casa / ".local/bin/agente"
    assert link.resolve() == (ROOT / "scripts/agente").resolve()

    env.write_text("NVIDIA_API_KEY=preenchida\n")  # o que o usuário preencheu não é tocado
    assert instalar.main([]) == 0
    assert env.read_text() == "NVIDIA_API_KEY=preenchida\n"
    assert "já aponta para este repositório" in capsys.readouterr().out

    assert instalar.main(["--remover"]) == 0
    assert not link.exists() and env.exists()


def test_instalar_nao_substitui_outro_agente(casa, monkeypatch, capsys):
    monkeypatch.setattr(instalar, "conferir_dependencias", lambda: [(True, "tudo ok")])
    monkeypatch.setattr(instalar, "instalar_opencode", lambda home: 0)
    outro = casa / ".local/bin/agente"
    outro.parent.mkdir(parents=True)
    outro.write_text("#!/bin/sh\necho outro\n")
    assert instalar.main([]) == 1
    assert outro.read_text() == "#!/bin/sh\necho outro\n"
    assert "não é deste repositório" in capsys.readouterr().out
    assert instalar.main(["--remover"]) == 0 and outro.exists()


def test_dependencia_faltando_falha_com_o_que_instalar(casa, monkeypatch, capsys):
    monkeypatch.setattr(
        instalar, "conferir_dependencias", lambda: [(False, "git não encontrado (sudo apt install git)")]
    )
    assert instalar.main([]) == 1
    saida = capsys.readouterr().out
    assert "[FALTA] git não encontrado (sudo apt install git)" in saida and "rode de novo" in saida


def test_versao_le_o_numero_do_comando():
    assert instalar.versao(["python3", "--version"]) >= (3, 10)
    assert instalar.versao(["comando-que-nao-existe-xyz"]) is None


@pytest.mark.parametrize(
    ("arquivos", "esperado"),
    [
        ({"Makefile": "check: lint test\n\tpytest\n"}, "`make check`"),
        ({"Makefile": "test:\n\tgo test\n"}, "`make test`"),
        (
            {"package.json": json.dumps({"scripts": {"test": "vitest", "lint": "eslint ."}})},
            "`npm test` e `npm run lint`",
        ),
        ({"pyproject.toml": "[project]\nname='x'\n"}, "`python3 -m pytest -q`"),
        ({"Cargo.toml": ""}, "`cargo test`"),
        ({"go.mod": "module x\n"}, "`go test ./...`"),
        ({}, "(preencha"),
    ],
)
def test_init_detecta_o_comando_de_verificacao(tmp_path, arquivos, esperado):
    for nome, conteudo in arquivos.items():
        (tmp_path / nome).write_text(conteudo)
    assert agente_init.comando_de_verificacao(tmp_path).startswith(esperado)


def test_init_cria_agents_md_e_nao_sobrescreve(tmp_path, capsys):
    (tmp_path / "Makefile").write_text("check:\n\ttrue\n")
    assert agente_init.main([str(tmp_path)]) == 0
    texto = (tmp_path / "AGENTS.md").read_text()
    assert "Verificação (rode depois de cada mudança): `make check`" in texto
    assert "{{" not in texto and "Nunca leia, imprima, copie" in texto
    (tmp_path / "AGENTS.md").write_text("meu")
    assert agente_init.main([str(tmp_path)]) == 0
    assert (tmp_path / "AGENTS.md").read_text() == "meu"
    assert "já existe" in capsys.readouterr().out


def test_init_respeita_claude_md_e_pasta_inexistente(tmp_path):
    (tmp_path / "CLAUDE.md").write_text("regras")
    assert agente_init.main([str(tmp_path)]) == 0
    assert not (tmp_path / "AGENTS.md").exists()
    assert agente_init.main([str(tmp_path / "nao-existe")]) == 1


def rodar_agente(tmp_path, *args, cwd=None):
    """O comando `agente` chamado por um link em outra pasta (como depois do make install)."""
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir(exist_ok=True)
    link = bin_dir / "agente"
    if not link.exists():
        link.symlink_to(ROOT / "scripts/agente")
    chaves = tmp_path / "chaves"
    chaves.mkdir(exist_ok=True)
    (chaves / ".env").write_text("OPENCODE_API_KEY=t\n")
    env = {
        "PATH": os.environ["PATH"],
        "HOME": str(tmp_path),
        "AGENTE_CHAVES_DIR": str(chaves),
        "AGENTE_SEM_VALIDAR": "1",
    }
    return subprocess.run([str(link), *args], env=env, cwd=cwd or tmp_path, capture_output=True, text=True, timeout=30)


def test_agente_pelo_link_acha_o_repositorio(tmp_path):
    r = rodar_agente(tmp_path, "modelos")
    assert r.returncode == 0, r.stderr
    assert "Execução:  opencode/deepseek-v4.1-flash-free" in r.stdout
    assert "agente init" in rodar_agente(tmp_path, "--help").stdout


def test_agente_init_e_pasta_inexistente(tmp_path):
    projeto = tmp_path / "projeto"
    projeto.mkdir()
    r = rodar_agente(tmp_path, "init", cwd=projeto)
    assert r.returncode == 0 and (projeto / "AGENTS.md").exists()
    r = rodar_agente(tmp_path, str(tmp_path / "nao-existe"))
    assert r.returncode == 1 and "Pasta não encontrada" in r.stderr


def test_iniciar_abre_outro_projeto_com_a_configuracao_deste(tmp_path):
    """Com AGENTE_PROJETO, o opencode roda na pasta do projeto e recebe a configuração daqui."""
    projeto = tmp_path / "projeto"
    projeto.mkdir()
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    (bin_dir / "opencode").write_text(
        '#!/bin/sh\necho "PWD=$PWD"\necho "CONFIG=$OPENCODE_CONFIG"\necho "DIR=$OPENCODE_CONFIG_DIR"\n'
    )
    (bin_dir / "opencode").chmod(0o755)
    chaves = tmp_path / "chaves"
    chaves.mkdir()
    (chaves / ".env").write_text("OPENCODE_API_KEY=t\n")
    env = {
        "PATH": f"{bin_dir}:{os.environ['PATH']}",
        "HOME": str(tmp_path),
        "AGENTE_CHAVES_DIR": str(chaves),
        "AGENTE_SEM_VALIDAR": "1",
        "AGENTE_PROJETO": str(projeto),
    }
    r = subprocess.run([str(ROOT / "iniciar.sh")], env=env, capture_output=True, text=True, timeout=30)
    saida = dict(linha.split("=", 1) for linha in r.stdout.splitlines() if linha[:4] in ("PWD=", "CONF", "DIR="))
    assert saida["PWD"] == str(projeto)
    assert saida["CONFIG"] == str(ROOT / "opencode.jsonc")
    assert saida["DIR"] == str(ROOT / ".opencode")

    # no próprio repositório, nada muda (o OpenCode já acha a configuração sozinho)
    r = subprocess.run(
        [str(ROOT / "iniciar.sh")], env={**env, "AGENTE_PROJETO": str(ROOT)}, capture_output=True, text=True, timeout=30
    )
    assert "CONFIG=" in r.stdout.splitlines() and f"PWD={ROOT}" in r.stdout.splitlines()


def test_agente_run_usa_a_pasta_de_menos_c_e_recusa_pasta_solta(tmp_path, monkeypatch):
    projeto = tmp_path / "projeto"
    projeto.mkdir()
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    (bin_dir / "opencode").write_text('#!/bin/sh\necho "PWD=$PWD"\necho "ARGS=$*"\n')
    (bin_dir / "opencode").chmod(0o755)
    monkeypatch.setenv("PATH", f"{bin_dir}:{os.environ['PATH']}")

    r = rodar_agente(tmp_path, "run", "-C", str(projeto), "corrija os testes")
    assert r.returncode == 0, r.stderr
    assert f"PWD={projeto}" in r.stdout.splitlines()
    assert "ARGS=run --standalone corrija os testes" in r.stdout.splitlines()

    # a pasta depois da mensagem viraria texto e o agente rodaria na pasta atual
    r = rodar_agente(tmp_path, "run", "corrija os testes", str(projeto))
    assert r.returncode == 1
    assert "agente run -C" in r.stderr

    r = rodar_agente(tmp_path, "run", "-C", str(tmp_path / "nao-existe"), "x")
    assert r.returncode == 1 and "Pasta não encontrada" in r.stderr


def test_processos_do_opencode_ignora_ajudantes():
    ps = (
        "  6711 opencode --standalone\n"
        " 6877 /home/u/.nvm/lib/node_modules/@opencode/cli/bin/opencode.exe serve --stdio\n"
        " 7422 /home/u/.cache/opencode/bin/opencode-pty daemon\n"
        " 8000 vim opencode.jsonc\n"
    )
    assert instalar.processos_do_opencode(ps) == ["6711", "6877"]


def test_copiar_banco_faz_copia_consistente(tmp_path):
    import sqlite3

    dados = tmp_path / "opencode"
    dados.mkdir()
    banco = sqlite3.connect(dados / "opencode.db")
    banco.execute("create table t (x)")
    banco.execute("insert into t values (42)")
    banco.commit()
    copia = instalar.copiar_banco(dados, "2.5.1")
    banco.close()
    assert copia.parent == dados / "backup" and copia.name.startswith("opencode-2.5.1-")
    assert sqlite3.connect(copia).execute("select x from t").fetchone() == (42,)
    assert oct(copia.stat().st_mode & 0o777) == "0o600"
    assert instalar.copiar_banco(tmp_path / "vazio", "2.5.1") is None


def test_instalar_opencode_recusa_trocar_versao_com_opencode_aberto(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(instalar, "versao", lambda cmd: (2, 5, 1))
    monkeypatch.setattr(instalar.shutil, "which", lambda c: "/usr/bin/" + c)
    chamadas = []

    def falso_run(cmd, **kw):
        chamadas.append(cmd)
        return subprocess.CompletedProcess(cmd, 0, stdout=" 6711 opencode --standalone\n", stderr="")

    monkeypatch.setattr(instalar.subprocess, "run", falso_run)
    assert instalar.instalar_opencode(tmp_path) == 1
    assert "PID 6711" in capsys.readouterr().out
    assert all(c[0] != "npm" for c in chamadas)  # não instalou nada


def test_instalar_opencode_ja_na_versao_testada_nao_faz_nada(tmp_path, monkeypatch, capsys):
    v = tuple(int(x) for x in instalar.VERSAO_OPENCODE.split("."))
    monkeypatch.setattr(instalar, "versao", lambda cmd: v)
    assert instalar.instalar_opencode(tmp_path) == 0
    assert "já está" in capsys.readouterr().out


def test_versao_do_opencode_igual_na_ci_e_no_instalador():
    import json

    pacote = json.loads((ROOT / "ci/opencode/package.json").read_text())
    trava = json.loads((ROOT / "ci/opencode/package-lock.json").read_text())
    assert pacote["dependencies"]["@opencode/cli"] == instalar.VERSAO_OPENCODE
    assert trava["packages"]["node_modules/@opencode/cli"]["version"] == instalar.VERSAO_OPENCODE


def _pacote(conteudo: bytes) -> bytes:
    import io
    import tarfile

    saida = io.BytesIO()
    with tarfile.open(fileobj=saida, mode="w:gz") as tar:
        info = tarfile.TarInfo("opencode")
        info.size = len(conteudo)
        tar.addfile(info, io.BytesIO(conteudo))
    return saida.getvalue()


def test_baixar_opencode_confere_o_sha256_antes_de_instalar(tmp_path, monkeypatch):
    import hashlib

    pacote = _pacote(b"#!/bin/sh\necho opencode\n")
    monkeypatch.setitem(instalar.BINARIOS, "x86_64", ("opencode-linux-x64.tar.gz", hashlib.sha256(pacote).hexdigest()))
    urls = []
    destino = instalar.baixar_opencode(tmp_path / "bin", "x86_64", baixar=lambda url: urls.append(url) or pacote)
    assert destino.read_bytes() == b"#!/bin/sh\necho opencode\n"
    assert stat.S_IMODE(destino.stat().st_mode) == 0o755
    assert urls == [
        f"https://github.com/anomalyco/opencode/releases/download/v{instalar.VERSAO_OPENCODE}/opencode-linux-x64.tar.gz"
    ]

    # pacote adulterado: nada é instalado nem trocado
    with pytest.raises(RuntimeError, match="SHA-256"):
        instalar.baixar_opencode(tmp_path / "bin", "x86_64", baixar=lambda url: _pacote(b"outro"))
    assert destino.read_bytes() == b"#!/bin/sh\necho opencode\n"
    with pytest.raises(RuntimeError, match="processador"):
        instalar.baixar_opencode(tmp_path / "bin", "mips", baixar=lambda url: pacote)


def test_instalar_opencode_do_zero_no_linux_usa_o_binario(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(instalar, "versao", lambda cmd: None)
    monkeypatch.setattr(instalar.shutil, "which", lambda c: None)
    monkeypatch.setattr(instalar.platform, "system", lambda: "Linux")
    monkeypatch.setattr(instalar.platform, "machine", lambda: "x86_64")
    chamado = {}
    monkeypatch.setattr(instalar, "baixar_opencode", lambda d, m: chamado.setdefault("dir", d) / "opencode")
    assert instalar.instalar_opencode(tmp_path) == 0
    assert chamado["dir"] == tmp_path / ".local/bin"
    assert "SHA-256 conferido" in capsys.readouterr().out
