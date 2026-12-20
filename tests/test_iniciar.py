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
        "AGENTE_SEM_VALIDAR": "1",  # a validação do catálogo tem testes próprios, com um opencode falso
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


def test_kilo_vem_antes_do_openrouter(tmp_path):
    _, c = rodar(tmp_path, {"KILO_API_KEY": "t", "OPENROUTER_API_KEY": "t"})
    assert c["Execução"] == "kilo/kilo-auto/free"
    assert c["Advisor"] == "kilo/nvidia/nemotron-3-ultra-550b-a55b:free"


def test_aihubmix_e_vercel_nao_entram_sozinhos(tmp_path):
    r, _ = rodar(tmp_path, {"AIHUBMIX_API_KEY": "t", "AI_GATEWAY_API_KEY": "t"})
    assert r.returncode == 1  # sem chave da escolha automática: pede uma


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
            r'"((?:nvidia|groq|cerebras|openrouter|google|zai|opencode|kilo)/[^" ]+)"',
            (ROOT / "iniciar.sh").read_text(),
        )
    )
    conhecidos = {
        "nvidia/nvidia/nemotron-3.5-super-vl-120b-a12b",
        "nvidia/stepfun-ai/step-5-preview",
        "nvidia/nvidia/nemotron-3.5-lightning-30b-a3b",
        "kilo/kilo-auto/free",
        "kilo/nvidia/nemotron-3-ultra-550b-a55b:free",
        "kilo/nvidia/nemotron-3.5-lightning:free",
        "openrouter/nvidia/nemotron-3.5-super-vl:free",
        "openrouter/nvidia/nemotron-3-ultra-550b-a55b:free",
        "openrouter/nvidia/nemotron-3.5-lightning:free",
        "opencode/deepseek-v4.1-flash-free",
        "opencode/nemotron-3.5-lightning-free",
        "cerebras/qwen-3.8-27b",
        "cerebras/gpt-oss-120b",
        "google/gemini-3.5-flash-lite",
        "zai/glm-4.7-flash",
        "groq/qwen/qwen3.8-27b",
        "groq/openai/gpt-oss-120b",
        "groq/openai/gpt-oss-20b",
    }
    assert ids <= conhecidos, f"IDs novos: confira com `opencode models` e atualize o teste: {ids - conhecidos}"


def test_cerebras_assume_rapido_e_auxiliar(tmp_path):
    _, c = rodar(tmp_path, {"OPENCODE_API_KEY": "t", "NVIDIA_API_KEY": "t", "CEREBRAS_API_KEY": "t"})
    assert c["Execução"] == "opencode/deepseek-v4.1-flash-free"
    assert c["Rápido"] == c["Auxiliar"] == "cerebras/qwen-3.8-27b"


def test_titulos_vao_para_a_cerebras_mesmo_com_chave_do_groq(tmp_path):
    _, c = rodar(tmp_path, {"OPENCODE_API_KEY": "t", "CEREBRAS_API_KEY": "t", "GROQ_API_KEY": "t"})
    assert c["Títulos"] == "cerebras/qwen-3.8-27b"


def test_resumos_usam_o_modelo_da_conversa(tmp_path):
    # o mesmo modelo resume 3x mais rápido que a NVIDIA (7,5 s contra 23 s com 140 mil tokens)
    # e reaproveita o cache do prefixo da conversa; o corte em 60% sempre cabe no contexto dele
    for chaves in (
        {"OPENCODE_API_KEY": "t", "NVIDIA_API_KEY": "t", "CEREBRAS_API_KEY": "t"},
        {"OPENCODE_API_KEY": "t"},
        {"NVIDIA_API_KEY": "t"},
    ):
        _, c = rodar(tmp_path, chaves)
        assert c["Resumos"] == c["Execução"], chaves


