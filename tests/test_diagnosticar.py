"""O diagnóstico resume logs e uso sem vazar segredos e reconhece os erros conhecidos."""

import json
from datetime import datetime, timezone

import diagnosticar as d
import pytest

# Valores montados em partes para o gitleaks não confundir o teste com um vazamento.
CHAVE_OR = "sk-" + "or-v1-" + "a" * 40
CHAVE_NV = "nvapi-" + "B" * 30


def linha_log(ts, nivel, run, mensagem, causa=None, extra=""):
    causa = f' cause="{causa}"' if causa else ""
    return f'timestamp={ts} level={nivel} run={run} message="{mensagem}"{causa}{extra}'


ERRO_ZEN = (
    "AI.Error: Account authentication is unavailable\\n    at huH (/$bunfs/root/chunk.js:3:5943)\\n    at SessionStep"
)


def test_redigir_remove_chaves_tokens_e_home():
    texto = (
        f"chave {CHAVE_OR} e {CHAVE_NV}, Authorization: Bearer abc.def-123456789, "
        "url https://x.dev/v1?key=AIzaSyA1234567890123456789012345678901&x=1 em /home/fulano/projeto"
    )
    r = d.redigir(texto, home="/home/fulano")
    for segredo in (CHAVE_OR, CHAVE_NV, "abc.def-123456789", "AIzaSyA12345678901"):
        assert segredo not in r
    assert "[REDIGIDO]" in r
    assert "~/projeto" in r and "/home/fulano" not in r
    assert d.redigir("Account authentication is unavailable") == "Account authentication is unavailable"


def test_ler_logfmt_com_aspas_e_escapes():
    campos = d.ler_logfmt(linha_log("2026-12-16T20:57:17.326Z", "ERROR", "c638", "Failed to drain Session", ERRO_ZEN))
    assert campos["level"] == "ERROR"
    assert campos["run"] == "c638"
    assert campos["message"] == "Failed to drain Session"
    assert campos["cause"].startswith("AI.Error: Account authentication is unavailable")
    assert d.ler_logfmt("linha qualquer sem campos") == {}


def test_entradas_filtra_nivel_e_janela():
    linhas = [
        linha_log("2026-12-16T10:00:00Z", "ERROR", "a", "velho"),
        linha_log("2026-12-16T20:00:00Z", "INFO", "a", "info"),
        linha_log("2026-12-16T20:10:00Z", "WARN", "a", "aviso"),
        linha_log("2026-12-16T20:57:17.326Z", "ERROR", "b", "Failed to drain Session", ERRO_ZEN),
        "lixo",
    ]
    desde = datetime(2026, 12, 16, 12, tzinfo=timezone.utc)
    entradas = d.entradas_relevantes(linhas, desde)
    assert [e["message"] for e in entradas] == ["aviso", "Failed to drain Session"]


def test_agrupar_conta_e_resume_a_causa():
    linhas = [
        linha_log(f"2026-12-16T20:5{i}:00Z", "ERROR", "r", "Failed to drain Session", ERRO_ZEN) for i in range(3)
    ] + [linha_log("2026-12-16T20:40:00Z", "WARN", "r", "failed to load OpenCode provider config", "503")]
    grupos = d.agrupar(d.entradas_relevantes(linhas, datetime(2026, 1, 1, tzinfo=timezone.utc)))
    assert grupos[0]["n"] == 3
    assert grupos[0]["causa"] == "AI.Error: Account authentication is unavailable"
    assert grupos[0]["ultimo"] == "2026-12-16T20:52:00Z"
    assert grupos[1]["n"] == 1


def test_linhas_da_sessao_seguem_o_run():
    linhas = [
        linha_log("2026-12-16T20:56:00Z", "INFO", "r1", "event", extra=" event.data.sessionID=ses_abc"),
        linha_log("2026-12-16T20:57:00Z", "ERROR", "r1", "Failed to drain Session", ERRO_ZEN),
        linha_log("2026-12-16T20:58:00Z", "ERROR", "r2", "outra sessão"),
    ]
    entradas = d.entradas_da_sessao(linhas, "ses_abc")
    assert [e["message"] for e in entradas] == ["Failed to drain Session"]


def test_dicas_para_erros_conhecidos():
    assert "Instabilidade" in d.dica("AI.Error: Account authentication is unavailable")
    assert "/models" in d.dica("429 FreeUsageLimitError")
    assert "Reconecte" in d.dica("OpencodeConsole.SignedOut: Reconnect OpenCode Console to continue.")
    assert "saldo" in d.dica("1113 Insufficient balance")
    assert "./iniciar.sh" in d.dica("configuration normalization diagnostic")
    assert d.dica("erro nunca visto") is None


def test_situacao_do_provedor_pelo_status_http():
    assert d.situacao(200) == "no ar"
    assert d.situacao(401) == "no ar"  # sem chave, 401 quer dizer que o serviço respondeu
    assert d.situacao(429) == "limitando (429)"
    assert d.situacao(503).startswith("fora do ar")
    assert d.situacao(None) == "sem resposta"


