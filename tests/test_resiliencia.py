"""O provedor falso segue o roteiro e o bench/resiliencia.py avalia os cenários (sem OpenCode)."""

import json
import sys
import threading
import urllib.error
import urllib.request

import pytest
from conftest import ROOT

sys.path.insert(0, str(ROOT / "bench"))
import provedor_falso as pf  # noqa: E402
import resiliencia as res  # noqa: E402

FERRAMENTAS = [{"type": "function", "function": {"name": "read", "parameters": {}}}]


@pytest.fixture
def provedor():
    def abrir(**kw):
        p = pf.Provedor(**kw)
        srv = pf.servidor(p)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        abertos.append(srv)
        return p, f"http://127.0.0.1:{srv.server_address[1]}/v1/chat/completions"

    abertos = []
    yield abrir
    for s in abertos:
        s.shutdown()


def pedir(url, mensagens, ferramentas=True, stream=True):
    corpo = {"model": "agente", "messages": mensagens, "stream": stream}
    if ferramentas:
        corpo["tools"] = FERRAMENTAS
    req = urllib.request.Request(url, json.dumps(corpo).encode(), {"content-type": "application/json"})
    with urllib.request.urlopen(req, timeout=5) as r:
        texto = r.read().decode()
    if not stream:
        return json.loads(texto)
    return [json.loads(linha[6:]) for linha in texto.splitlines() if linha.startswith("data: {")]


USUARIO = {"role": "user", "content": "Leia o README.md e responda CONCLUIDO."}


def test_roteiro_le_o_arquivo_e_depois_conclui(provedor):
    _, url = provedor(tokens_entrada=1234)
    eventos = pedir(url, [USUARIO])
    chamada = next(e for e in eventos if e["choices"] and e["choices"][0]["delta"].get("tool_calls"))
    funcao = chamada["choices"][0]["delta"]["tool_calls"][0]["function"]
    assert funcao["name"] == "read" and json.loads(funcao["arguments"]) == {"path": "README.md"}
    assert eventos[-1]["usage"]["prompt_tokens"] == 1234

    resultado = [USUARIO, {"role": "assistant", "tool_calls": []}, {"role": "tool", "content": "# README"}]
    texto = "".join(e["choices"][0]["delta"].get("content") or "" for e in pedir(url, resultado) if e["choices"])
    assert texto == pf.RESPOSTA_FINAL


def test_pedido_de_resumo_recebe_os_titulos_que_o_opencode_exige(provedor):
    _, url = provedor()
    pedido = [USUARIO, {"role": "user", "content": [{"type": "text", "text": "Use este formato <template>..."}]}]
    texto = "".join(e["choices"][0]["delta"].get("content") or "" for e in pedir(url, pedido) if e["choices"])
    assert "## Objective" in texto and "## Next Move" in texto
    # depois de um resumo, o roteiro não pede mais ferramenta (senão vira um laço de resumos)
    texto = "".join(e["choices"][0]["delta"].get("content") or "" for e in pedir(url, [USUARIO]) if e["choices"])
    assert texto == pf.RESPOSTA_FINAL


def test_resumo_invalido_nao_tem_os_titulos(provedor):
    _, url = provedor(resumo_valido=False)
    pedido = [{"role": "user", "content": "<template>"}]
    texto = "".join(e["choices"][0]["delta"].get("content") or "" for e in pedir(url, pedido) if e["choices"])
    assert "##" not in texto


def test_429_so_nas_chamadas_do_agente_e_so_as_primeiras(provedor):
    p, url = provedor(falhas_429=1)
    pedir(url, [USUARIO], ferramentas=False)  # título: não falha
    with pytest.raises(urllib.error.HTTPError) as erro:
        pedir(url, [USUARIO])
    assert erro.value.code == 429 and erro.value.headers["retry-after"] == "1"
    assert pedir(url, [USUARIO], stream=False)["choices"][0]["finish_reason"] == "tool_calls"
    assert [q["tipo"] for q in p.pedidos] == ["texto", "agente", "agente"]


def test_avaliar_confere_o_esperado_de_cada_cenario():
    base = {"resposta": "CONCLUIDO", "erros": [], "retries": 1, "resumos": 0, "resumos_falhos": 0}
    ok, detalhe = res.avaliar(base, res.CENARIOS["429"][1], 23)
    assert ok and detalhe.startswith("concluiu; 1 retry")
    ok, detalhe = res.avaliar(base, res.CENARIOS["429"][1], 3)  # não esperou o retry-429
    assert not ok and "esperou menos de 14 s" in detalhe
    falhou = {**base, "resposta": "", "retries": 0, "erros": ["compaction.failed"]}
    assert res.avaliar(falhou, res.CENARIOS["resumo-invalido"][1], 8)[0]
    assert not res.avaliar(falhou, res.CENARIOS["compactacao"][1], 8)[0]


def test_resumir_execucao_junta_saida_e_registro_de_uso():
    saida = "\n".join(
        [
            "Advisor:   falso/agente",
            json.dumps({"type": "text", "part": {"text": "CONCLUIDO"}}),
            json.dumps({"type": "error", "error": {"type": "compaction.failed"}}),
        ]
    )
    registros = [
        {"tipo": "retry"},
        {"tipo": "evento", "nome": "session.compaction.started"},
        {"tipo": "evento", "nome": "session.compaction.ended"},
        {"tipo": "passo"},
    ]
    r = res.resumir_execucao(saida, registros)
    assert r == {
        "resposta": "CONCLUIDO",
        "erros": ["compaction.failed"],
        "retries": 1,
        "resumos": 1,
        "resumos_falhos": 0,
    }


def test_todo_modelo_das_camadas_vai_para_o_provedor_falso():
    """Nenhuma camada pode cair num provedor real (gastaria cota e dependeria de rede)."""
    assert set(res.CAMADAS) >= {"OPENCODE_MODEL", "OPENCODE_COMPACTION_MODEL", "OPENCODE_SMALL_MODEL"}
    cfg = res.config_do_provedor(1234)
    assert cfg["providers"]["falso"]["settings"]["baseURL"] == "http://127.0.0.1:1234/v1"
