"""Servidor de LLM para rodar no Kaggle (GPU T4 x2).

Este arquivo é um MODELO: o `kaggle_llm.py up` troca o marcador da linha CONFIG
pelas configurações do deploy (modelo, contexto, chave de API gerada na hora) e envia
o resultado ao Kaggle como um script privado. Não rode este arquivo direto.

Etapas:
  1. confere as GPUs;
  2. baixa o llama.cpp oficial (release do GitHub, SHA-256 conferido) ou,
     se o binário não rodar na imagem do Kaggle, compila a mesma versão;
  3. baixa o modelo GGUF do Hugging Face;
  4. sobe o llama-server em 127.0.0.1 com chave de API obrigatória;
  5. abre um túnel Cloudflare (sem conta) e imprime a URL;
  6. testa uma chamada de ferramenta;
  7. vigia o servidor e desliga sozinho quando fica ocioso, para poupar a cota.
"""

import hashlib
import json
import os
import re
import shutil
import subprocess
import tarfile
import time
import urllib.request
from pathlib import Path

CONFIG = json.loads(r"""__CONFIG_JSON__""")

API_KEY = CONFIG["api_key"]
MODEL_REPO = CONFIG["model_repo"]
MODEL_FILE = CONFIG["model_file"]
ALIAS = CONFIG["alias"]
CTX = int(CONFIG["ctx"])
LLAMA_TAG = CONFIG["llama_tag"]  # ex.: "b13265" ou "latest"
IDLE_MINUTES = int(CONFIG["idle_minutes"])
MAX_HOURS = float(CONFIG["max_hours"])

PORT = 8080
LOCAL = f"http://127.0.0.1:{PORT}"
WORK = Path("/kaggle/tmp") if Path("/kaggle/tmp").exists() else Path("/tmp/llm")  # noqa: S108 (VM descartável do Kaggle)
WORK.mkdir(parents=True, exist_ok=True)
START = time.time()
UA = {"User-Agent": "kaggle-llm-server", "Accept": "application/vnd.github+json"}


def log(stage, msg):
    print(f"[{time.strftime('%H:%M:%S')}] [{stage}] {msg}", flush=True)


def http_json(url, data=None, headers=None, timeout=60):
    req = urllib.request.Request(
        url,
        data=json.dumps(data).encode() if data is not None else None,
        headers={**UA, **(headers or {}), **({"Content-Type": "application/json"} if data is not None else {})},
    )
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode())


def download(url, dest, sha256=None):
    log("download", f"{url.rsplit('/', 1)[-1]} ...")
    h = hashlib.sha256()
    with (
        urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA["User-Agent"]}), timeout=120) as r,
        open(dest, "wb") as f,
    ):
        while chunk := r.read(1 << 22):
            f.write(chunk)
            h.update(chunk)
    if sha256:
        got = h.hexdigest()
        if got != sha256:
            raise SystemExit(f"SHA-256 não confere para {dest.name}: {got} != {sha256}")
        log("download", f"{dest.name}: SHA-256 conferido")
    return dest


def github_asset(repo, tag, name_regex):
    """Acha um arquivo de release. Com tag "latest", usa a release mais nova que tenha o arquivo
    (o llama.cpp publica os binários como pré-releases bNNNNN)."""
    base = f"https://api.github.com/repos/{repo}/releases"
    releases = http_json(f"{base}?per_page=15") if tag == "latest" else [http_json(f"{base}/tags/{tag}")]
    for rel in releases:
        for a in rel["assets"]:
            if re.fullmatch(name_regex, a["name"]):
                digest = (a.get("digest") or "").removeprefix("sha256:") or None
                return rel["tag_name"], a["browser_download_url"], a["name"], digest
    raise SystemExit(f"Nenhum arquivo {name_regex} na release {tag} de {repo}")


def extract(tgz, dest):
    with tarfile.open(tgz) as t:
        try:
            t.extractall(dest, filter="data")
        except TypeError:  # Python sem o parâmetro filter
            t.extractall(dest)  # noqa: S202 (só em Python antigo; arquivo com SHA-256 conferido)


# ---------------------------------------------------------------- 1. GPUs
gpus = (
    subprocess.run(
        ["nvidia-smi", "--query-gpu=name,memory.total", "--format=csv,noheader"], capture_output=True, text=True
    )
    .stdout.strip()
    .splitlines()
)
log("gpu", " | ".join(gpus) or "nenhuma GPU encontrada")
if len(gpus) < 2:
    log("gpu", "AVISO: esperado GPU T4 x2. Use --accelerator NvidiaTeslaT4 no push.")
