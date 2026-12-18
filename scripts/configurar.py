#!/usr/bin/env python3
"""Assistente para criar as contas gratuitas e guardar as chaves (comando `agente configurar`).

Para cada provedor: explica para que serve, mostra onde criar a conta e a chave, pede a chave sem
mostrá-la na tela e grava em ~/.config/agente-chaves/.env (permissão 600). No fim, testa cada chave
com uma pergunta curta pelo próprio OpenCode. Nunca imprime o valor de uma chave.

Uso:
  agente configurar            # passo a passo
  agente configurar --status   # só mostra quais chaves estão preenchidas
  agente configurar --testar   # testa as chaves já preenchidas
"""

import argparse
import getpass
import json
import os
import re
import stat
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# Na ordem em que o assistente pergunta. "modelo" é o usado no teste da chave.
PROVEDORES = [
    {
        "var": "OPENCODE_API_KEY",
        "nome": "OpenCode Zen",
        "nivel": "essencial",
        "porque": "o modelo principal (DeepSeek V4.1 Flash), o melhor gratuito nos nossos testes.",
        "passos": [
            "Abra https://opencode.ai/auth",
            "Entre com a sua conta Google ou GitHub.",
            "Crie uma chave de API (API key) e copie.",
        ],
        "modelo": "opencode/deepseek-v4.1-flash-free",
    },
    {
        "var": "NVIDIA_API_KEY",
        "nome": "NVIDIA",
        "nivel": "recomendado",
        "porque": "reserva forte quando o Zen está fora do ar ou no limite (~10 mil pedidos/dia).",
        "passos": [
            "Abra https://build.nvidia.com e clique em Login (dá para usar a conta Google).",
            "Confirme o seu número de celular quando o site pedir.",
            "Abra qualquer modelo, clique em 'Get API Key' e copie a chave (começa com nvapi-).",
        ],
        "modelo": "nvidia/nvidia/nemotron-3.5-lightning-30b-a3b",
    },
    {
        "var": "KILO_API_KEY",
        "nome": "Kilo",
        "nivel": "recomendado",
        "porque": "segunda reserva gratuita, sem celular (~200 pedidos/hora).",
        "passos": [
            "Abra https://kilo.ai e crie a conta (dá para usar Google ou GitHub).",
            "No painel, procure 'API Keys', crie uma chave e copie.",
        ],
        "modelo": "kilo/kilo-auto/free",
    },
    {
        "var": "GEMINI_API_KEY",
        "nome": "Google AI Studio",
        "nivel": "opcional",
        "porque": "mais uma reserva (Gemini Flash-Lite). Atenção: o plano gratuito pode usar o que você envia.",
        "passos": [
            "Abra https://aistudio.google.com/apikey e entre com a conta Google.",
            "Clique em 'Create API key' e copie.",
        ],
        "modelo": "google/gemini-3.5-flash-lite",
    },
    {
        "var": "GROQ_API_KEY",
        "nome": "Groq",
        "nivel": "opcional",
        "porque": "gera os títulos das conversas, muito rápido (100 pedidos/dia).",
        "passos": [
            "Abra https://console.groq.com/keys e crie a conta.",
            "Clique em 'Create API Key' e copie.",
        ],
        "modelo": "groq/openai/gpt-oss-20b",
    },
]


def arquivo_de_chaves() -> Path:
    pasta = Path(os.environ.get("AGENTE_CHAVES_DIR") or Path.home() / ".config" / "agente-chaves")
    return pasta / ".env"


def ler_chaves(arquivo: Path) -> dict[str, str]:
    """Variáveis preenchidas do .env (os valores nunca saem deste processo)."""
    chaves = {}
    if arquivo.exists():
        for linha in arquivo.read_text().splitlines():
            m = re.match(r"^\s*([A-Z0-9_]+)\s*=\s*(.*?)\s*$", linha)
            if m and m.group(2).strip("\"'"):
                chaves[m.group(1)] = m.group(2).strip("\"'")
    return chaves


def salvar_chave(arquivo: Path, var: str, valor: str) -> None:
    """Troca a linha da variável (ou acrescenta) sem mexer no resto; pasta 700 e arquivo 600."""
    arquivo.parent.mkdir(parents=True, exist_ok=True)
    arquivo.parent.chmod(stat.S_IRWXU)
    linhas = arquivo.read_text().splitlines() if arquivo.exists() else []
    nova = f"{var}={valor}"
    for i, linha in enumerate(linhas):
        if re.match(rf"^\s*{var}\s*=", linha):
            linhas[i] = nova
            break
    else:
        linhas.append(nova)
    arquivo.touch(mode=0o600, exist_ok=True)
    arquivo.chmod(stat.S_IRUSR | stat.S_IWUSR)
    arquivo.write_text("\n".join(linhas) + "\n")


def chave_valida(valor: str) -> str | None:
    """Motivo para recusar o texto colado, ou None se parece uma chave."""
    if len(valor) < 16:
        return "curta demais: copie a chave inteira"
    if re.search(r"\s", valor):
        return "tem espaço no meio: copie só a chave"
    if valor.startswith(("http://", "https://")):
        return "isso é um endereço, não a chave"
    return None


