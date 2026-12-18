#!/usr/bin/env python3
"""Benchmark dos modelos gratuitos para dividir o trabalho do agente por nível de tarefa.

Tarefas com resposta verificável, em três níveis:
  simples   – escolher a ferramenta certa (2), extrair JSON (1)
  complexo  – escrever função que passa em testes (1), achar bug (1), raciocínio lógico (1),
              cálculo em várias etapas (1)
  difícil   – função com casos de borda traiçoeiros (1), lógica com 2 atributos (1),
              prever a saída exata de código com armadilhas (1), inclusão-exclusão (1)

Mede acerto, latência e velocidade de saída (tokens/s). Grava a tabela em bench/resultados/.

Uso:
  python3 bench/benchmark_modelos.py                 # todos os modelos com chave
  python3 bench/benchmark_modelos.py --so nvidia     # só um provedor
  python3 bench/benchmark_modelos.py --repeticoes 2
  python3 bench/benchmark_modelos.py --nivel dificil --modelos ultra,super-vl,gpt-oss-120b
  python3 bench/benchmark_modelos.py --camada advisor   # só modelos de raciocínio
  python3 bench/benchmark_modelos.py --camada execucao  # só modelos rápidos de execução

As chaves vêm de ~/.config/agente-chaves/.env (nunca são impressas). O código gerado na tarefa
de programação só roda depois de uma checagem estática, num processo isolado, sem rede
prevista, sem variáveis de ambiente e com tempo limite de 10 s.
"""

import argparse
import concurrent.futures as cf
import datetime
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CHAVES_DIR = Path(os.environ.get("AGENTE_CHAVES_DIR", Path.home() / ".config" / "agente-chaves"))

PROVEDORES = {
    "nvidia": ("https://integrate.api.nvidia.com/v1", "NVIDIA_API_KEY"),
    "groq": ("https://api.groq.com/openai/v1", "GROQ_API_KEY"),
    "cerebras": ("https://api.cerebras.ai/v1", "CEREBRAS_API_KEY"),
    "google": ("https://generativelanguage.googleapis.com/v1beta/openai", "GEMINI_API_KEY"),
    "openrouter": ("https://openrouter.ai/api/v1", "OPENROUTER_API_KEY"),
    "kaggle": (None, "KAGGLE_LLM_API_KEY"),  # URL vem do .env.kaggle
}

# provedor, modelo (exatamente como a API do provedor espera, SEM o prefixo do provedor),
# id no OpenCode (com o prefixo), categoria (advisor/execucao)
# advisor = raciocínio difícil (plan, revisor, código complexo)
# execucao = tarefas simples/rápidas (leitura, busca, comandos, testes)
MODELOS = [
    # Advisor — raciocínio forte
    ("nvidia", "stepfun-ai/step-5-preview", "nvidia/stepfun-ai/step-5-preview", "advisor"),
    ("nvidia", "nvidia/nemotron-3-ultra-550b-a55b", "nvidia/nvidia/nemotron-3-ultra-550b-a55b", "advisor"),
    ("nvidia", "moonshotai/kimi-k3.1-pro", "nvidia/moonshotai/kimi-k3.1-pro", "advisor"),
    ("nvidia", "z-ai/glm-5.3-flash", "nvidia/z-ai/glm-5.3-flash", "advisor"),
    ("nvidia", "thinkingmachines/inkling-2-small", "nvidia/thinkingmachines/inkling-2-small", "advisor"),
    ("nvidia", "minimaxai/minimax-m3.1-flash", "nvidia/minimaxai/minimax-m3.1-flash", "advisor"),
    ("cerebras", "inkling-2-small", "cerebras/inkling-2-small", "advisor"),
    ("cerebras", "gpt-oss-120b", "cerebras/gpt-oss-120b", "advisor"),
    ("groq", "openai/gpt-oss-120b", "groq/openai/gpt-oss-120b", "advisor"),
    ("openrouter", "z-ai/glm-5.3:free", "openrouter/z-ai/glm-5.3:free", "advisor"),
    ("google", "gemini-3.8-flash", "google/gemini-3.8-flash", "advisor"),
    (
        "openrouter",
        "nvidia/nemotron-3-ultra-550b-a55b:free",
        "openrouter/nvidia/nemotron-3-ultra-550b-a55b:free",
        "advisor",
    ),
    # Execução — rápido e barato
    ("nvidia", "nvidia/nemotron-3.5-super-vl-120b-a12b", "nvidia/nvidia/nemotron-3.5-super-vl-120b-a12b", "execucao"),
    ("nvidia", "nvidia/nemotron-3.5-lightning-30b-a3b", "nvidia/nvidia/nemotron-3.5-lightning-30b-a3b", "execucao"),
    ("nvidia", "qwen/qwen4-35b-a3b", "nvidia/qwen/qwen4-35b-a3b", "execucao"),
    ("cerebras", "qwen-3.8-27b", "cerebras/qwen-3.8-27b", "execucao"),
    ("groq", "openai/gpt-oss-20b", "groq/openai/gpt-oss-20b", "execucao"),
    ("groq", "qwen/qwen3.8-27b", "groq/qwen/qwen3.8-27b", "execucao"),
    ("google", "gemini-3.6-flash", "google/gemini-3.6-flash", "execucao"),
    ("google", "gemini-3.5-flash-lite", "google/gemini-3.5-flash-lite", "execucao"),
    ("google", "gemma-4-31b-it", "google/gemma-4-31b-it", "execucao"),
    ("google", "gemma-4-26b-a4b-it", "google/gemma-4-26b-a4b-it", "execucao"),
    ("kaggle", "qwen3.6-35b-a3b", "kaggle/qwen3.6-35b-a3b", "execucao"),
]