if not gpus:
    raise SystemExit("Sem GPU: o servidor não vai rodar em CPU.")

# Bibliotecas do driver NVIDIA ficam aqui no Kaggle.
NVIDIA_LIBS = "/usr/local/nvidia/lib64"


# ---------------------------------------------------------------- 2. llama.cpp
def try_binary(server, libdirs):
    env = {**os.environ, "LD_LIBRARY_PATH": ":".join([*libdirs, NVIDIA_LIBS, os.environ.get("LD_LIBRARY_PATH", "")])}
    v = subprocess.run([str(server), "--version"], capture_output=True, text=True, env=env)
    d = subprocess.run([str(server), "--list-devices"], capture_output=True, text=True, env=env)
    out = v.stdout + v.stderr + d.stdout + d.stderr
    ok = v.returncode == 0 and d.returncode == 0 and "CUDA" in out
    log("llama", ("binário OK: " if ok else "binário falhou: ") + " ".join(out.split())[:400])
    return ok, env


def prebuilt():
    bindir = WORK / "llama-prebuilt"
    if bindir.exists():
        shutil.rmtree(bindir)
    bindir.mkdir()
    tag, url, name, digest = github_asset(
        "ggml-org/llama.cpp", LLAMA_TAG, r"llama-b\d+-bin-ubuntu-cuda-12\.\d+-x64\.tar\.gz"
    )
    log("llama", f"release {tag}: {name}")
    extract(download(url, WORK / name, digest), bindir)
    # Runtime CUDA (cudart/cublas) que acompanha a release, para não depender da versão da imagem.
    try:
        _, curl_, cname, cdigest = github_asset(
            "ggml-org/llama.cpp", tag, r"cudart-llama-b\d+-bin-ubuntu-cuda-12\.\d+-x64\.tar\.gz"
        )
        extract(download(curl_, WORK / cname, cdigest), bindir)
    except SystemExit as e:
        log("llama", f"sem pacote cudart ({e}); usando o CUDA da imagem")
    server = next(bindir.rglob("llama-server"))
    libdirs = sorted({str(p.parent) for p in bindir.rglob("*.so*")})
    return tag, server, libdirs


def build_from_source(tag):
    """Plano B: compila a mesma versão só para T4 (sm_75). Leva ~20-40 min."""
    src = WORK / "llama.cpp"
    if src.exists():
        shutil.rmtree(src)
    subprocess.run(
        ["git", "clone", "--depth", "1", "--branch", tag, "https://github.com/ggml-org/llama.cpp.git", str(src)],
        check=True,
    )
    # /usr/local/cuda é somente leitura no Kaggle: liga direto na libcuda do driver.
    cm = src / "ggml/src/ggml-cuda/CMakeLists.txt"
    cm.write_text(cm.read_text().replace("CUDA::cuda_driver", f"{NVIDIA_LIBS}/libcuda.so"))
    subprocess.run(
        [
            "cmake",
            "-S",
            str(src),
            "-B",
            str(src / "build"),
            "-DGGML_CUDA=ON",
            "-DCMAKE_CUDA_ARCHITECTURES=75",
            "-DCMAKE_BUILD_TYPE=Release",
            "-DLLAMA_BUILD_TESTS=OFF",
            "-DLLAMA_BUILD_EXAMPLES=OFF",
        ],
        check=True,
    )
    # -j2: mais que isso estoura a RAM do Kaggle durante o nvcc.
    subprocess.run(["cmake", "--build", str(src / "build"), "--target", "llama-server", "-j", "2"], check=True)
    server = src / "build/bin/llama-server"
    return server, [str(server.parent)]


tag, SERVER, LIBDIRS = prebuilt()
ok, SERVER_ENV = try_binary(SERVER, LIBDIRS)
if not ok:
    log("llama", f"compilando {tag} a partir do código-fonte oficial (plano B)...")
    SERVER, LIBDIRS = build_from_source(tag)
    ok, SERVER_ENV = try_binary(SERVER, LIBDIRS)
    if not ok:
        raise SystemExit("llama-server não roda nesta imagem; veja o log acima.")

# ---------------------------------------------------------------- 3. modelo
os.environ.setdefault("HF_XET_HIGH_PERFORMANCE", "1")
from huggingface_hub import hf_hub_download  # noqa: E402 (depois de configurar o ambiente; já vem na imagem do Kaggle)

