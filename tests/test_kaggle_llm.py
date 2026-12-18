import json
import os
import subprocess
import time

import pytest

import kaggle_llm


@pytest.fixture
def chaves(tmp_path, monkeypatch):
    pasta = tmp_path / "chaves"
    monkeypatch.setattr(kaggle_llm, "CHAVES_DIR", pasta)
    monkeypatch.setattr(kaggle_llm, "ENV_FILE", pasta / ".env.kaggle")
    monkeypatch.setattr(kaggle_llm, "ROOT", tmp_path / "projeto")
    (tmp_path / "projeto").mkdir()
    return pasta


def test_env_ida_e_volta_com_permissao_restrita(chaves):
    kaggle_llm.write_env({"KAGGLE_LLM_BASE_URL": "https://x.trycloudflare.com/v1", "KAGGLE_LLM_API_KEY": "kgl-abc"})
    assert kaggle_llm.read_env()["KAGGLE_LLM_API_KEY"] == "kgl-abc"
    assert oct(kaggle_llm.ENV_FILE.stat().st_mode & 0o777) == "0o600"
    assert oct(chaves.stat().st_mode & 0o777) == "0o700"


def test_migra_env_antigo_da_pasta_do_projeto(chaves, tmp_path):
    antigo = tmp_path / "projeto" / ".env.kaggle"
    antigo.write_text('KAGGLE_LLM_API_KEY="novo"\n')
    kaggle_llm.migrar_segredos()
    assert not antigo.exists()
    assert kaggle_llm.read_env()["KAGGLE_LLM_API_KEY"] == "novo"


def test_nao_sobrescreve_segredo_mais_novo(chaves, tmp_path):
    chaves.mkdir(parents=True)
    (chaves / ".env.kaggle").write_text('KAGGLE_LLM_API_KEY="atual"\n')
    antigo = tmp_path / "projeto" / ".env.kaggle"
    antigo.write_text('KAGGLE_LLM_API_KEY="velho"\n')
    velho = time.time() - 3600
    os.utime(antigo, (velho, velho))
    kaggle_llm.migrar_segredos()
    assert kaggle_llm.read_env()["KAGGLE_LLM_API_KEY"] == "atual"


def test_template_do_servidor_renderiza_e_compila():
    modelo = kaggle_llm.TEMPLATE.read_text()
    assert modelo.count("__CONFIG_JSON__") == 1
    config = {
        "api_key": "kgl-teste",
        "model_repo": "r",
        "model_file": "f",
        "alias": "a",
        "ctx": 1,
        "llama_tag": "b1",
        "idle_minutes": 20,
        "max_hours": 1,
    }
    codigo = modelo.replace("__CONFIG_JSON__", json.dumps(config))
    compile(codigo, "servidor_llm.py", "exec")
    assert codigo.count("kgl-teste") == 1  # a chave aparece só na linha CONFIG


def test_catalogo_de_modelos_do_kaggle_cabe_em_2_t4():
    for nome, m in kaggle_llm.MODELOS.items():
        assert {"repo", "file", "alias", "ctx", "gb"} <= set(m), nome
        assert m["gb"] <= 26, f"{nome} não cabe em 2x T4 com folga para o contexto"


@pytest.mark.parametrize("usado", ["1601.5s", "1601.269887.0s"])  # o 2º formato veio da API real
def test_cota_de_gpu(monkeypatch, usado):
    saida = json.dumps({"gpuQuota": {"totalTimeAllowed": "21600s", "timeUsed": usado, "timeReserved": "0s"}})

    def falso_run(*args, **kwargs):
        return subprocess.CompletedProcess(args, 0, stdout=saida + "\n", stderr="")

    monkeypatch.setattr(kaggle_llm, "kaggle_bin", lambda: "/usr/bin/true")
    monkeypatch.setattr(kaggle_llm.subprocess, "run", falso_run)
    assert kaggle_llm.gpu_quota_restante() == 19998  # 21600 - 1601,x, truncado


def test_cota_desconhecida_vira_none(monkeypatch):
    monkeypatch.setattr(kaggle_llm, "kaggle_bin", lambda: "/usr/bin/true")
    monkeypatch.setattr(
        kaggle_llm.subprocess, "run", lambda *a, **k: subprocess.CompletedProcess(a, 1, stdout="erro", stderr="")
    )
    assert kaggle_llm.gpu_quota_restante() is None


@pytest.mark.rede
def test_arquivos_dos_modelos_existem_no_hugging_face():
    """Usa rede: rode com `pytest -m rede`."""
    import urllib.request

    for nome, m in kaggle_llm.MODELOS.items():
        url = f"https://huggingface.co/api/models/{m['repo']}/tree/main"
        with urllib.request.urlopen(url, timeout=30) as r:
            arquivos = {x["path"] for x in json.load(r)}
        assert m["file"] in arquivos, f"{nome}: {m['file']} não existe em {m['repo']}"


@pytest.mark.parametrize(("estado", "apaga"), [("COMPLETE", True), ("ERROR", True), ("RUNNING", False)])
def test_status_apaga_a_url_de_um_run_encerrado(chaves, monkeypatch, capsys, estado, apaga):
    url = "https://velho.trycloudflare.com/v1"
    kaggle_llm.write_env({"KAGGLE_LLM_BASE_URL": url, "KAGGLE_LLM_API_KEY": "k", "KAGGLE_LLM_MODEL": "m"})
    saida = f'usuario/agente has status "KernelWorkerStatus.{estado}"'
    monkeypatch.setattr(kaggle_llm, "kaggle_bin", lambda: "/usr/bin/true")
    monkeypatch.setattr(kaggle_llm, "ref", lambda: "usuario/agente")
    monkeypatch.setattr(kaggle_llm, "health", lambda env: "inacessível")
    monkeypatch.setattr(
        kaggle_llm.subprocess, "run", lambda *a, **k: subprocess.CompletedProcess(a, 0, stdout=saida, stderr="")
    )
    kaggle_llm.cmd_status(None)
    env = kaggle_llm.read_env()
    assert env["KAGGLE_LLM_BASE_URL"] == ("" if apaga else url)
    assert env["KAGGLE_LLM_MODEL"] == "m"  # o resto fica
    assert ("URL antiga apagada" in capsys.readouterr().out) is apaga