FERRAMENTAS = [
    {
        "type": "function",
        "function": {
            "name": "ler_arquivo",
            "description": "Lê um arquivo do projeto.",
            "parameters": {"type": "object", "properties": {"caminho": {"type": "string"}}, "required": ["caminho"]},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "buscar_texto",
            "description": "Procura um padrão (regex) em todos os arquivos do projeto.",
            "parameters": {"type": "object", "properties": {"padrao": {"type": "string"}}, "required": ["padrao"]},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "rodar_comando",
            "description": "Executa um comando de terminal no projeto.",
            "parameters": {"type": "object", "properties": {"comando": {"type": "string"}}, "required": ["comando"]},
        },
    },
]

CODIGO_BUG = """def busca_binaria(lista, alvo):
    esq, dir = 0, len(lista) - 1
    while esq < dir:
        meio = (esq + dir) // 2
        if lista[meio] == alvo:
            return meio
        if lista[meio] < alvo:
            esq = meio + 1
        else:
            dir = meio - 1
    return -1"""

TESTES_SLUG = """
casos = [("Olá, Mundo!", "ola-mundo"), ("  Ação   Rápida  ", "acao-rapida"),
         ("C++ & Python 3", "c-python-3"), ("---", ""), ("Já_é Hoje", "ja-e-hoje")]
for entrada, esperado in casos:
    obtido = slugify(entrada)
    assert obtido == esperado, (entrada, obtido, esperado)
print("OK")
"""


def t_ferramenta_busca(msg):
    c = (msg.get("tool_calls") or [{}])[0].get("function", {})
    args = json.loads(c.get("arguments") or "{}") if c else {}
    return c.get("name") == "buscar_texto" and "calcular_frete" in args.get("padrao", "")


def t_ferramenta_comando(msg):
    c = (msg.get("tool_calls") or [{}])[0].get("function", {})
    args = json.loads(c.get("arguments") or "{}") if c else {}
    cmd = args.get("comando", "")
    return c.get("name") == "rodar_comando" and "pytest" in cmd and "tests" in cmd


def t_json(msg):
    txt = (msg.get("content") or "").strip()
    txt = re.sub(r"^```(?:json)?|```$", "", txt.strip(), flags=re.M).strip()
    try:
        d = json.loads(txt)
    except ValueError:
        return False
    return d == {"nome": "Marina Souza", "idade": 34, "cidade": "Recife", "linguagens": ["Go", "Rust"]}