log("modelo", f"baixando {MODEL_REPO}/{MODEL_FILE} (pode levar 5-15 min)...")
t0 = time.time()
MODEL_PATH = hf_hub_download(repo_id=MODEL_REPO, filename=MODEL_FILE, local_dir=str(WORK / "models"))
log("modelo", f"pronto em {time.time() - t0:.0f}s: {Path(MODEL_PATH).stat().st_size / 1e9:.1f} GB")

# ---------------------------------------------------------------- 4. llama-server
SERVER_LOG = WORK / "llama-server.log"
SERVER_ENV["LLAMA_API_KEY"] = API_KEY  # chave obrigatória em todas as rotas /v1
cmd = [
    str(SERVER),
    "--model",
    MODEL_PATH,
    "--alias",
    ALIAS,
    "--host",
    "127.0.0.1",
    "--port",
    str(PORT),
    "--ctx-size",
    str(CTX),
    "--n-gpu-layers",
    "999",
    "--split-mode",
    "layer",
    "--tensor-split",
    "1,1",
    "--flash-attn",
    "on",
    "--cache-type-k",
    "q8_0",
    "--cache-type-v",
    "q8_0",
    # Cache de prompt: 2 conversas ao mesmo tempo (ex.: explore + revisor) num KV compartilhado,
    # sem uma apagar o cache da outra; conversas em espera vão para a RAM (até 8 GB) e trechos
    # repetidos depois de edições são reaproveitados.
    "--parallel",
    "2",
    "--kv-unified",
    "--cache-ram",
    "8192",
    "--cache-reuse",
    "256",
    "--jinja",
    "--metrics",
    "--no-webui",
]
log("servidor", "iniciando llama-server...")
server = subprocess.Popen(cmd, env=SERVER_ENV, stdout=open(SERVER_LOG, "w"), stderr=subprocess.STDOUT)  # noqa: SIM115 (log aberto enquanto o servidor roda)


def tail(path, n=40):
    try:
        return "\n".join(Path(path).read_text(errors="replace").splitlines()[-n:])
    except OSError:
        return ""


for _i in range(180):  # até 15 min para carregar
    if server.poll() is not None:
        print(tail(SERVER_LOG), flush=True)
        raise SystemExit("llama-server terminou durante o carregamento (memória? contexto grande demais?).")
    try:
        if http_json(f"{LOCAL}/health", timeout=5).get("status") == "ok":
            break
    except Exception:  # noqa: S110 (servidor ainda carregando)
        pass
    time.sleep(5)
else:
    print(tail(SERVER_LOG), flush=True)
    raise SystemExit("llama-server não ficou saudável em 15 min.")
log("servidor", "saudável")
print(
    subprocess.run(
        ["nvidia-smi", "--query-gpu=index,memory.used,memory.total", "--format=csv"], capture_output=True, text=True
    ).stdout,
    flush=True,
)

# ---------------------------------------------------------------- 5. túnel
_, cf_url, cf_name, cf_digest = github_asset("cloudflare/cloudflared", "latest", r"cloudflared-linux-amd64")
CF = download(cf_url, WORK / cf_name, cf_digest)
CF.chmod(0o755)


