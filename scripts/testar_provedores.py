#!/usr/bin/env python3
"""Testa as chaves de API configuradas chamando cada provedor.

Primeiro lista os modelos disponíveis via GET /v1/models, depois faz uma
chamada de teste com um modelo de chat que realmente existe no provedor.
Nao exibe valores de chaves.
Uso: python3 scripts/testar_provedores.py
"""

import json
import os
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

CHAVES_DIR = Path(os.environ.get("AGENTE_CHAVES_DIR", Path.home() / ".config" / "agente-chaves"))
ENV_FILE = CHAVES_DIR / ".env"


def carregar_env():
    env = {}
    if ENV_FILE.exists():
        for linha in ENV_FILE.read_text().splitlines():
            linha = linha.strip()
            if "=" in linha and not linha.startswith("#"):
                k, v = linha.split("=", 1)
                env[k.strip()] = v.strip().strip('"')
    return env


# Provedores: (nome, base_url, chave_env, categoria, modelo_forcado)
# modelo_forcado: se definido, usa esse modelo direto em vez de listar
PROVEDORES = [
    ("NVIDIA NIM", "https://integrate.api.nvidia.com/v1", "NVIDIA_API_KEY", "execucao", None),
    ("Groq", "https://api.groq.com/openai/v1", "GROQ_API_KEY", "advisor", None),
    ("OpenRouter", "https://openrouter.ai/api/v1", "OPENROUTER_API_KEY", "advisor", None),
    ("Google AI Studio", "https://generativelanguage.googleapis.com/v1beta/openai", "GEMINI_API_KEY", "execucao", None),
    ("Cerebras", "https://api.cerebras.ai/v1", "CEREBRAS_API_KEY", "execucao", None),
    ("Z.AI", "https://api.z.ai/api/paas/v4", "ZHIPU_API_KEY", "advisor", "glm-5.3"),
    ("OpenCode Zen", "https://opencode.ai/zen/v1", "OPENCODE_API_KEY", "advisor", "nemotron-3.5-super-vl-free"),
    ("AIHubMix", "https://aihubmix.com/v1", "AIHUBMIX_API_KEY", "advisor", "coding-glm-5.3-free"),
    ("Kilo", "https://api.kilo.ai/api/gateway", "KILO_API_KEY", "execucao", "kilo-auto/free"),
    (
        "Vercel AI Gateway",
        "https://ai-gateway.vercel.sh/v1",
        "AI_GATEWAY_API_KEY",
        "advisor",
        "deepseek/deepseek-v4.1-flash",
    ),
    (
        "AlibabaCloud DashScope",
        "https://dashscope.aliyuncs.com/compatible-mode/v1",
        "ALIBABA_CLOUD_API_KEY",
        "advisor",
        "qwen-max",
    ),
]

MENSAGEM_TESTE = [{"role": "user", "content": "Diga apenas: OK"}]


def http_get(url, chave, timeout=60):
    req = urllib.request.Request(
        url,
        headers={
            "Authorization": f"Bearer {chave}",
            "User-Agent": "teste-agente-opensource",
        },
    )
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode())


def http_post(url, chave, corpo, timeout=60):
    req = urllib.request.Request(
        url,
        data=json.dumps(corpo).encode(),
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {chave}",
            "User-Agent": "teste-agente-opensource",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode())


def extrair_modelos(resp):
    """Extrai lista de IDs de modelos de diferentes formatos de resposta."""
    modelos = []
    if isinstance(resp, dict):
        data = resp.get("data", resp.get("models", []))
        if isinstance(data, list):
            for item in data:
                if isinstance(item, str):
                    modelos.append(item)
                elif isinstance(item, dict):
                    modelos.append(item.get("id", ""))
    return [m for m in modelos if m]


def modelo_e_valido(modelo):
    """Descarta modelos de TTS, audio, imagem, embedding, guardrail e outros nao-chat."""
    ml = modelo.lower()
    invalidos = [
        "tts",
        "audio",
        "speech",
        "image",
        "imagen",
        "embedding",
        "rerank",
        "moderation",
        "whisper",
        "cosmos",
        "vision-preview",
        "guard",
        "topic-control",
        "safety",
        "omni",
        "embed",
    ]
    return not any(p in ml for p in invalidos)


def escolher_modelo(modelos, categoria, provedor_nome):
    """Escolhe um modelo de chat adequado da lista disponível."""
    validos = [m for m in modelos if modelo_e_valido(m)]
    if not validos:
        return None

    mlista = [m.lower() for m in validos]

    # Prioridades por categoria
    if categoria == "advisor":
        prioridade = [
            "r1",
            "reason",
            "ultra",
            "120b",
            "70b",
            "32b",
            "235b",
            "400b",
            "nemotron",
            "qwen",
            "deepseek",
            "oss",
        ]
    else:
        prioridade = ["8b", "20b", "32b", "70b", "lightning", "flash", "oss", "gemma", "llama", "qwen", "120b"]

    # Para OpenRouter, priorizar modelos :free
    if provedor_nome == "OpenRouter":
        gratuitos = [m for m in validos if ":free" in m.lower()]
        if gratuitos:
            validos = gratuitos

    mlista = [m.lower() for m in validos]

    for p in prioridade:
        for i, ml in enumerate(mlista):
            if p in ml:
                return validos[i]

    return validos[0]


def tratar_erro_http(e):
    try:
        return e.read().decode()[:300]
    except Exception:
        return str(e)[:300]