PROIBIDO = re.compile(
    r"\b(import\s+(os|sys|subprocess|socket|shutil|urllib|requests|http|pathlib|ctypes)|"
    r"from\s+(os|sys|subprocess|socket|shutil|urllib|requests|http|pathlib|ctypes)|"
    r"__import__|open\s*\(|exec\s*\(|eval\s*\(|compile\s*\()"
)


def t_codigo(msg):
    return _rodar_codigo(msg, "def slugify", TESTES_SLUG)


def _rodar_codigo(msg, assinatura, testes):
    txt = msg.get("content") or ""
    m = re.search(r"```(?:python)?\n(.*?)```", txt, re.S)
    codigo = m.group(1) if m else txt
    if assinatura not in codigo or PROIBIDO.search(codigo):
        return False
    with tempfile.TemporaryDirectory() as d:
        Path(d, "t.py").write_text(codigo + "\n" + testes)
        try:
            r = subprocess.run(
                [sys.executable, "-I", "-S", "t.py"], cwd=d, env={}, capture_output=True, text=True, timeout=10
            )
        except subprocess.TimeoutExpired:
            return False
    return r.stdout.strip().endswith("OK")


def ultima_linha(msg):
    linhas = [x.strip() for x in (msg.get("content") or "").strip().splitlines() if x.strip()]
    return linhas[-1] if linhas else ""


def t_bug(msg):
    final = ultima_linha(msg).lower()
    return bool(re.search(r"\b3\b", final))


def t_logica(msg):
    return "carla" in ultima_linha(msg).lower()


def t_calculo(msg):
    linha = re.sub(r"(?<=\d)[.,\s](?=\d{3}\b)", "", ultima_linha(msg))
    return "116280" in re.findall(r"\d+", linha)


TESTES_FAIXAS = """
casos = [([], ""), ([5], "5"), ([3, 1, 2], "1-3"), ([1, 3, 4, 5, 7, 9, 8], "1,3-5,7-9"),
         ([4, 4, 2, 3, 3], "2-4"), ([-3, -1, -2, 1, 3, 4, 5], "-3--1,1,3-5"), ([10, 12], "10,12"),
         ([0, -1], "-1-0")]
for entrada, esperado in casos:
    obtido = compactar_faixas(entrada)
    assert obtido == esperado, (entrada, obtido, esperado)
print("OK")
"""

CODIGO_ARMADILHA = """def f(x, acc=[]):
    acc.append(x)
    return acc

fs = [lambda: i * 2 for i in range(3)]
print(f(1), f(2), [g() for g in fs])"""


def t_codigo_faixas(msg):
    return _rodar_codigo(msg, "def compactar_faixas", TESTES_FAIXAS)


def t_logica2(msg):
    final = ultima_linha(msg).lower()
    return "java" in final and "vim" in final


def t_saida(msg):
    final = re.sub(r"\s+", "", ultima_linha(msg).split(":", 1)[-1]).strip("`")
    return final == "[1,2][1,2][4,4,4]"


def t_inclusao(msg):
    return "266" in re.findall(r"\d+", ultima_linha(msg))


