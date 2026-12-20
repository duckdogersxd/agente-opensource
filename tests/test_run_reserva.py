"""agente run com modelos de reserva (scripts/run_reserva.py); o fluxo no OpenCode real está no
cenário "reserva" do bench/resiliencia.py."""

import run_reserva as rr


def test_separar_le_modelo_formato_e_o_que_a_continuacao_repete():
    info = rr.separar(["--agent", "plan", "-m", "a/b", "--format=json", "--auto", "-f", "x.png", "faça", "isso"])
    assert info["modelo"] == "a/b"
    assert info["formato"] == "json"
    assert info["repetir"] == ["--agent", "plan", "--auto"]
    assert not info["worktree"] and not info["servidor"]
    assert rr.separar(["-w", "tarefa"])["worktree"]
    assert rr.separar(["--server", "http://x"])["servidor"]


def test_trocavel_so_nos_erros_que_outro_modelo_resolve():
    assert rr.trocavel({"type": "provider.free-limit", "status": 429}) == "cota esgotada"
    assert rr.trocavel({"type": "provider.rate-limit", "status": 429}) == "limite de uso (429)"
    assert rr.trocavel({"message": "FreeUsageLimitError: Free usage limit reached"}) == "cota esgotada"
    assert rr.trocavel({"type": "provider.auth", "status": 401}) == "chave recusada"
    assert rr.trocavel({"type": "provider.api", "status": 503}) == "provedor fora do ar (503)"
    assert rr.trocavel({"type": "compaction.failed"}) is None
    assert rr.trocavel({"type": "provider.api", "status": 400, "message": "bad request"}) is None
    assert rr.trocavel({}) is None


def test_proximas_na_ordem_sem_as_usadas_nem_repetidas():
    assert rr.proximas(["a", "b", "a", "", "c"], ["b"]) == ["a", "c"]
    assert rr.proximas([], ["a"]) == []


def test_sem_opcao_tira_a_opcao_e_o_valor_nos_dois_formatos():
    args = ["--format", "json", "-m", "x/y", "--model=z/w", "msg"]
    assert rr._sem_opcao(args, "--format", "--model", "-m") == ["msg"]


def test_main_continua_a_mesma_sessao_na_reserva(monkeypatch):
    chamadas = []
    respostas = iter([(1, "ses_1", {"type": "provider.free-limit", "status": 429}), (0, "ses_1", None)])

    def falso(comando, formato):
        chamadas.append(comando)
        return next(respostas)

    monkeypatch.setattr(rr, "rodar", falso)
    monkeypatch.setenv("AGENTE_RESERVAS", "opencode/m1 nvidia/m2 kilo/m3")
    monkeypatch.setenv("OPENCODE_MODEL", "opencode/m1")
    assert rr.main(["--agent", "build", "faça X"]) == 0
    assert chamadas[0][-3:] == ["--agent", "build", "faça X"]
    segunda = chamadas[1]
    assert segunda[segunda.index("--session") + 1] == "ses_1"
    assert segunda[segunda.index("--model") + 1] == "nvidia/m2"  # pula a que já estava em uso
    assert segunda[-3:] == ["--agent", "build", rr.CONTINUAR]


def test_main_para_quando_o_erro_nao_se_resolve_trocando(monkeypatch):
    chamadas = []

    def falso(comando, formato):
        chamadas.append(comando)
        return 1, "ses_1", {"type": "compaction.failed"}

    monkeypatch.setattr(rr, "rodar", falso)
    monkeypatch.setenv("AGENTE_RESERVAS", "nvidia/m2")
    assert rr.main(["faça X"]) == 1
    assert len(chamadas) == 1


def test_main_tenta_cada_reserva_uma_vez(monkeypatch):
    chamadas = []

    def falso(comando, formato):
        chamadas.append(comando)
        return 1, "ses_1", {"status": 429}

    monkeypatch.setattr(rr, "rodar", falso)
    monkeypatch.setenv("AGENTE_RESERVAS", "a/1 b/2")
    monkeypatch.setenv("OPENCODE_MODEL", "z/0")
    assert rr.main(["faça X"]) == 1
    assert len(chamadas) == 3


def test_main_recomeca_o_pedido_quando_caiu_antes_da_sessao(monkeypatch):
    chamadas = []
    respostas = iter([(1, None, {"status": 503}), (0, "ses_2", None)])
    monkeypatch.setattr(rr, "rodar", lambda c, f: (chamadas.append(c), next(respostas))[1])
    monkeypatch.setenv("AGENTE_RESERVAS", "b/2")
    assert rr.main(["-m", "a/1", "faça X"]) == 0
    assert "--session" not in chamadas[1]
    assert chamadas[1][-3:] == ["faça X", "--model", "b/2"]


def test_worktree_desliga_as_reservas(monkeypatch):
    chamadas = []
    monkeypatch.setattr(rr, "rodar", lambda c, f: (chamadas.append(c), (1, "ses", {"status": 429}))[1])
    monkeypatch.setenv("AGENTE_RESERVAS", "b/2")
    assert rr.main(["-w", "faça X"]) == 1
    assert len(chamadas) == 1
