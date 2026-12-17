"""O acompanhamento narra contexto, resumos, trocas de modelo e limites a partir do uso.jsonl."""

import json
from datetime import datetime

import acompanhar as a
import pytest

ZEN = {"provedor": "opencode", "modelo": "deepseek-v4.1-flash-free"}
CEREBRAS = {"provedor": "cerebras", "modelo": "qwen-3.8-27b"}


def t(hms: str) -> float:
    return datetime.fromisoformat(f"2026-12-16T{hms}").timestamp() * 1000


def passo(hms, contexto, cache, limite=200_000, modelo=ZEN, sessao="ses_a", saida=100):
    return {
        "tipo": "passo",
        "t": t(hms),
        "sessao": sessao,
        "entrada": contexto - cache,
        "cacheLido": cache,
        "saida": saida,
        "raciocinio": 0,
        **({"limite": limite} if limite else {}),
        **modelo,
    }


def narrar(registros, **kw):
    n = a.Narrador(**kw)
    return [linha for r in registros for linha in n.narrar(r)]


def test_passo_mostra_contexto_em_relacao_ao_limite_e_cache():
    linha, aviso = narrar([passo("18:13:39", 149_868, 124_928)])
    assert "AVISO" in aviso
    assert linha.startswith("18:13:39 ses_a")
    assert "opencode/deepseek-v4.1-flash-free" in linha
    assert "contexto 150k/200k (75%)" in linha
    assert "cache 83%" in linha


def test_sem_limite_conhecido_mostra_so_o_tamanho():
    (linha,) = narrar([passo("10:00:00", 50_000, 40_000, limite=None)])
    assert "contexto 50k " in linha and "/" not in linha.split("contexto")[1].split()[0]


def test_resumo_comeca_e_e_aplicado_pela_queda_do_contexto():
    linhas = narrar(
        [
            passo("18:12:21", 89_808, 87_424),
            {
                "tipo": "requisicao",
                "t": t("18:12:25"),
                "sessao": "ses_a",
                "tipoChamada": "compaction",
                "provedor": "nvidia",
                "modelo": "nvidia/nemotron-3.5-super-vl-120b-a12b",
                "status": 200,
            },
            passo("18:13:39", 149_868, 124_928),
            passo("18:13:42", 16_676, 1_920),
        ]
    )
    texto = "\n".join(linhas)
    assert "RESUMO começou (nvidia/nvidia/nemotron-3.5-super-vl-120b-a12b)" in texto
    assert "RESUMO aplicado: 150k → 17k" in texto
    # cache baixo logo depois do resumo é esperado: não gera alerta
    assert "ALERTA" not in texto


def test_evento_de_compactacao_do_servidor_tambem_marca_o_resumo():
    linhas = narrar([{"tipo": "evento", "t": t("18:13:41"), "sessao": "ses_a", "nome": "session.compaction.ended"}])
    assert linhas == ["18:13:41 ses_a RESUMO evento do servidor: session.compaction.ended"]


def test_resumo_que_falhou_aparece_como_erro_com_a_duracao():
    linhas = narrar(
        [
            {"tipo": "evento", "t": t("20:33:17"), "sessao": "ses_a", "nome": "session.compaction.started"},
            {"tipo": "evento", "t": t("20:33:20"), "sessao": "ses_a", "nome": "session.compaction.delta"},
            {"tipo": "evento", "t": t("20:36:40"), "sessao": "ses_a", "nome": "session.compaction.failed"},
        ]
    )
    assert linhas[-1] == (
        "20:36:40 ses_a ERRO o resumo falhou ou foi interrompido depois de 203 s "
        "(o contexto continua cheio; veja docs/contexto.md)"
    )


def test_alerta_de_cache_perdido_num_contexto_grande():
    linhas = narrar([passo("18:12:41", 124_124, 113_024), passo("18:13:28", 136_419, 1_024)])
    assert any("ALERTA cache 1% com 136k de contexto" in linha for linha in linhas)