def test_documentacao_cita_os_modelos_que_o_iniciar_escolhe(tmp_path):
    """Evita docs desatualizadas: os modelos gratuitos mudam toda semana."""
    import re

    chaves = {k: "t" for k in ("OPENCODE_API_KEY", "NVIDIA_API_KEY", "CEREBRAS_API_KEY", "GROQ_API_KEY")}
    _, c = rodar(tmp_path, chaves)
    docs = {nome: (ROOT / nome).read_text() for nome in ("README.md", "README.en.md", "AGENTS.md", "docs/modelos.md")}
    for camada in ("Advisor", "Execução", "Rápido", "Títulos", "Resumos"):
        nome = c[camada].rsplit("/", 1)[-1]
        nucleo = re.sub(r"-\d+b(-a\d+b)?$", "", nome)  # nemotron-3.5-super-vl-120b-a12b -> nemotron-3.5-super-vl
        for arquivo, texto in docs.items():
            if arquivo == "AGENTS.md" and camada == "Títulos":
                continue  # o AGENTS.md não lista a camada de títulos
            assert nucleo in texto, f"{arquivo} não cita o modelo da camada {camada} ({c[camada]})"


TODAS = {
    "OPENCODE_API_KEY": "t",
    "NVIDIA_API_KEY": "t",
    "CEREBRAS_API_KEY": "t",
    "GROQ_API_KEY": "t",
}


def test_reservas_do_run_sao_os_outros_provedores_na_ordem_sem_o_groq(tmp_path):
    chaves = {k: "teste" for k in ("OPENCODE_API_KEY", "NVIDIA_API_KEY", "KILO_API_KEY", "GROQ_API_KEY")}
    _, c = rodar(tmp_path, chaves)
    assert c["Reservas"].split(", ") == ["nvidia/nvidia/nemotron-3.5-super-vl-120b-a12b", "kilo/kilo-auto/free"]


def test_sem_outro_provedor_nao_ha_reservas(tmp_path):
    _, c = rodar(tmp_path, {"OPENCODE_API_KEY": "teste", "GROQ_API_KEY": "teste"})
    assert "Reservas" not in c


def test_reservas_definidas_a_mao_ou_desligadas(tmp_path):
    chaves = {"OPENCODE_API_KEY": "teste", "NVIDIA_API_KEY": "teste"}
    _, c = rodar(tmp_path, chaves, {"AGENTE_RESERVAS": "zai/glm-4.7-flash"})
    assert c["Reservas"] == "zai/glm-4.7-flash"
    _, c = rodar(tmp_path, chaves, {"AGENTE_SEM_RESERVA": "1"})
    assert "Reservas" not in c


def test_execucao_fixada_nao_aparece_nas_reservas(tmp_path):
    chaves = {"OPENCODE_API_KEY": "teste", "NVIDIA_API_KEY": "teste"}
    _, c = rodar(tmp_path, chaves, {"OPENCODE_MODEL": "nvidia/nvidia/nemotron-3.5-super-vl-120b-a12b"})
    assert c["Reservas"] == "opencode/deepseek-v4.1-flash-free"


def test_execucao_no_kaggle_e_modo_privado_nada_sai_para_outros_provedores(tmp_path):
    """Quem fixa o Kaggle para código confidencial não pode vazar a conversa por outra camada."""
    r, c = rodar(tmp_path, TODAS, {"OPENCODE_MODEL": "kaggle/qwen3.6-35b-a3b"})
    assert r.returncode == 0, r.stderr
    for camada in ("Advisor", "Execução", "Rápido", "Títulos", "Resumos", "Auxiliar"):
        assert c[camada] == "kaggle/qwen3.6-35b-a3b", camada
    assert "modo privado" in r.stdout
    assert "Reservas" not in c  # o agente run também não troca para fora do Kaggle


def test_modo_privado_respeita_camada_definida_de_proposito(tmp_path):
    r, c = rodar(
        tmp_path, TODAS, {"OPENCODE_MODEL": "kaggle/qwen3.6-35b-a3b", "OPENCODE_SMALL_MODEL": "groq/openai/gpt-oss-20b"}
    )
    assert c["Títulos"] == "groq/openai/gpt-oss-20b"
    assert c["Resumos"] == "kaggle/qwen3.6-35b-a3b"


