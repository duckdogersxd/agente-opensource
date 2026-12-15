"""Seleção de modelos do iniciar.sh, sem rede e com uma pasta de chaves temporária."""

import os
import subprocess

import pytest
from conftest import ROOT


def rodar(tmp_path, chaves=None, extra_env=None):
    pasta = tmp_path / "chaves"
    pasta.mkdir(exist_ok=True)
    if chaves is not None:
        (pasta / ".env").write_text("".join(f"{k}={v}\n" for k, v in chaves.items()))
    env = {
        "PATH": os.environ["PATH"],
        "HOME": str(tmp_path),
        "AGENTE_CHAVES_DIR": str(pasta),
        "AGENTE_SO_MOSTRAR": "1",
        **(extra_env or {}),
    }
    r = subprocess.run([str(ROOT / "iniciar.sh")], env=env, capture_output=True, text=True, timeout=30)
    camadas = {}
    for linha in r.stdout.splitlines():
        if ":" in linha:
            nome, valor = linha.split(":", 1)
            camadas[nome.strip()] = valor.split("(")[0].strip()
    return r, camadas


def test_sem_chaves_falha_com_mensagem(tmp_path):
    r, _ = rodar(tmp_path, chaves={})
    assert r.returncode == 1
    assert "Nenhuma chave" in r.stdout


def test_nvidia_define_as_camadas(tmp_path):
    r, c = rodar(tmp_path, {"NVIDIA_API_KEY": "teste"})
    assert r.returncode == 0, r.stderr
    assert c["Advisor"] == "nvidia/stepfun-ai/step-5-preview"
    assert c["Execução"] == "nvidia/nvidia/nemotron-3.5-super-vl-120b-a12b"
    assert c["Rápido"] == "nvidia/nvidia/nemotron-3.5-lightning-30b-a3b"
    assert c["Auxiliar"] == c["Rápido"]  # Kaggle fora do ar


def test_zen_vira_execucao_e_advisor(tmp_path):
    _, c = rodar(tmp_path, {"OPENCODE_API_KEY": "teste"})
    assert c["Execução"] == c["Advisor"] == "opencode/deepseek-v4.1-flash-free"
    assert c["Rápido"] == "opencode/nemotron-3.5-lightning-free"


def test_zen_com_nvidia_poupa_o_zen_nas_tarefas_simples(tmp_path):
    _, c = rodar(tmp_path, {"OPENCODE_API_KEY": "teste", "NVIDIA_API_KEY": "teste", "GROQ_API_KEY": "teste"})
    assert c["Execução"] == c["Advisor"] == "opencode/deepseek-v4.1-flash-free"
    assert c["Rápido"] == c["Auxiliar"] == "nvidia/nvidia/nemotron-3.5-lightning-30b-a3b"
    assert c["Títulos"] == "groq/openai/gpt-oss-20b"


def test_groq_fica_so_com_os_titulos_quando_ha_outra_chave(tmp_path):
    _, c = rodar(tmp_path, {"NVIDIA_API_KEY": "teste", "GROQ_API_KEY": "teste"})
    assert c["Execução"].startswith("nvidia/")
    assert c["Títulos"] == "groq/openai/gpt-oss-20b"


def test_groq_sozinho_ainda_funciona(tmp_path):
    _, c = rodar(tmp_path, {"GROQ_API_KEY": "teste"})
    assert c["Execução"] == "groq/qwen/qwen3.8-27b"


@pytest.mark.parametrize("var", ["OPENCODE_STRONG_MODEL", "OPENCODE_ADVISOR_MODEL"])
def test_camada_fixada_pelo_usuario(tmp_path, var):
    _, c = rodar(tmp_path, {"NVIDIA_API_KEY": "teste", var: "nvidia/nvidia/nemotron-3-ultra-550b-a55b"})
    assert c["Advisor"] == "nvidia/nvidia/nemotron-3-ultra-550b-a55b"


def test_modelos_escolhidos_sao_ids_conhecidos():
    """Todos os IDs citados no iniciar.sh precisam existir no catálogo (lista conferida à mão)."""
    import re

    ids = set(
        re.findall(
            r'"((?:nvidia|groq|cerebras|openrouter|google|zai|opencode)/[^" ]+)"', (ROOT / "iniciar.sh").read_text()
        )
    )
    conhecidos = {
        "nvidia/nvidia/nemotron-3.5-super-vl-120b-a12b",
        "nvidia/stepfun-ai/step-5-preview",
        "nvidia/nvidia/nemotron-3.5-lightning-30b-a3b",
        "openrouter/nvidia/nemotron-3.5-super-vl:free",
        "openrouter/nvidia/nemotron-3-ultra-550b-a55b:free",
        "openrouter/nvidia/nemotron-3.5-lightning:free",
        "opencode/deepseek-v4.1-flash-free",
        "opencode/nemotron-3.5-lightning-free",
        "cerebras/qwen-3.8-27b",
        "cerebras/gpt-oss-120b",
        "google/gemma-4-31b-it",
        "zai/glm-4.7-flash",
        "groq/qwen/qwen3.8-27b",
        "groq/openai/gpt-oss-120b",
        "groq/openai/gpt-oss-20b",
    }
    assert ids <= conhecidos, f"IDs novos: confira com `opencode models` e atualize o teste: {ids - conhecidos}"
