"""A simulação da compactação conta resumos, cache e volume do jeito descrito."""

import simular_compactacao as s


def test_crescimentos_por_sessao_ignoram_quedas_e_outros_modelos():
    regs = [
        {"tipo": "passo", "sessao": "a", "modelo": "m", "entrada": 1000, "cacheLido": 9000},
        {"tipo": "passo", "sessao": "b", "modelo": "m", "entrada": 500, "cacheLido": 0},
        {"tipo": "passo", "sessao": "a", "modelo": "m", "entrada": 1000, "cacheLido": 12000},  # +3000
        {"tipo": "passo", "sessao": "a", "modelo": "m", "entrada": 2000, "cacheLido": 0},  # queda: resumo
        {"tipo": "passo", "sessao": "a", "modelo": "outro", "entrada": 1, "cacheLido": 0},
        {"tipo": "requisicao", "sessao": "a"},
    ]
    assert s.crescimentos(regs, "m") == [3000]


def test_simular_sem_resumo():
    r = s.simular([1000, 1000], limite=100_000, corte=0.75, apos_resumo=10_000)
    assert r == {"resumos": 0, "ctx_medio": 11_500, "enviado": 23_000, "sem_cache": 2000, "ao_resumo": 0}


def test_simular_com_resumo_zera_o_cache_no_passo_seguinte():
    r = s.simular([30_000, 30_000, 1_000], limite=100_000, corte=0.5, apos_resumo=10_000)
    # 40k, 70k (passa de 50k: resume com 70k e volta a 10k), 11k pago inteiro (cache zerado)
    assert r["resumos"] == 1
    assert r["ao_resumo"] == 70_000
    assert r["enviado"] == 40_000 + 70_000 + 11_000
    assert r["sem_cache"] == 30_000 + 30_000 + 11_000


def test_corte_mais_baixo_resume_mais_e_envia_menos():
    deltas = [3_000] * 300
    alto = s.simular(deltas, 200_000, 0.75)
    baixo = s.simular(deltas, 200_000, 0.6)
    assert baixo["resumos"] > alto["resumos"]
    assert baixo["enviado"] < alto["enviado"]
    assert baixo["sem_cache"] > alto["sem_cache"]