def abrir_tunel(cmd, log_path, padrao, espera=60):
    """Abre um túnel e devolve (processo, URL pública) ou (None, None)."""
    proc = subprocess.Popen(cmd, stdout=open(log_path, "w"), stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL)  # noqa: SIM115
    for _ in range(espera // 2):
        m = re.search(padrao, log_path.read_text(errors="replace"))
        if m:
            return proc, m.group(0)
        if proc.poll() is not None:
            break
        time.sleep(2)
    proc.terminate()
    print(tail(log_path, 8), flush=True)
    return None, None


# O túnel rápido da Cloudflare às vezes responde 429 para IPs compartilhados do Kaggle:
# tenta de novo com espera crescente e, se não der, usa o localhost.run (túnel SSH, sem conta).
tunnel, PUBLIC = None, None
for tentativa, pausa in enumerate((0, 20, 45, 90), 1):
    time.sleep(pausa)
    log("tunel", f"Cloudflare, tentativa {tentativa}...")
    tunnel, PUBLIC = abrir_tunel(
        [
            str(CF),
            "tunnel",
            "--no-autoupdate",
            "--protocol",
            "http2",
            "--edge-ip-version",
            "4",
            "--url",
            LOCAL,
            "--http-host-header",
            f"localhost:{PORT}",
        ],
        WORK / "cloudflared.log",
        r"https://[a-z0-9-]+\.trycloudflare\.com",
    )
    if PUBLIC:
        break
if not PUBLIC and shutil.which("ssh"):
    log("tunel", "Cloudflare indisponível; tentando localhost.run (SSH)...")
    tunnel, PUBLIC = abrir_tunel(
        [
            "ssh",
            "-o",
            "StrictHostKeyChecking=accept-new",
            "-o",
            "ServerAliveInterval=30",
            "-o",
            "ExitOnForwardFailure=yes",
            "-R",
            f"80:127.0.0.1:{PORT}",
            "nokey@localhost.run",
        ],
        WORK / "localhostrun.log",
        r"https://[a-z0-9-]+\.lhr\.life",
        espera=90,
    )
if not PUBLIC:
    raise SystemExit("Nenhum túnel abriu (Cloudflare e localhost.run).")
log("tunel", f"aberto: {PUBLIC.split('//')[1].split('.', 1)[1]}")

# ---------------------------------------------------------------- 6. autoteste (chamada de ferramenta)
AUTH = {"Authorization": f"Bearer {API_KEY}"}
try:
    r = http_json(
        f"{LOCAL}/v1/chat/completions",
        headers=AUTH,
        timeout=300,
        data={
            "model": ALIAS,
            "max_tokens": 512,
            "messages": [{"role": "user", "content": "Que horas são em Brasília? Use a ferramenta."}],
            "tools": [
                {
                    "type": "function",
                    "function": {
                        "name": "hora_atual",
                        "description": "Retorna a hora atual de um fuso horário",
                        "parameters": {
                            "type": "object",
                            "properties": {"fuso": {"type": "string"}},
                            "required": ["fuso"],
                        },
                    },
                }
            ],
        },
    )
    calls = r["choices"][0]["message"].get("tool_calls") or []
    log(
        "teste",
        "chamada de ferramenta OK: " + json.dumps(calls[0]["function"], ensure_ascii=False)
        if calls
        else "o modelo respondeu sem chamar ferramenta (ainda funciona, mas confira o template)",
    )
except Exception as e:  # o servidor continua no ar mesmo se o teste falhar
    log("teste", f"falhou: {e}")

print("=" * 70, flush=True)
print(f"KAGGLE_LLM_URL={PUBLIC}", flush=True)
print(f"KAGGLE_LLM_MODEL={ALIAS}", flush=True)
print("[pronto] servidor no ar", flush=True)
print("=" * 70, flush=True)


# ---------------------------------------------------------------- 7. vigia
def tokens_total():
    req = urllib.request.Request(f"{LOCAL}/metrics", headers=AUTH)
    with urllib.request.urlopen(req, timeout=10) as r:
        text = r.read().decode()
    total = 0.0
    for name in ("llamacpp:prompt_tokens_total", "llamacpp:tokens_predicted_total"):
        m = re.search(rf"^{re.escape(name)}\s+([0-9.eE+]+)", text, re.M)
        total += float(m.group(1)) if m else 0
    return total


last_total, last_activity = -1.0, time.time()
while True:
    time.sleep(60)
    if server.poll() is not None:
        print(tail(SERVER_LOG), flush=True)
        log("vigia", "llama-server caiu; encerrando.")
        break
    if tunnel.poll() is not None:
        log("vigia", "túnel caiu; encerrando.")
        break
    try:
        total = tokens_total()
        if total != last_total:
            last_total, last_activity = total, time.time()
    except Exception as e:
        log("vigia", f"métricas indisponíveis: {e}")
    idle = (time.time() - last_activity) / 60
    up = (time.time() - START) / 3600
    if int(time.time() - START) // 60 % 10 == 0:
        gpu = (
            subprocess.run(
                ["nvidia-smi", "--query-gpu=utilization.gpu,memory.used", "--format=csv,noheader"],
                capture_output=True,
                text=True,
            )
            .stdout.strip()
            .replace("\n", " | ")
        )
        log("vigia", f"no ar há {up:.1f} h, ocioso há {idle:.0f} min, GPU: {gpu}")
    if IDLE_MINUTES > 0 and idle >= IDLE_MINUTES:
        log("vigia", f"ocioso por {IDLE_MINUTES} min; desligando para poupar a cota.")
        break
    if up >= MAX_HOURS:
        log("vigia", f"limite de {MAX_HOURS} h atingido; desligando.")
        break

for p in (tunnel, server):
    p.terminate()
log("fim", "servidor encerrado")
