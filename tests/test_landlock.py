"""Isolamento pelo Landlock (.opencode/bin/landlock.py), usado quando o bwrap não pode rodar."""

import importlib.util
import os
import subprocess

import pytest
from conftest import ROOT

SCRIPT = ROOT / ".opencode/bin/landlock.py"
spec = importlib.util.spec_from_file_location("landlock", SCRIPT)
landlock = importlib.util.module_from_spec(spec)
spec.loader.exec_module(landlock)

TEM_LANDLOCK = subprocess.run(["python3", "-I", str(SCRIPT), "--testar"]).returncode == 0


def test_cobrir_libera_tudo_menos_o_negado(tmp_path):
    for p in ("casa/.ssh", "casa/docs", "casa/.config/agente-chaves", "casa/.config/git", "outra"):
        (tmp_path / p).mkdir(parents=True)
    (tmp_path / "casa/.netrc").write_text("x")
    (tmp_path / "casa/notas.txt").write_text("x")
    negados = [str(tmp_path / "casa/.ssh"), str(tmp_path / "casa/.config/agente-chaves"), str(tmp_path / "casa/.netrc")]
    cobertos = {os.path.relpath(p, tmp_path) for p in landlock.cobrir(str(tmp_path), negados)}
    assert cobertos == {"outra", "casa/docs", "casa/notas.txt", "casa/.config/git"}


def test_cobrir_sem_negado_dentro_devolve_a_raiz(tmp_path):
    assert landlock.cobrir(str(tmp_path), ["/em/outro/lugar"]) == [str(tmp_path)]
    assert landlock.cobrir(str(tmp_path), [str(tmp_path)]) == []


def test_cobrir_ignora_links_simbolicos(tmp_path):
    (tmp_path / ".ssh").mkdir()
    (tmp_path / "atalho").symlink_to(tmp_path / ".ssh")
    assert landlock.cobrir(str(tmp_path), [str(tmp_path / ".ssh")]) == []


def test_acessos_crescem_com_a_versao_do_kernel():
    assert landlock.acessos_da_abi(1) & landlock.REFER == 0
    assert landlock.acessos_da_abi(2) & landlock.REFER
    assert landlock.acessos_da_abi(3) & landlock.TRUNCATE
    assert landlock.acessos_da_abi(4) & landlock.IOCTL_DEV == 0
    assert landlock.acessos_da_abi(5) & landlock.IOCTL_DEV


def test_ler_argumentos():
    assert landlock.ler_argumentos(["--gravavel", "/a", "/b", "--negado", "/c", "--", "sh", "-c", "x"]) == (
        ["/a", "/b"],
        ["/c"],
        ["sh", "-c", "x"],
    )
    with pytest.raises(SystemExit):
        landlock.ler_argumentos(["sh"])


@pytest.mark.skipif(not TEM_LANDLOCK, reason="kernel sem Landlock")
def test_comando_grava_so_onde_pode_e_nao_le_o_negado(tmp_path):
    projeto, fora, chaves = tmp_path / "projeto", tmp_path / "fora", tmp_path / "chaves"
    for p in (projeto, fora, chaves):
        p.mkdir()
    (chaves / ".env").write_text("SEGREDO=1\n")
    (fora / "leia.txt").write_text("ok\n")
    script = (
        f"echo a > '{projeto}/a' && echo grava-projeto; "
        f"python3 -c \"open('{fora}/b','w')\" 2>/dev/null || echo bloqueou-fora; "
        f"cat '{fora}/leia.txt'; "
        f"cat '{chaves}/.env' 2>/dev/null || echo bloqueou-chaves; "
        f"tr '\\0' '\\n' < /proc/{os.getpid()}/environ >/dev/null 2>&1 || echo bloqueou-environ"
    )
    r = subprocess.run(
        ["python3", "-I", str(SCRIPT), "--gravavel", str(projeto), "--negado", str(chaves), "--", "sh", "-c", script],
        capture_output=True,
        text=True,
    )
    assert r.stdout.split() == ["grava-projeto", "bloqueou-fora", "ok", "bloqueou-chaves", "bloqueou-environ"], r.stderr
    assert not (fora / "b").exists()