def status(arquivo: Path) -> str:
    chaves = ler_chaves(arquivo)
    linhas = []
    for p in PROVEDORES:
        marca = "[OK]" if p["var"] in chaves else "[  ]"
        linhas.append(f"  {marca} {p['nome']} ({p['nivel']}) — {p['var']}")
    outras = sorted(v for v in chaves if v.endswith("_API_KEY") and v not in {p["var"] for p in PROVEDORES})
    if outras:
        linhas.append(f"  outras preenchidas: {', '.join(outras)}")
    total = sum(p["var"] in chaves for p in PROVEDORES)
    linhas.append(f"\n{total} de {len(PROVEDORES)} chaves do assistente preenchidas em {arquivo}")
    return "\n".join(linhas)


def testar(provedor: dict, timeout: int = 120) -> tuple[bool, str]:
    """Pergunta curta pelo OpenCode (como o agente usa de verdade). (funcionou, detalhe)."""
    with tempfile.TemporaryDirectory() as pasta:
        env = {**os.environ, "AGENTE_PROJETO": pasta, "AGENTE_SEM_VALIDAR": "1"}
        cmd = [str(ROOT / "iniciar.sh"), "run", "--model", provedor["modelo"], "--format", "json", "Responda: OK"]
        try:
            r = subprocess.run(cmd, env=env, capture_output=True, text=True, timeout=timeout)
        except subprocess.TimeoutExpired:
            return False, "sem resposta em 2 minutos (o provedor pode estar lento; tente mais tarde)"
    texto, erro = "", ""
    for linha in r.stdout.splitlines():
        try:
            e = json.loads(linha)
        except ValueError:
            continue
        if e.get("type") == "text":
            texto += e.get("part", {}).get("text", "")
        elif e.get("type") == "error":
            erro = (e.get("error") or {}).get("message") or str(e.get("error"))
    if texto.strip():
        return True, "respondeu"
    if erro:
        return False, erro[:200]
    return False, "não respondeu (confira a chave)"


def perguntar(texto: str, padrao: str = "s") -> bool:
    resposta = input(f"{texto} [{'S/n' if padrao == 's' else 's/N'}] ").strip().lower()
    return (resposta or padrao).startswith("s")


def assistente(arquivo: Path) -> int:
    print("Configuração das contas gratuitas do agente\n")
    print("Para cada serviço: crie a conta no site, copie a chave e cole aqui.")
    print("A chave não aparece na tela quando você cola (é normal). Enter sem nada pula o serviço.\n")
    print(status(arquivo) + "\n")
    for p in PROVEDORES:
        ja_tem = p["var"] in ler_chaves(arquivo)
        print(f"— {p['nome']} ({p['nivel']}): {p['porque']}")
        if ja_tem and not perguntar("  Já configurado. Trocar a chave?", padrao="n"):
            print()
            continue
        for i, passo in enumerate(p["passos"], 1):
            print(f"  {i}. {passo}")
        while True:
            valor = getpass.getpass("  Cole a chave e tecle Enter (ou só Enter para pular): ").strip()
            if not valor:
                print("  Pulado.\n")
                break
            if motivo := chave_valida(valor):
                print(f"  Não parece uma chave ({motivo}). Tente de novo.")
                continue
            salvar_chave(arquivo, p["var"], valor)
            print("  Guardada.\n")
            break
    chaves = ler_chaves(arquivo)
    if not any(p["var"] in chaves for p in PROVEDORES):
        print("Nenhuma chave configurada. Rode `agente configurar` de novo quando tiver criado as contas.")
        return 1
    if perguntar("Testar as chaves agora (uns segundos cada)?"):
        testar_todas(arquivo)
    print("\nPronto. Para começar: entre na pasta do seu projeto (cd ~/projetos/meu-projeto) e digite: agente")
    return 0


def no_limite(detalhe: str) -> bool:
    """A chave foi aceita, mas a cota gratuita acabou por enquanto (volta sozinha)."""
    return bool(re.search(r"usage limit|rate limit|quota|429|FreeUsageLimit", detalhe, re.I))


def testar_todas(arquivo: Path) -> int:
    chaves = ler_chaves(arquivo)
    falhas = 0
    for p in PROVEDORES:
        if p["var"] not in chaves:
            continue
        print(f"  {p['nome']}... ", end="", flush=True)
        ok, detalhe = testar(p)
        if ok:
            print("funcionando")
        elif no_limite(detalhe):
            print("chave aceita, mas a cota gratuita acabou por agora (volta sozinha; use outra com /models)")
        else:
            print(f"FALHOU: {detalhe}")
            falhas += 1
    if falhas:
        print("\nSe falhou: confira se copiou a chave inteira e rode `agente configurar` para trocá-la.")
    return 1 if falhas else 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--status", action="store_true", help="só mostra quais chaves estão preenchidas")
    ap.add_argument("--testar", action="store_true", help="testa as chaves já preenchidas")
    a = ap.parse_args(argv)
    arquivo = arquivo_de_chaves()
    if a.status:
        print(status(arquivo))
        return 0
    if a.testar:
        return testar_todas(arquivo)
    try:
        return assistente(arquivo)
    except (KeyboardInterrupt, EOFError):
        print("\nInterrompido. As chaves já guardadas continuam lá.")
        return 1


if __name__ == "__main__":
    sys.exit(main())