def testar_provedor(nome, base_url, chave_env, categoria, modelo_forcado, env):
    chave = env.get(chave_env)
    # Tenta chaves alternativas para o mesmo provedor
    chaves_alternativas = {
        "AlibabaCloud DashScope": ["ALIBABA_CLOUD_API_KEY", "DASHSCOPE_API_KEY"],
        "Z.AI": ["ZHIPU_API_KEY", "ZAI_API_KEY"],
        "OpenCode Zen": ["OPENCODE_API_KEY", "OPENCODE_ZEN_API_KEY"],
    }
    if not chave and nome in chaves_alternativas:
        for alt in chaves_alternativas[nome]:
            chave = env.get(alt)
            if chave:
                chave_env = alt
                break

    if not chave:
        return {
            "provedor": nome,
            "modelo": "—",
            "categoria": categoria,
            "status": "sem_chave",
            "erro": "Chave não configurada",
            "modelos_disponiveis": 0,
        }

    # Se modelo forçado, pula listagem e vai direto para teste
    if modelo_forcado:
        modelo = modelo_forcado
        modelos_disponiveis = 1
    else:
        # 1. Lista modelos disponíveis
        try:
            modelos_resp = http_get(f"{base_url}/models", chave)
        except Exception as e:
            return {
                "provedor": nome,
                "modelo": "—",
                "categoria": categoria,
                "status": "erro_listar",
                "erro": str(e)[:200],
                "modelos_disponiveis": 0,
            }

        modelos = extrair_modelos(modelos_resp)
        if not modelos:
            return {
                "provedor": nome,
                "modelo": "—",
                "categoria": categoria,
                "status": "sem_modelos",
                "erro": "Nenhum modelo listado pelo provedor",
                "modelos_disponiveis": 0,
            }

        # 2. Filtra modelos validos (chat) e escolhe um
        validos = [m for m in modelos if modelo_e_valido(m)]
        if not validos:
            return {
                "provedor": nome,
                "modelo": "—",
                "categoria": categoria,
                "status": "sem_modelos_chat",
                "erro": "Nenhum modelo de chat disponível",
                "modelos_disponiveis": len(modelos),
            }

        modelo = escolher_modelo(validos, categoria, nome)
        modelos_disponiveis = len(validos)

    # 3. Faz chamada de teste com o modelo escolhido (com retry para 503)
    corpo = {
        "model": modelo,
        "max_tokens": 10,
        "temperature": 0,
        "messages": MENSAGEM_TESTE,
    }

    ultimo_erro = None
    for tentativa in range(3):
        try:
            resp = http_post(f"{base_url}/chat/completions", chave, corpo)
            choices = resp.get("choices", [])
            conteudo = ""
            if choices:
                conteudo = choices[0].get("message", {}).get("content") or ""
            return {
                "provedor": nome,
                "modelo": modelo,
                "categoria": categoria,
                "status": "ok",
                "resposta": conteudo[:80],
                "modelos_disponiveis": modelos_disponiveis,
            }
        except urllib.error.HTTPError as e:
            ultimo_erro = e
            if e.code == 503 and tentativa < 2:
                time.sleep(5 * (tentativa + 1))
                continue
            return {
                "provedor": nome,
                "modelo": modelo,
                "categoria": categoria,
                "status": f"erro_http_{e.code}",
                "erro": tratar_erro_http(e),
                "modelos_disponiveis": modelos_disponiveis,
            }
        except Exception as e:
            ultimo_erro = e
            return {
                "provedor": nome,
                "modelo": modelo,
                "categoria": categoria,
                "status": "erro",
                "erro": str(e)[:200],
                "modelos_disponiveis": modelos_disponiveis,
            }

    return {
        "provedor": nome,
        "modelo": modelo,
        "categoria": categoria,
        "status": "erro",
        "erro": str(ultimo_erro)[:200],
        "modelos_disponiveis": modelos_disponiveis,
    }


def main():
    env = carregar_env()

    print("=" * 70)
    print("  Teste de provedores de API (chaves configuradas)")
    print("=" * 70)
    print()

    resultados = []
    for nome, base_url, chave_env, categoria, modelo_forcado in PROVEDORES:
        print(f"Testando {nome} ...", end=" ", flush=True)
        r = testar_provedor(nome, base_url, chave_env, categoria, modelo_forcado, env)
        resultados.append(r)
        if r["status"] == "ok":
            print(f"OK - modelo: {r['modelo']} | resposta: {r['resposta']}")
        else:
            print(f"FALHA - {r.get('erro', r['status'])}")

    print()
    print("=" * 70)
    print("  Resumo")
    print("=" * 70)
    ok = [r for r in resultados if r["status"] == "ok"]
    falha = [r for r in resultados if r["status"] != "ok"]
    print(f"Total: {len(resultados)} | OK: {len(ok)} | Falha: {len(falha)}")
    print()

    print("Por categoria:")
    for cat in ["advisor", "execucao"]:
        cat_ok = [r for r in ok if r["categoria"] == cat]
        cat_falha = [r for r in falha if r["categoria"] == cat]
        print(f"  {cat.upper()}: {len(cat_ok)} OK, {len(cat_falha)} falha")
        for r in cat_ok:
            print(f"    [OK] {r['provedor']} - {r['modelo']}")
        for r in cat_falha:
            print(f"    [FALHA] {r['provedor']} - {r.get('erro', r['status'])}")

    print()
    print("Modelos de chat disponíveis por provedor:")
    for r in resultados:
        if r["modelos_disponiveis"]:
            print(f"  {r['provedor']}: {r['modelos_disponiveis']} modelo(s) de chat, testado: {r['modelo']}")

    print()
    if falha:
        print("Provedores com falha precisam de chave válida, modelo disponível ou pagamento.")
        return 1
    print("Todos os provedores configurados estao respondendo.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
