"""Os corretores do benchmark aceitam a resposta certa e recusam as armadilhas comuns."""

import json

import benchmark_modelos as b


def chamada(nome, **args):
    return {"tool_calls": [{"function": {"name": nome, "arguments": json.dumps(args)}}]}


def texto(conteudo):
    return {"content": conteudo}


def test_ferramentas():
    assert b.t_ferramenta_busca(chamada("buscar_texto", padrao="def calcular_frete"))
    assert not b.t_ferramenta_busca(chamada("ler_arquivo", caminho="frete.py"))
    assert b.t_ferramenta_comando(chamada("rodar_comando", comando="pytest tests"))
    assert not b.t_ferramenta_comando(texto("rode pytest tests"))


def test_json():
    certo = '{"nome": "Marina Souza", "idade": 34, "cidade": "Recife", "linguagens": ["Go", "Rust"]}'
    assert b.t_json(texto(f"```json\n{certo}\n```"))
    assert not b.t_json(texto(certo.replace("34", '"34"')))


def test_respostas_finais():
    assert b.t_logica(texto("...\nRESPOSTA: Carla"))
    assert b.t_logica2(texto("...\nRESPOSTA: Java, Vim"))
    assert b.t_bug(texto("...\nLINHA: 3"))
    assert b.t_inclusao(texto("...\nRESPOSTA: 266"))
    for forma in ("116280", "116.280", "116,280"):
        assert b.t_calculo(texto(f"...\nRESPOSTA: {forma}")), forma


def test_saida_exata_recusa_a_armadilha():
    assert b.t_saida(texto("...\nSAÍDA: [1, 2] [1, 2] [4, 4, 4]"))
    assert not b.t_saida(texto("...\nSAÍDA: [1] [1, 2] [4, 4, 4]"))


def test_codigo_executado_so_depois_da_checagem():
    bom = (
        "```python\nimport re, unicodedata\ndef slugify(t):\n"
        "    t = unicodedata.normalize('NFKD', t).encode('ascii', 'ignore').decode()\n"
        "    return re.sub(r'[^a-z0-9]+', '-', t.lower()).strip('-')\n```"
    )
    assert b.t_codigo(texto(bom))
    perigoso = bom.replace("import re, unicodedata", "import os, re, unicodedata")
    assert not b.t_codigo(texto(perigoso))


def test_ids_de_api_nao_repetem_o_provedor():
    """O id enviado à API não leva o prefixo do provedor (esse só existe no id do OpenCode)."""
    for prov, api_id, oc_id, _ in b.MODELOS:
        assert oc_id == f"{prov}/{api_id}", (prov, api_id, oc_id)