TAREFAS_ATIVAS = []  # definido em main()
TAREFAS = [
    (
        "simples",
        "ferramenta: buscar",
        {
            "tools": FERRAMENTAS,
            "messages": [
                {"role": "user", "content": "Onde a função calcular_frete é definida no projeto? Use uma ferramenta."}
            ],
        },
        t_ferramenta_busca,
    ),
    (
        "simples",
        "ferramenta: comando",
        {
            "tools": FERRAMENTAS,
            "messages": [
                {"role": "user", "content": "Rode os testes do projeto com pytest na pasta tests. Use uma ferramenta."}
            ],
        },
        t_ferramenta_comando,
    ),
    (
        "simples",
        "extrair JSON",
        {
            "messages": [
                {
                    "role": "user",
                    "content": "Extraia um JSON com as chaves nome (texto), idade (número), cidade (texto) e "
                    "linguagens (lista) deste texto e responda APENAS o JSON, sem comentários:\n"
                    '"Marina Souza tem 34 anos, mora em Recife e programa em Go e Rust."',
                }
            ]
        },
        t_json,
    ),
    (
        "complexo",
        "código: slugify",
        {
            "messages": [
                {
                    "role": "user",
                    "content": "Escreva em Python uma função slugify(texto) que: remove acentos (sem bibliotecas "
                    "externas; pode usar unicodedata), converte para minúsculas, troca qualquer sequência de caracteres que não "
                    "seja letra ou número por um único hífen e remove hífens no início e no fim. Exemplos: 'Olá, Mundo!' -> "
                    "'ola-mundo'; 'C++ & Python 3' -> 'c-python-3'; '---' -> ''. Responda só com um bloco ```python```.",
                }
            ]
        },
        t_codigo,
    ),
    (
        "complexo",
        "achar bug",
        {
            "messages": [
                {
                    "role": "user",
                    "content": "Esta busca binária às vezes não acha um elemento que está na lista. Explique "
                    "o bug em poucas linhas e termine com uma linha no formato 'LINHA: <número da linha do bug>' (a linha "
                    "1 é a do def).\n\n" + CODIGO_BUG,
                }
            ]
        },
        t_bug,
    ),
    (
        "complexo",
        "lógica",
        {
            "messages": [
                {
                    "role": "user",
                    "content": "Ana, Bruno, Carla e Davi fizeram deploy em dias diferentes de segunda a "
                    "quinta. Bruno fez deploy depois de Ana, mas não na terça. Carla não fez na segunda nem na quinta. Davi fez no dia "
                    "seguinte ao de Carla. Ana fez na segunda. Quem fez deploy na terça? Raciocine e termine com uma "
                    "linha 'RESPOSTA: <nome>'.",
                }
            ]
        },
        t_logica,
    ),
    (
        "complexo",
        "cálculo",
        {
            "messages": [
                {
                    "role": "user",
                    "content": "Um servidor gera 57 tokens/s. Cada tarefa precisa de 2 respostas de 1.140 "
                    "tokens e o servidor fica ocioso 30 s entre tarefas. Quantas tarefas completas cabem em 1 hora, e "
                    "quantos tokens são gerados nessas tarefas? Termine com 'RESPOSTA: <tokens gerados>' (só o número).",
                }
            ]
        },
        t_calculo,
    ),
    (
        "dificil",
        "código: faixas",
        {
            "messages": [
                {
                    "role": "user",
                    "content": "Escreva em Python compactar_faixas(nums) que recebe uma lista de inteiros "
                    "(desordenada, com repetidos e negativos) e devolve uma string com os valores distintos em ordem, "
                    "juntando sequências consecutivas de 2 ou mais números como 'início-fim' e separando por vírgula, sem "
                    "espaços. Exemplos: [1,3,4,5,7,9,8] -> '1,3-5,7-9'; [-3,-1,-2,1] -> '-3--1,1'; [] -> ''. "
                    "Responda só com um bloco ```python```.",
                }
            ]
        },
        t_codigo_faixas,
    ),
    (
        "dificil",
        "lógica 2 atributos",
        {
            "messages": [
                {
                    "role": "user",
                    "content": "Ana, Bruno, Carla e Davi usam cada um uma linguagem diferente (Go, Rust, "
                    "Python, Java) e um editor diferente (Vim, Emacs, VSCode, Helix). Pistas: 1) Quem usa Rust usa Helix. "
                    "2) Ana não usa Python nem Java. 3) Bruno usa VSCode. 4) Quem usa Go não usa Vim. 5) Carla usa Java ou "
                    "Python e não usa Emacs. 6) Davi não usa Rust. 7) Quem usa Python usa Emacs. Qual linguagem e qual "
                    "editor Carla usa? Raciocine e termine com 'RESPOSTA: <linguagem>, <editor>'.",
                }
            ]
        },
        t_logica2,
    ),
    (
        "dificil",
        "saída exata",
        {
            "messages": [
                {
                    "role": "user",
                    "content": "Sem executar, qual é a saída exata deste programa Python? Explique em poucas "
                    "linhas e termine com uma linha 'SAÍDA: <saída exata>'.\n\n" + CODIGO_ARMADILHA,
                }
            ]
        },
        t_saida,
    ),
    (
        "dificil",
        "inclusão-exclusão",
        {
            "messages": [
                {
                    "role": "user",
                    "content": "Quantos inteiros de 1 a 1000 (inclusive) não são divisíveis por 2, nem por 3, "
                    "nem por 5? Mostre o cálculo e termine com 'RESPOSTA: <número>'.",
                }
            ]
        },
        t_inclusao,
    ),
]
# Conferência das respostas:
#   lógica  -> Ana seg; Bruno não ter -> Carla ter, Davi qua, Bruno qui. Terça = Carla.
#   cálculo -> cada tarefa gera 2*1140 = 2280 tokens em 40 s, + 30 s ocioso = 70 s. 51 tarefas cabem
#              em 1 h (51*40 + 50*30 = 3540 s; 52 passaria de 3600). 51 * 2280 = 116280 tokens.
#   bug     -> linha 3: `while esq < dir` deveria ser `<=` (o último candidato nunca é testado).
#   lógica 2 atributos -> solução única (conferida por força bruta): Carla = Java + Vim.
#   saída exata -> [1, 2] [1, 2] [4, 4, 4] (default mutável compartilhado + late binding do lambda).
#   inclusão-exclusão -> 1000 - (500+333+200) + (166+100+66) - 33 = 266.