def test_aviso_quando_o_contexto_chega_perto_do_resumo():
    linhas = narrar(
        [passo("10:00:00", 100_000, 90_000), passo("10:00:05", 126_000, 100_000), passo("10:00:10", 130_000, 120_000)],
        gatilho=0.75,
    )
    avisos = [linha for linha in linhas if "AVISO" in linha]
    assert len(avisos) == 1  # avisa uma vez, não a cada passo
    assert "63% do limite" in avisos[0] and "o resumo entra perto de 75% (150k)" in avisos[0]


def test_aviso_de_limite_de_requisicoes_quase_no_fim():
    linhas = narrar(
        [
            {
                "tipo": "requisicao",
                "t": t("10:00:00"),
                "sessao": "ses_a",
                "tipoChamada": "title",
                "status": 200,
                "provedor": "groq",
                "modelo": "openai/gpt-oss-20b",
                "limites": {
                    "x-ratelimit-limit-requests": "100",
                    "x-ratelimit-remaining-requests": "7",
                    "x-ratelimit-reset-requests": "14m24s",
                },
            },
            {
                "tipo": "requisicao",
                "t": t("10:00:01"),
                "sessao": "ses_a",
                "tipoChamada": "title",
                "status": 200,
                "provedor": "groq",
                "modelo": "openai/gpt-oss-20b",
                "limites": {"x-ratelimit-limit-requests": "100", "x-ratelimit-remaining-requests": "60"},
            },
        ]
    )
    assert linhas == ["10:00:00 ses_a LIMITE groq/openai/gpt-oss-20b: restam 7 de 100 requisições (renova em 14m24s)"]


def test_troca_de_modelo_explica_cache_e_limite_novo():
    linhas = narrar([passo("10:00:00", 80_000, 70_000), passo("10:05:00", 82_000, 0, limite=131_072, modelo=CEREBRAS)])
    troca = [linha for linha in linhas if "TROCA" in linha]
    assert troca == [
        "10:05:00 ses_a TROCA DE MODELO opencode/deepseek-v4.1-flash-free → cerebras/qwen-3.8-27b "
        "(o cache recomeça; limite agora 131k, resumo perto de 98k)"
    ]
    assert not any("ALERTA" in linha for linha in linhas)  # cache zerado na troca é esperado


def test_retry_e_erros_mostram_o_motivo():
    linhas = narrar(
        [
            {
                "tipo": "retry",
                "t": t("17:58:53"),
                "sessao": "ses_a",
                "status": 503,
                "tentativa": 2,
                "mensagem": "Account authentication is unavailable",
                **ZEN,
            },
            {
                "tipo": "requisicao",
                "t": t("17:59:00"),
                "sessao": "ses_a",
                "tipoChamada": "primary",
                "status": 429,
                **ZEN,
            },
            {
                "tipo": "requisicao",
                "t": t("17:59:01"),
                "sessao": "ses_a",
                "tipoChamada": "primary",
                "status": 200,
                **ZEN,
            },
        ]
    )
    assert linhas == [
        "17:58:53 ses_a RETRY 503 em opencode/deepseek-v4.1-flash-free: Account authentication is unavailable "
        "(nova tentativa 1)",
        "17:59:00 ses_a ERRO 429 em opencode/deepseek-v4.1-flash-free (primary)",
    ]


def test_sessoes_separadas_nao_se_misturam_e_filtro_por_sessao():
    regs = [passo("10:00:00", 80_000, 70_000, sessao="ses_a"), passo("10:00:01", 20_000, 0, sessao="ses_b")]
    assert not any("RESUMO" in linha for linha in narrar(regs))
    so_b = narrar(regs, sessao="ses_b")
    assert len(so_b) == 1 and "ses_b" in so_b[0]


def test_gatilho_vem_do_buffer_do_opencode_jsonc(tmp_path):
    cfg = tmp_path / "opencode.jsonc"
    cfg.write_text('{\n  // comentário\n  "compaction": { "auto": true, "buffer": "30%" }\n}\n')
    assert a.gatilho_do_config(cfg) == pytest.approx(0.70)
    cfg.write_text("{}")
    assert a.gatilho_do_config(cfg) == pytest.approx(0.75)
    assert a.gatilho_do_config(tmp_path / "nao-existe") == pytest.approx(0.75)


