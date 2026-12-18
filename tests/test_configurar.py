"""Assistente `agente configurar`: grava as chaves sem mostrá-las, com HOME temporário e sem rede."""

import json
import stat
import subprocess
import sys

from conftest import ROOT

sys.path.insert(0, str(ROOT / "scripts"))
import configurar  # noqa: E402

CHAVE = "chave-de-teste-0123456789abcdef"


def test_salvar_chave_troca_ou_acrescenta_sem_mexer_no_resto(tmp_path):
    arquivo = tmp_path / "chaves" / ".env"
    configurar.salvar_chave(arquivo, "NVIDIA_API_KEY", "a" * 20)
    assert stat.S_IMODE(arquivo.stat().st_mode) == 0o600
    assert stat.S_IMODE(arquivo.parent.stat().st_mode) == 0o700
    arquivo.write_text("# comentário\nNVIDIA_API_KEY=velha\nOUTRA=1\n")
    configurar.salvar_chave(arquivo, "NVIDIA_API_KEY", "nova" * 5)
    configurar.salvar_chave(arquivo, "KILO_API_KEY", "kilo" * 5)
    assert arquivo.read_text() == f"# comentário\nNVIDIA_API_KEY={'nova' * 5}\nOUTRA=1\nKILO_API_KEY={'kilo' * 5}\n"


def test_ler_chaves_ignora_vazias_e_comentarios(tmp_path):
    arquivo = tmp_path / ".env"
    arquivo.write_text('# X_API_KEY=nao\nNVIDIA_API_KEY=\nGROQ_API_KEY="abc"\n')
    assert configurar.ler_chaves(arquivo) == {"GROQ_API_KEY": "abc"}


def test_chave_valida_recusa_o_que_nao_parece_chave():
    assert configurar.chave_valida(CHAVE) is None
    assert "curta" in configurar.chave_valida("abc")
    assert "espaço" in configurar.chave_valida("abc def ghi jkl mno")
    assert "endereço" in configurar.chave_valida("https://build.nvidia.com/x")


def test_status_mostra_nomes_e_nunca_valores(tmp_path):
    arquivo = tmp_path / ".env"
    arquivo.write_text(f"OPENCODE_API_KEY={CHAVE}\nCEREBRAS_API_KEY={CHAVE}\n")
    texto = configurar.status(arquivo)
    assert "[OK] OpenCode Zen" in texto and "[  ] NVIDIA" in texto
    assert "outras preenchidas: CEREBRAS_API_KEY" in texto
    assert CHAVE not in texto


def test_assistente_guarda_a_chave_colada_e_pula_as_vazias(tmp_path, monkeypatch, capsys):
    arquivo = tmp_path / ".env"
    coladas = iter(["curta", CHAVE, "", "", "", ""])  # 1ª recusada, depois Zen; pula o resto
    monkeypatch.setattr(configurar.getpass, "getpass", lambda prompt: next(coladas))
    monkeypatch.setattr("builtins.input", lambda prompt: "n")  # não testar agora
    assert configurar.assistente(arquivo) == 0
    assert configurar.ler_chaves(arquivo) == {"OPENCODE_API_KEY": CHAVE}
    saida = capsys.readouterr().out
    assert "Não parece uma chave" in saida and "https://opencode.ai/auth" in saida
    assert CHAVE not in saida


def test_assistente_sem_nenhuma_chave_avisa(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(configurar.getpass, "getpass", lambda prompt: "")
    assert configurar.assistente(tmp_path / ".env") == 1
    assert "Nenhuma chave configurada" in capsys.readouterr().out


def test_testar_entende_a_resposta_e_o_erro_do_opencode(monkeypatch):
    def rodando(saida):
        return lambda cmd, **kw: subprocess.CompletedProcess(cmd, 0, stdout=saida, stderr="")

    ok = json.dumps({"type": "text", "part": {"text": "OK"}})
    monkeypatch.setattr(configurar.subprocess, "run", rodando(ok))
    assert configurar.testar(configurar.PROVEDORES[0]) == (True, "respondeu")

    erro = json.dumps({"type": "error", "error": {"message": "Invalid credential"}})
    monkeypatch.setattr(configurar.subprocess, "run", rodando(erro))
    assert configurar.testar(configurar.PROVEDORES[0]) == (False, "Invalid credential")


def test_cota_esgotada_nao_e_chave_errada():
    assert configurar.no_limite("Free usage limit reached. Connect a provider or subscribe")
    assert configurar.no_limite("429 Too Many Requests")
    assert not configurar.no_limite("Invalid credential")


def test_modelos_de_teste_sao_os_que_o_iniciar_conhece():
    texto = (ROOT / "iniciar.sh").read_text()
    for p in configurar.PROVEDORES:
        assert p["var"] in texto, p["var"]
        assert p["modelo"] in texto, p["modelo"]