def test_resumo_do_uso_por_provedor_e_por_sessao(tmp_path):
    agora = datetime(2026, 12, 16, 21, tzinfo=timezone.utc).timestamp() * 1000
    regs = [
        {"tipo": "requisicao", "t": agora - 60_000, "sessao": "ses_a", "provedor": "opencode", "status": 200},
        {"tipo": "requisicao", "t": agora - 50_000, "sessao": "ses_a", "provedor": "opencode", "status": 503},
        {
            "tipo": "retry",
            "t": agora - 49_000,
            "sessao": "ses_a",
            "provedor": "opencode",
            "status": 503,
            "mensagem": "Account authentication is unavailable",
            "tentativa": 2,
        },
        {"tipo": "requisicao", "t": agora - 40_000, "sessao": "ses_b", "provedor": "cerebras", "status": 200},
        {"tipo": "requisicao", "t": agora - 99 * 3_600_000, "provedor": "groq", "status": 429},
    ]
    arquivo = tmp_path / "uso.jsonl"
    arquivo.write_text("\n".join(json.dumps(r) for r in regs) + "\n{quebrado\n")
    registros = d.ler_uso(arquivo)
    assert len(registros) == 5

    linhas = d.resumo_uso(registros, desde_ms=agora - 24 * 3_600_000)
    assert "opencode: 2 requisições, 1 com erro, 1 nova(s) tentativa(s)" in linhas[0]
    assert "503: Account authentication is unavailable" in linhas[0]
    assert any(linha.startswith("cerebras: 1 requisições, 0 com erro") for linha in linhas)
    assert not any("groq" in linha for linha in linhas)

    so_a = d.resumo_uso(registros, desde_ms=0, sessao="ses_a")
    assert len(so_a) == 1 and so_a[0].startswith("opencode")
    assert d.ler_uso(tmp_path / "nao-existe.jsonl") == []


def test_id_de_sessao_invalido_diz_onde_achar_o_id(capsys):
    import pytest

    with pytest.raises(SystemExit):
        d.main(["--sessao", "ses_..."])
    erro = capsys.readouterr().err
    assert "opencode session list" in erro


def test_resumo_do_uso_ignora_passos_e_eventos_sem_provedor():
    regs = [
        {"tipo": "evento", "t": 1, "sessao": "s", "nome": "session.compaction.ended"},
        {"tipo": "passo", "t": 1, "provedor": "opencode", "entrada": 1, "saida": 1, "cacheLido": 0},
        {"tipo": "requisicao", "t": 1, "provedor": "opencode", "status": 200},
    ]
    assert d.resumo_uso(regs, desde_ms=0) == ["opencode: 1 requisições, 0 com erro, 0 nova(s) tentativa(s)"]


# Os mesmos formatos que .opencode/lib/segredos.ts reconhece (tests/plugins/segredos.test.ts e
# memoria.test.ts); montados em partes para o gitleaks e o detect-private-key não reclamarem.
EXEMPLOS_DE_SEGREDO = [
    "sk-" + "or-v1-" + "a" * 40,
    "nvapi-" + "B" * 30,
    "gsk_" + "c" * 30,
    "csk-" + "d" * 30,
    "oc_sk" + "e" * 20,
    "kgl_" + "f" * 20,
    "AIza" + "g" * 35,
    "AQ.Ab" + "h" * 20,
    "AKIA" + "ABCDEFGHIJKLMNOP",
    "ghp_" + "i" * 36,
    "github_pat_" + "j" * 30,
    "xoxb-" + "1234567890-abc",
    "eyJ" + "k" * 12 + "." + "l" * 12 + "." + "m" * 12,
    "-----BEGIN OPENSSH " + "PRIVATE KEY-----",
    "API_KEY=" + "n" * 20,
    "postgres://usuario:" + "segredo123@db.local/app",
]


@pytest.mark.parametrize("segredo", EXEMPLOS_DE_SEGREDO)
def test_redigir_cobre_os_mesmos_formatos_da_biblioteca_dos_plugins(segredo):
    texto = f"erro: {segredo} fim"
    redigido = d.redigir(texto, home="")
    assert "[REDIGIDO]" in redigido, segredo
    assert segredo not in redigido


def test_dica_do_429_so_casa_com_o_codigo_isolado():
    assert d.dica("2× 429: rate limit") is not None
    assert d.dica("erro 429 em groq") is not None
    assert d.dica("ses_ab1429cd travou") is None
    assert d.dica("processo 14290 encerrado") is None


def test_sessao_sem_registro_avisa_em_vez_de_sair_vazio(monkeypatch, tmp_path):
    monkeypatch.setattr(d, "LOG_OPENCODE", tmp_path / "opencode.log")
    monkeypatch.setattr(d, "USO", tmp_path / "uso.jsonl")
    (tmp_path / "opencode.log").write_text('timestamp=2026-12-16T20:00:00Z level=ERROR run=r message="x"\n')
    monkeypatch.setattr(d, "_rodar", lambda *a, **k: "")
    texto = d.relatorio(24, "ses_naoexiste", com_rede=False)
    assert "Nenhum registro da sessão ses_naoexiste" in texto
