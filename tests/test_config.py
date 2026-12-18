"""Valida o opencode.jsonc (o `opencode debug config` aceita até arquivo quebrado)."""

from conftest import ROOT

import kaggle_llm


def test_agentes_e_camadas(config):
    agentes = config["agents"]
    esperado = {
        "plan": "{env:OPENCODE_STRONG_MODEL}",
        "revisor": "{env:OPENCODE_STRONG_MODEL}",
        "raciocinio": "{env:OPENCODE_STRONG_MODEL}",
        "testador": "{env:OPENCODE_MODEL}",
        "rapido": "{env:OPENCODE_FAST_MODEL}",
        "explore": "{env:OPENCODE_AUX_MODEL}",
        "title": "{env:OPENCODE_SMALL_MODEL}",
        "compaction": "{env:OPENCODE_COMPACTION_MODEL}",
    }
    for nome, modelo in esperado.items():
        assert agentes[nome]["model"] == modelo, nome
    assert config["model"] == "{env:OPENCODE_MODEL}"
    assert config["commands"]["pensar"]["model"] == "{env:OPENCODE_STRONG_MODEL}"


def test_subagentes_somente_leitura_nao_editam(config):
    for nome in ("revisor", "raciocinio"):
        regras = config["agents"][nome]["permissions"]
        assert {"action": "edit", "resource": "*", "effect": "deny"} in regras, nome


def test_segredos_bloqueados(config):
    regras = {(r["action"], r["resource"]): r["effect"] for r in config["permissions"]}
    for acao, recurso in [
        ("external_directory", "~/.config/agente-chaves/*"),
        ("read", "~/.config/agente-chaves/*"),
        ("read", "*.env"),
        ("read", "*.env.*"),
        ("read", "~/.ssh/*"),
        ("read", "~/.kaggle/*"),
        ("shell", "*.env*"),
        ("shell", "*agente-chaves*"),
    ]:
        assert regras.get((acao, recurso)) == "deny", (acao, recurso)
    assert regras[("read", "*.env.example")] == "allow"


def test_sem_chaves_no_arquivo():
    texto = (ROOT / "opencode.jsonc").read_text()
    assert "apiKey" not in texto or all("{env:" in linha for linha in texto.splitlines() if '"apiKey"' in linha), (
        "apiKey precisa vir de {env:...}"
    )


def test_modelos_do_kaggle_batem_com_a_cli(config):
    no_config = set(config["providers"]["kaggle"]["models"])
    na_cli = {m["alias"] for m in kaggle_llm.MODELOS.values()}
    assert na_cli <= no_config, na_cli - no_config


def test_policies_bloqueiam_segredos_de_forma_definitiva(config):
    """Policies valem mesmo depois de um "Allow always"; as permissions não."""
    pol = {r["resource"]: r["effect"] for r in config["policies"] if r["action"] == "tool.use"}
    for recurso in [
        "external_directory:*/.config/agente-chaves*",
        "read:*/.config/agente-chaves/*",
        "edit:*/.config/agente-chaves/*",
        "shell:*agente-chaves*",
        "read:*.env",
        "read:*.env.*",
        "edit:*.env",
        "read:*/.ssh/*",
        "read:*/.kaggle/*",
        "shell:curl *|*sh*",
        "shell:*.aws/*",
        "shell:env",
        "shell:printenv*",
        "read:*/.config/opencode/*",
        "edit:*/.config/opencode/*",
        "read:*/.local/share/opencode/*",
        "edit:*/.local/share/opencode/*",
    ]:
        assert pol.get(recurso) == "deny", recurso
    assert pol["read:*.env.example"] == "allow"
    recursos = [r["resource"] for r in config["policies"]]
    assert recursos.index("read:*.env.example") > recursos.index("read:*.env.*"), "o allow precisa vir depois do deny"


def test_formatador_ligado(config):
    assert config["formatter"] is True


def test_salvar_memoria_pede_aprovacao(config):
    # A última regra que combina vale: nenhuma regra posterior pode liberar memoria_salvar.
    regras = [r for r in config["permissions"] if r["action"] in ("memoria_salvar", "*")]
    assert regras and regras[-1] == {"action": "memoria_salvar", "resource": "*", "effect": "ask"}
    # O plugin faz a pergunta ele mesmo (ferramentas de plugin não passam pelas permissions sozinhas).
    plugin = (ROOT / ".opencode/plugins/memoria/index.ts").read_text()
    assert 'action: "memoria_salvar"' in plugin and "ctx.permission.assert" in plugin


def test_comandos_tem_descricao_e_agente_existente(config):
    agentes = set(config["agents"]) | {"build", "plan"}
    for arquivo in sorted((ROOT / ".opencode/commands").glob("*.md")):
        texto = arquivo.read_text()
        assert texto.startswith("---\n"), arquivo.name
        cabecalho = texto.split("---\n")[1]
        assert "description:" in cabecalho, arquivo.name
        agente = next(
            (linha.split(":", 1)[1].strip() for linha in cabecalho.splitlines() if linha.startswith("agent:")), None
        )
        assert agente in agentes, (arquivo.name, agente)


def test_entregar_e_executar_plano_nunca_publicam_sozinhos():
    entregar = (ROOT / ".opencode/commands/entregar.md").read_text()
    executar = (ROOT / ".opencode/commands/executar-plano.md").read_text()
    assert '"sim" explícito' in entregar and "nunca faça push para `main`" in entregar
    assert "**Nunca** faça commit, push" in executar
    assert "Até 3 tentativas por passo" in executar


def test_fluxo_de_spec_liga_planejar_executar_e_entregar():
    """Spec com critérios de aceite verificáveis, conferidos no fim e arquivados na entrega."""
    planejar = (ROOT / ".opencode/commands/planejar.md").read_text()
    executar = (ROOT / ".opencode/commands/executar-plano.md").read_text()
    entregar = (ROOT / ".opencode/commands/entregar.md").read_text()
    assert "spec.md" in planejar and "tarefas.md" in planejar
    assert "**CA1**" in planejar and "Verificar:" in planejar and "atende: CA1" in planejar
    assert "Verificação final" in executar and "critérios de aceite" in executar
    assert "formato antigo" in executar  # planos de arquivo único continuam funcionando
    assert ".opencode/plans/arquivo/" in entregar

    # agente próprio: o "plan" embutido é mandado gravar em ~/.opencode/plan, fora do projeto
    assert "agent: planejador" in planejar


def test_planejador_so_escreve_planos(config):
    planejador = config["agents"]["planejador"]
    assert planejador["model"] == "{env:OPENCODE_STRONG_MODEL}"
    # a última regra que casa vence: nega tudo e libera só a pasta de planos (o * alcança subpastas)
    assert planejador["permissions"] == [
        {"action": "edit", "resource": "*", "effect": "deny"},
        {"action": "edit", "resource": ".opencode/plans/*", "effect": "allow"},
    ]


def test_provedores_gratuitos_desistem_de_resposta_parada(config):
    # chunkTimeout: provedor em silêncio; timeout: provedor que manda pings enquanto trava
    for provedor in ("opencode", "nvidia"):
        ajustes = config["providers"][provedor]["settings"]
        assert ajustes["chunkTimeout"] <= 120_000
        assert 120_000 < ajustes["timeout"] <= 600_000