def carregar_env():
    env = {}
    for nome in (".env", ".env.kaggle"):
        f = CHAVES_DIR / nome
        if f.exists():
            for linha in f.read_text().splitlines():
                m = re.match(r'^([A-Z_]+)="?([^"]*)"?\s*$', linha)
                if m and m.group(2):
                    env[m.group(1)] = m.group(2)
    return env


def chamar(url, chave, modelo, corpo, timeout=180):
    corpo = {"model": modelo, "max_tokens": 4096, "temperature": 0.2, **corpo}
    req = urllib.request.Request(
        f"{url}/chat/completions",
        data=json.dumps(corpo).encode(),
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {chave}",
            "User-Agent": "benchmark-agente",
        },
    )
    t0 = time.time()
    with urllib.request.urlopen(req, timeout=timeout) as r:
        out = json.loads(r.read())
    dt = time.time() - t0
    return out["choices"][0]["message"], out.get("usage") or {}, dt


def rodar_modelo(prov, modelo, oc_id, categoria, env, reps, segredos):
    base, var = PROVEDORES[prov]
    if prov == "kaggle":
        base = env.get("KAGGLE_LLM_BASE_URL")
    chave = env.get(var)
    if not chave or not base:
        return None
    linhas = []
    for nivel, nome, corpo, teste in TAREFAS_ATIVAS:
        for _ in range(reps):
            try:
                msg, uso, dt = chamar(base, chave, modelo, corpo)
                ok = bool(teste(msg))
                saida = uso.get("completion_tokens") or 0
                linhas.append(
                    {
                        "nivel": nivel,
                        "tarefa": nome,
                        "ok": ok,
                        "s": round(dt, 1),
                        "tok_s": round(saida / dt, 1) if dt else 0,
                        "erro": "",
                    }
                )
            except urllib.error.HTTPError as e:
                linhas.append(
                    {"nivel": nivel, "tarefa": nome, "ok": False, "s": 0, "tok_s": 0, "erro": f"HTTP {e.code}"}
                )
                if e.code == 429:
                    time.sleep(30)
            except Exception as e:
                msg = str(e)
                for s in segredos:
                    msg = msg.replace(s, "***")
                linhas.append({"nivel": nivel, "tarefa": nome, "ok": False, "s": 0, "tok_s": 0, "erro": msg[:40]})
            if prov == "groq":
                time.sleep(8)  # 8 mil tokens/min no plano gratuito
    return {"provedor": prov, "modelo": modelo, "opencode": oc_id, "categoria": categoria, "linhas": linhas}