def opencode_falso(tmp_path, catalogo):
    """Um `opencode` no PATH que só responde `models` com o catálogo dado (None: falha sem saída)."""
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir(exist_ok=True)
    script = bin_dir / "opencode"
    if catalogo is None:
        script.write_text("#!/bin/sh\nexit 1\n")
    else:
        (tmp_path / "catalogo.txt").write_text("".join(f"{m}\n" for m in catalogo))
        script.write_text(f'#!/bin/sh\n[ "$1" = models ] && cat "{tmp_path / "catalogo.txt"}"\n')
    script.chmod(0o755)
    return {"PATH": f"{bin_dir}:{os.environ['PATH']}", "AGENTE_SEM_VALIDAR": ""}


ZEN = {"OPENCODE_API_KEY": "t"}
CATALOGO_ZEN = ["opencode/deepseek-v4.1-flash-free", "opencode/nemotron-3.5-lightning-free"]


def test_valida_os_modelos_no_catalogo_do_opencode(tmp_path):
    r, c = rodar(tmp_path, ZEN, opencode_falso(tmp_path, CATALOGO_ZEN))
    assert r.returncode == 0, r.stdout + r.stderr
    assert c["Execução"] == "opencode/deepseek-v4.1-flash-free"


def test_modelo_fora_do_catalogo_falha_com_a_camada_e_o_que_fazer(tmp_path):
    env = opencode_falso(tmp_path, ["opencode/nemotron-3.5-lightning-free"])
    r, _ = rodar(tmp_path, ZEN, env)
    assert r.returncode == 1
    assert "opencode/deepseek-v4.1-flash-free (OPENCODE_MODEL)" in r.stdout
    assert "opencode models --standalone" in r.stdout and "AGENTE_SEM_VALIDAR=1" in r.stdout


def test_agente_sem_validar_pula_o_catalogo(tmp_path):
    env = {**opencode_falso(tmp_path, []), "AGENTE_SEM_VALIDAR": "1"}
    r, _ = rodar(tmp_path, ZEN, env)
    assert r.returncode == 0


def test_catalogo_indisponivel_nao_impede_de_abrir(tmp_path):
    # sem resposta do opencode (versão antiga, erro) não dá para validar: abre como antes
    r, _ = rodar(tmp_path, ZEN, opencode_falso(tmp_path, None))
    assert r.returncode == 0, r.stdout + r.stderr


def abrir_privado(tmp_path, bwrap_ok=True, extra=None, privado=True):
    """Abre de verdade (sem AGENTE_SO_MOSTRAR) com um opencode falso que imprime o ambiente recebido."""
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir(exist_ok=True)
    (bin_dir / "opencode").write_text(
        '#!/bin/sh\necho "SEM_REDE=${AGENTE_SEM_REDE:-}"\necho "CONFIG=${OPENCODE_CONFIG_CONTENT:-}"\n'
        'echo "ISOLAR=${AGENTE_ISOLAR_ARQUIVOS:-}"\necho "ISOLADOR=${AGENTE_ISOLADOR:-}"\n'
    )
    (bin_dir / "bwrap").write_text(f"#!/bin/sh\nexit {0 if bwrap_ok else 1}\n")
    for f in ("opencode", "bwrap"):
        (bin_dir / f).chmod(0o755)
    env = {"PATH": f"{bin_dir}:{os.environ['PATH']}", "AGENTE_SO_MOSTRAR": ""}
    if privado:
        env["OPENCODE_MODEL"] = "kaggle/qwen3.6-35b-a3b"
    r, _ = rodar(tmp_path, TODAS, {**env, **(extra or {})})
    saida = dict(
        linha.split("=", 1)
        for linha in r.stdout.splitlines()
        if linha.startswith(("SEM_REDE=", "CONFIG=", "ISOLAR=", "ISOLADOR="))
    )
    return r, saida


def test_modo_privado_tira_a_rede_do_terminal_e_bloqueia_webfetch(tmp_path):
    import json

    r, s = abrir_privado(tmp_path)
    assert r.returncode == 0, r.stdout + r.stderr
    assert s["SEM_REDE"] == "1"
    bloqueios = {p["resource"] for p in json.loads(s["CONFIG"])["policies"] if p["effect"] == "deny"}
    assert {"webfetch:*", "websearch:*"} <= bloqueios
    assert "sem rede" in r.stdout