def test_seguir_le_linhas_novas_e_sobrevive_a_rotacao(tmp_path):
    arq = tmp_path / "uso.jsonl"
    arq.write_text(json.dumps(passo("10:00:00", 1000, 0)) + "\n")
    leitor = a.Seguidor(arq, do_inicio=False)
    assert leitor.novos() == []  # começa do fim
    with arq.open("a") as f:
        f.write(json.dumps(passo("10:00:01", 2000, 0)) + "\n{incompleta")
    assert [r["entrada"] for r in leitor.novos()] == [2000]  # linha sem \n fica para depois
    with arq.open("a") as f:
        f.write(' "x": 1}\n')
    assert leitor.novos() == []  # a linha completada não é JSON válido: ignorada
    arq.rename(tmp_path / "uso.jsonl.1")  # rotação do plugin
    arq.write_text(json.dumps(passo("10:00:02", 3000, 0)) + "\n")
    assert [r["entrada"] for r in leitor.novos()] == [3000]


def test_historico_respeita_a_janela(tmp_path):
    arq = tmp_path / "uso.jsonl"
    arq.write_text("\n".join(json.dumps(r) for r in [passo("09:00:00", 1000, 0), passo("10:00:00", 2000, 0)]) + "\n")
    linhas = a.historico(arq, desde_ms=t("09:30:00"), narrador=a.Narrador())
    assert len(linhas) == 1 and linhas[0].startswith("10:00:00")


def test_orcamento_avisa_uma_vez_em_80_e_em_100_por_dia_em_todas_as_sessoes():
    regs = [
        passo("09:00:00", 40_000, 0, saida=0, sessao="ses_a"),
        passo("10:00:00", 45_000, 0, saida=0, sessao="ses_b"),  # 85k: passa de 80%
        passo("11:00:00", 1_000, 0, saida=0, sessao="ses_b"),  # não repete
        passo("12:00:00", 20_000, 0, saida=0, sessao="ses_a"),  # 106k: excedido
    ]
    alertas = [linha for linha in narrar(regs, sessao="ses_a", orcamento={"opencode": 100_000}) if "ORÇAMENTO" in linha]
    assert alertas == [
        "10:00:00 ORÇAMENTO opencode: 85k de 100k tokens hoje (85%): perto do fim",
        "12:00:00 ORÇAMENTO opencode: 106k de 100k tokens hoje (106%): excedido",
    ]
    # outro dia recomeça a contagem (e os avisos); provedor sem orçamento não gera alerta
    amanha = {**passo("09:00:00", 90_000, 0, saida=0), "t": t("09:00:00") + 86_400_000}
    n = a.Narrador(orcamento={"opencode": 100_000})
    for r in regs:
        n.narrar(r)
    assert [linha for linha in n.narrar(amanha) if "ORÇAMENTO" in linha] == [
        "09:00:00 ORÇAMENTO opencode: 90k de 100k tokens hoje (90%): perto do fim"
    ]
    assert not [
        linha
        for linha in narrar([passo("09:00:00", 999_999, 0, modelo=CEREBRAS)], orcamento={"opencode": 1})
        if "ORÇAMENTO" in linha
    ]


def test_ler_orcamento_do_ambiente_ou_so_da_linha_do_env(tmp_path, monkeypatch):
    assert a.ler_orcamento("opencode=5M, cerebras=200k, ruim, x=0") == {"opencode": 5_000_000, "cerebras": 200_000}
    env = tmp_path / ".env"
    env.write_text("NVIDIA_API_KEY=valor\nAGENTE_ORCAMENTO='groq=1k'\n")
    monkeypatch.delenv("AGENTE_ORCAMENTO", raising=False)
    assert a.orcamento_configurado(env) == {"groq": 1000}
    monkeypatch.setenv("AGENTE_ORCAMENTO", "nvidia=2M")
    assert a.orcamento_configurado(env) == {"nvidia": 2_000_000}
    monkeypatch.delenv("AGENTE_ORCAMENTO")
    assert a.orcamento_configurado(tmp_path / "nao-existe") == {}