def resumo(r):
    def taxa(nivel):
        ls = [li for li in r["linhas"] if li["nivel"] == nivel]
        return sum(li["ok"] for li in ls), len(ls)

    oks = [li for li in r["linhas"] if not li["erro"]]
    lat = sorted(li["s"] for li in oks)
    vel = sorted(li["tok_s"] for li in oks if li["tok_s"])

    def med(v):
        return v[len(v) // 2] if v else 0

    erros = sorted({li["erro"] for li in r["linhas"] if li["erro"]})
    return taxa("simples"), taxa("complexo"), taxa("dificil"), med(lat), med(vel), erros


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--so", help="só este provedor")
    ap.add_argument("--repeticoes", type=int, default=1)
    ap.add_argument("--nivel", choices=["simples", "complexo", "dificil"], help="só tarefas deste nível")
    ap.add_argument("--modelos", help="só modelos cujo id contém algum destes trechos (separados por vírgula)")
    ap.add_argument("--camada", choices=["advisor", "execucao"], help="só modelos desta camada de tarefa")
    a = ap.parse_args()
    global TAREFAS_ATIVAS
    TAREFAS_ATIVAS = [t for t in TAREFAS if not a.nivel or t[0] == a.nivel]
    env = carregar_env()
    segredos = [v for k, v in env.items() if "KEY" in k and len(v) > 8]
    alvos = [
        m
        for m in MODELOS
        if (not a.so or m[0] == a.so)
        and (not a.modelos or any(t.strip() in m[2] for t in a.modelos.split(",")))
        and (not a.camada or m[3] == a.camada)
    ]

    # Um fio por provedor (respeita limites por minuto); provedores rodam em paralelo.
    por_prov = {}
    for m in alvos:
        por_prov.setdefault(m[0], []).append(m)
    resultados = []

    def rodar_prov(ms):
        return [rodar_modelo(p, mod, oc, cat, env, a.repeticoes, segredos) for p, mod, oc, cat in ms]

    with cf.ThreadPoolExecutor(len(por_prov) or 1) as ex:
        for lst in ex.map(rodar_prov, por_prov.values()):
            resultados += [r for r in lst if r]

    def fmt(ok_n):
        return f"{ok_n[0]}/{ok_n[1]}" if ok_n[1] else "—"

    linhas_md = [
        "| Modelo (id no OpenCode) | Camada | Simples | Complexo | Difícil | Latência mediana | Saída (tok/s) | Erros |",
        "|---|---|---|---|---|---|---|---|",
    ]

    def chave(r):
        return (-resumo(r)[2][0], -resumo(r)[1][0], -resumo(r)[0][0], resumo(r)[3])

    for r in sorted(resultados, key=chave):
        s_, c_, d_, lat, vel, erros = resumo(r)
        linhas_md.append(
            f"| `{r['opencode']}` | {r['categoria']} | {fmt(s_)} | {fmt(c_)} | {fmt(d_)} | "
            f"{lat:.1f} s | {vel:.0f} | {', '.join(erros) or '—'} |"
        )
    detalhe = [
        "",
        "| Modelo | " + " | ".join(t[1] for t in TAREFAS_ATIVAS) + " |",
        "|---|" + "---|" * len(TAREFAS_ATIVAS),
    ]
    for r in resultados:
        cel = []
        for _, nome, _, _ in TAREFAS_ATIVAS:
            ls = [li for li in r["linhas"] if li["tarefa"] == nome]
            cel.append(" ".join(("✅" if li["ok"] else ("⚠️" if li["erro"] else "❌")) + f"{li['s']:.0f}s" for li in ls))
        detalhe.append(f"| `{r['opencode']}` | " + " | ".join(cel) + " |")
    tabela = "\n".join(linhas_md + detalhe)
    print(tabela)

    saida = ROOT / "bench" / "resultados"
    saida.mkdir(parents=True, exist_ok=True)
    data = datetime.datetime.now().strftime("%Y-%m-%d_%H%M")
    (saida / f"{data}.md").write_text(f"# Benchmark {data}\n\n{tabela}\n")
    (saida / f"{data}.json").write_text(json.dumps(resultados, ensure_ascii=False, indent=1))
    print(f"\nGravado em bench/resultados/{data}.md")


if __name__ == "__main__":
    main()