def test_modo_privado_sem_bwrap_avisa_e_ainda_bloqueia_webfetch(tmp_path):
    r, s = abrir_privado(tmp_path, bwrap_ok=False)
    assert s["SEM_REDE"] == ""
    assert "webfetch:*" in s["CONFIG"]
    assert "aviso" in r.stdout and "bubblewrap" in r.stdout


def test_agente_rede_mantem_a_rede_no_modo_privado(tmp_path):
    _, s = abrir_privado(tmp_path, extra={"AGENTE_REDE": "1"})
    assert (s["SEM_REDE"], s["CONFIG"]) == ("", "")


def test_fora_do_modo_privado_a_rede_continua(tmp_path):
    _, s = abrir_privado(tmp_path, privado=False)
    assert (s["SEM_REDE"], s["CONFIG"]) == ("", "")


def test_modo_privado_nao_apaga_a_config_extra_do_usuario(tmp_path):
    r, s = abrir_privado(tmp_path, extra={"OPENCODE_CONFIG_CONTENT": '{"share":"disabled"}'})
    assert s["CONFIG"] == '{"share":"disabled"}'
    assert s["SEM_REDE"] == "1"
    assert "webfetch" in r.stdout  # avisa que o webfetch não foi bloqueado


def test_isolamento_de_arquivos_ligado_quando_o_bwrap_funciona(tmp_path):
    r, s = abrir_privado(tmp_path, privado=False)
    assert s["ISOLAR"] == "1"
    assert "grava só no projeto" in r.stdout


def test_isolamento_de_arquivos_sem_bwrap_nem_landlock_avisa_e_abre(tmp_path):
    r, s = abrir_privado(tmp_path, bwrap_ok=False, privado=False, extra={"AGENTE_SEM_LANDLOCK": "1"})
    assert r.returncode == 0
    assert s["ISOLAR"] == ""
    assert "pode gravar fora do projeto" in r.stdout
    assert "não deixa usá-lo" in r.stdout  # o bwrap (falso) existe, mas não roda


def test_isolamento_de_arquivos_pelo_landlock_quando_o_bwrap_nao_roda(tmp_path):
    if subprocess.run(["python3", "-I", str(ROOT / ".opencode/bin/landlock.py"), "--testar"]).returncode:
        pytest.skip("kernel sem Landlock")
    r, s = abrir_privado(tmp_path, bwrap_ok=False, privado=False)
    assert (s["ISOLAR"], s["ISOLADOR"]) == ("1", "landlock")
    assert "pelo Landlock" in r.stdout


def test_isolamento_de_arquivos_prefere_o_bwrap(tmp_path):
    _, s = abrir_privado(tmp_path, privado=False)
    assert s["ISOLADOR"] == "bwrap"


def test_agente_sem_isolamento_desliga_o_isolamento_de_arquivos(tmp_path):
    r, s = abrir_privado(tmp_path, privado=False, extra={"AGENTE_SEM_ISOLAMENTO": "1"})
    assert s["ISOLAR"] == ""
    assert "grava só no projeto" not in r.stdout


def test_avisa_quando_o_catalogo_gratuito_muda(tmp_path):
    r, _ = rodar(tmp_path, ZEN, opencode_falso(tmp_path, CATALOGO_ZEN))
    assert "catálogo gratuito" not in r.stdout  # primeira vez: só guarda
    r, _ = rodar(tmp_path, ZEN, opencode_falso(tmp_path, [*CATALOGO_ZEN, "opencode/novo-free"]))
    assert r.returncode == 0
    assert "novos: opencode/novo-free" in r.stdout
    r, _ = rodar(tmp_path, ZEN, {**opencode_falso(tmp_path, CATALOGO_ZEN), "AGENTE_CATALOGO": "1"})
    assert "saíram: opencode/novo-free" in r.stdout
    assert "opencode/deepseek-v4.1-flash-free  [camada advisor, camada execução, camada resumos]" in r.stdout
