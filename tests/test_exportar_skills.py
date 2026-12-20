"""agente skills: links das skills deste repositório em ~/.claude/skills e ~/.agents/skills."""

import os
import subprocess

import exportar_skills as ex
from conftest import ROOT


def origem_falsa(tmp_path):
    origem = tmp_path / "repo" / ".opencode" / "skills"
    for nome in ("tdd", "grilling"):
        (origem / nome).mkdir(parents=True)
        (origem / nome / "SKILL.md").write_text(f"---\nname: {nome}\ndescription: x\n---\n")
    (origem / "sem-skill-md").mkdir()
    return origem


def test_exporta_por_link_e_e_idempotente(tmp_path):
    origem, destino = origem_falsa(tmp_path), tmp_path / "casa" / ".claude" / "skills"
    assert ex.exportar(destino, origem) == ["  grilling: exportada", "  tdd: exportada"]
    assert (destino / "tdd").is_symlink() and (destino / "tdd" / "SKILL.md").is_file()
    assert not (destino / "sem-skill-md").exists()
    assert ex.exportar(destino, origem) == ["  grilling: já exportada", "  tdd: já exportada"]


def test_nao_mexe_numa_skill_de_mesmo_nome_que_nao_e_nossa(tmp_path):
    origem, destino = origem_falsa(tmp_path), tmp_path / "destino"
    (destino / "tdd").mkdir(parents=True)
    (destino / "tdd" / "SKILL.md").write_text("minha")
    linhas = ex.exportar(destino, origem)
    assert "  tdd: já existe outra skill com esse nome" in linhas[1]
    assert (destino / "tdd" / "SKILL.md").read_text() == "minha"


def test_remover_apaga_so_os_nossos_links(tmp_path):
    origem, destino = origem_falsa(tmp_path), tmp_path / "destino"
    ex.exportar(destino, origem)
    outra = tmp_path / "outra-skill"
    outra.mkdir()
    (destino / "alheia").symlink_to(outra)
    assert ex.remover(destino, origem) == ["  grilling: removida", "  tdd: removida"]
    assert sorted(p.name for p in destino.iterdir()) == ["alheia"]
    assert ex.remover(tmp_path / "nao-existe", origem) == []


def test_situacao_diz_onde_cada_skill_esta(tmp_path):
    origem = origem_falsa(tmp_path)
    claude, agents = tmp_path / "c", tmp_path / "a"
    ex.exportar(claude, origem)
    assert ex.situacao({"claude": claude, "agents": agents}, origem) == [
        "  grilling: claude",
        "  tdd: claude",
    ]


def test_comando_agente_skills_exporta_para_a_casa_do_usuario(tmp_path):
    env = {"PATH": os.environ["PATH"], "HOME": str(tmp_path)}
    r = subprocess.run(
        [str(ROOT / "scripts/agente"), "skills", "exportar", "--para", "agents"],
        env=env,
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert r.returncode == 0, r.stderr
    link = tmp_path / ".agents" / "skills" / "mapa-repo"
    assert link.is_symlink() and (link / "scripts" / "mapa_repo.py").is_file()
    assert not (tmp_path / ".claude").exists()
    r = subprocess.run([str(ROOT / "scripts/agente"), "skills", "--para", "x"], env=env, capture_output=True, text=True)
    assert r.returncode != 0 and "destino desconhecido" in r.stderr


def test_toda_skill_do_repositorio_se_vira_fora_dele():
    """Uma skill exportada roda em outro projeto: nada de caminhos relativos a este repositório."""
    for skill in ex.skills():
        texto = (skill / "SKILL.md").read_text()
        assert "python3 scripts/" not in texto, skill.name
