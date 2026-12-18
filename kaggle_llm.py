#!/usr/bin/env python3
"""Sobe e acompanha o servidor de LLM no Kaggle (GPU T4 x2) a partir da sua máquina.

Uso:
  python3 kaggle_llm.py up [--modelo qwen36-35b] [--horas 6] [--ocioso 45] [--ctx 65536]
  python3 kaggle_llm.py status     # estado do run e teste de saúde da URL
  python3 kaggle_llm.py logs       # log ao vivo do Kaggle
  python3 kaggle_llm.py testar     # manda uma pergunta para o modelo
  python3 kaggle_llm.py modelos    # lista os modelos prontos

Requer o CLI oficial do Kaggle, logado com `kaggle auth login` ou com o token de
kaggle.com/settings/api salvo em ~/.kaggle/access_token, e conta com
telefone verificado (necessário para GPU e internet).

Cada `up` gera uma chave de API nova. A URL, a chave e o nome do modelo vão para
~/.config/agente-chaves/.env.kaggle (permissão 600), fora da pasta do projeto, que o
./iniciar.sh carrega antes de abrir o OpenCode.
"""

import argparse
import contextlib
import functools
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
TEMPLATE = ROOT / "kaggle" / "servidor_llm.py"
# Segredos ficam fora da pasta do projeto, onde as ferramentas do agente (grep, read) não alcançam.
CHAVES_DIR = Path(os.environ.get("AGENTE_CHAVES_DIR", Path.home() / ".config" / "agente-chaves"))
ENV_FILE = CHAVES_DIR / ".env.kaggle"


def migrar_segredos():
    """Move .env e .env.kaggle antigos da pasta do projeto para CHAVES_DIR (uma vez)."""
    CHAVES_DIR.mkdir(parents=True, exist_ok=True)
    CHAVES_DIR.chmod(0o700)
    for nome in (".env", ".env.kaggle"):
        antigo, novo = ROOT / nome, CHAVES_DIR / nome
        if antigo.exists() and (not novo.exists() or antigo.stat().st_mtime > novo.stat().st_mtime):
            antigo.replace(novo)
            novo.chmod(0o600)


SLUG = "servidor-llm-agente"

# Modelos testados para caber em 2x T4 (30 GB de VRAM, sobrando espaço para o contexto).
# "gb" é o tamanho do arquivo GGUF quantizado; o contexto e as camadas na GPU consomem o restante.
MODELOS = {
    "qwen36-35b": {  # MoE, 3B ativos: rápido (~57 tok/s medido em 2x T4 por terceiros)
        "repo": "unsloth/Qwen3.6-35B-A3B-GGUF",
        "file": "Qwen3.6-35B-A3B-UD-Q4_K_M.gguf",
        "alias": "qwen3.6-35b-a3b",
        "ctx": 65536,
        "gb": 22.1,
    },
    "qwen38-27b": {  # denso: mais forte em raciocínio, mais lento
        "repo": "unsloth/Qwen3.8-27B-GGUF",
        "file": "Qwen3.8-27B-UD-Q4_K_XL.gguf",
        "alias": "qwen3.8-27b",
        "ctx": 49152,
        "gb": 17.7,
    },
    "deepseek-r1-distill-qwen-7b": {  # raciocínio leve, cabe com contexto grande
        "repo": "unsloth/DeepSeek-R1-Distill-Qwen-7B-GGUF",
        "file": "DeepSeek-R1-Distill-Qwen-7B-Q4_K_M.gguf",
        "alias": "deepseek-r1-distill-qwen-7b",
        "ctx": 65536,
        "gb": 4.7,
    },
    "deepseek-r1-distill-qwen-14b": {  # raciocínio médio; bom para código e plano
        "repo": "unsloth/DeepSeek-R1-Distill-Qwen-14B-GGUF",
        "file": "DeepSeek-R1-Distill-Qwen-14B-Q4_K_M.gguf",
        "alias": "deepseek-r1-distill-qwen-14b",
        "ctx": 65536,
        "gb": 9.0,
    },
}
# Modelos grandes (70B+) não cabem com folga em 2x T4 (16 GB cada). Só adicione
# se mudar para uma instância com mais VRAM ou usar quantização muito agressiva (Q2_K).
LLAMA_TAG = "b13265"  # versão do llama.cpp fixada (binário oficial com CUDA 12.8)


def kaggle_bin():
    exe = shutil.which("kaggle")
    if not exe:
        sys.exit("CLI do Kaggle não encontrado. Instale com:  pip install --user kaggle")
    return exe


@functools.cache
def kaggle_user():
    if os.environ.get("KAGGLE_USERNAME"):
        return os.environ["KAGGLE_USERNAME"]
    cfg = Path(os.environ.get("KAGGLE_CONFIG_DIR", Path.home() / ".kaggle")) / "kaggle.json"
    if cfg.exists():
        return json.loads(cfg.read_text())["username"]
    # Token novo (~/.kaggle/access_token, KAGGLE_API_TOKEN ou `kaggle auth login`):
    # o próprio CLI descobre o usuário.
    r = subprocess.run([kaggle_bin(), "config", "view"], text=True, capture_output=True)
    if m := re.search(r"username:\s*(\S+)", r.stdout):
        return m.group(1)
    sys.exit(
        "Não achei seu login do Kaggle. Faça um destes:\n"
        "  kaggle auth login                       (login pelo navegador)\n"
        "  ou salve o token de kaggle.com/settings/api em ~/.kaggle/access_token"
    )


def ref():
    return f"{kaggle_user()}/{SLUG}"


def read_env():
    migrar_segredos()
    env = {}
    if ENV_FILE.exists():
        for line in ENV_FILE.read_text().splitlines():
            if "=" in line and not line.lstrip().startswith("#"):
                k, v = line.split("=", 1)
                env[k.strip()] = v.strip().strip('"')
    return env


def write_env(values):
    migrar_segredos()
    ENV_FILE.write_text(
        "# Gerado por kaggle_llm.py — não versionar\n" + "".join(f'{k}="{v}"\n' for k, v in values.items())
    )
    ENV_FILE.chmod(0o600)


def cmd_up(a):
    m = MODELOS[a.modelo]
    user = kaggle_user()
    # O Kaggle deixa na fila (sem aviso) um run cujo tempo limite passa da cota de GPU restante.
    restante = gpu_quota_restante()
    pedido = int(a.horas * 3600) + 600  # 10 min de folga para baixar e carregar o modelo
    if restante is not None:
        print(f"Cota de GPU restante nesta semana: {restante / 3600:.1f} h")
        if restante < 3600:
            sys.exit("Menos de 1 h de GPU restante; espere a cota renovar (Kaggle → Settings → Quotas).")
        if pedido > restante:
            pedido = restante
            a.horas = round((restante - 600) / 3600, 1)
            print(f"Tempo no ar reduzido para {a.horas} h para caber na cota.")
    api_key = "kgl-" + secrets.token_urlsafe(32)
    config = {
        "api_key": api_key,
        "model_repo": m["repo"],
        "model_file": m["file"],
        "alias": m["alias"],
        "ctx": a.ctx or m["ctx"],
        "llama_tag": a.llama_tag,
        "idle_minutes": a.ocioso,
        "max_hours": a.horas,
    }
    code = TEMPLATE.read_text().replace("__CONFIG_JSON__", json.dumps(config))
    meta = {
        "id": f"{user}/{SLUG}",
        "title": SLUG,
        "code_file": "servidor_llm.py",
        "language": "python",
        "kernel_type": "script",
        "is_private": True,
        "enable_gpu": True,
        "enable_internet": True,
        "dataset_sources": [],
        "competition_sources": [],
        "kernel_sources": [],
        "model_sources": [],
    }

    print(
        f"Modelo: {m['repo']}/{m['file']} ({m['gb']} GB) · contexto {config['ctx']} · "
        f"desliga após {a.ocioso} min ocioso ou {a.horas} h"
    )
    # O código com a chave só existe numa pasta temporária, apagada logo após o envio.
    with tempfile.TemporaryDirectory() as tmp:
        Path(tmp, "servidor_llm.py").write_text(code)
        Path(tmp, "kernel-metadata.json").write_text(json.dumps(meta, indent=2))
        r = subprocess.run(
            [kaggle_bin(), "kernels", "push", "-p", tmp, "--accelerator", "NvidiaTeslaT4", "-t", str(pedido)],
            text=True,
            capture_output=True,
        )
    print((r.stdout + r.stderr).strip())
    if r.returncode != 0 or "push error" in (r.stdout + r.stderr).lower():
        sys.exit("O Kaggle recusou o envio (veja a mensagem acima).")

    write_env({"KAGGLE_LLM_BASE_URL": "", "KAGGLE_LLM_API_KEY": api_key, "KAGGLE_LLM_MODEL": m["alias"]})
    print(f"\nRun enviado: https://www.kaggle.com/code/{user}/{SLUG}")
    print("Acompanhando o log até a URL ficar pronta (Ctrl+C sai sem parar o servidor)...\n")
    follow_until_ready(api_key, m["alias"])


def gpu_quota_restante():
    """Segundos de GPU restantes na semana, pela API do Kaggle (None se não der para saber)."""
    py = Path(os.path.realpath(kaggle_bin())).parent / "python"
    codigo = (
        "import json\nfrom kaggle.api.kaggle_api_extended import KaggleApi\n"
        "from kagglesdk.kernels.types.kernels_api_service import ApiGetAcceleratorQuotaStatisticsRequest\n"
        "api = KaggleApi(); api.authenticate()\n"
        "with api.build_kaggle_client() as k:\n"
        "    s = k.kernels.kernels_api_client.get_accelerator_quota_statistics(ApiGetAcceleratorQuotaStatisticsRequest())\n"
        "print(s)\n"
    )
    try:
        r = subprocess.run(
            [str(py) if py.exists() else sys.executable, "-I", "-c", codigo], text=True, capture_output=True, timeout=60
        )
        g = json.loads(r.stdout.strip().splitlines()[-1])["gpuQuota"]

        def seg(v):
            # A API às vezes devolve valores como "1601.269887.0s": usa só o primeiro número.
            m = re.match(r"\d+(?:\.\d+)?", str(v))
            return float(m.group(0)) if m else 0.0

        return int(seg(g["totalTimeAllowed"]) - seg(g.get("timeUsed", "0s")) - seg(g.get("timeReserved", "0s")))
    except Exception:
        return None


def run_status():
    r = subprocess.run([kaggle_bin(), "kernels", "status", ref()], text=True, capture_output=True)
    m = re.search(r'status "(?:KernelWorkerStatus\.)?([A-Za-z_]+)"', r.stdout + r.stderr)
    return m.group(1).lower() if m else "desconhecido"


def follow_until_ready(api_key, alias, max_minutes=90):
    """Segue o log do run. Enquanto o run está na fila, o Kaggle recusa o log (erro 400);
    então tenta de novo a cada 20 s. O log recomeça do início a cada reconexão: linhas já vistas são puladas."""
    url, ready, seen, last_status = None, False, 0, None
    deadline = time.time() + max_minutes * 60
    try:
        while not ready and time.time() < deadline:
            status = run_status()
            if status != last_status:
                print(f"[kaggle] status do run: {status}", flush=True)
                last_status = status
            if status in ("complete", "error", "cancelrequested", "cancelacknowledged"):
                print("[kaggle] o run terminou antes da URL ficar pronta; veja o log com `python3 kaggle_llm.py logs`.")
                break
            if status != "running":
                time.sleep(20)
                continue
            proc = subprocess.Popen(
                [kaggle_bin(), "kernels", "logs", ref(), "-f"],
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
            )
            index = 0
            try:
                for raw in proc.stdout:
                    line = raw.rstrip()
                    if "Client Error" in line:  # log ainda indisponível
                        break
                    # o log do Kaggle às vezes vem como JSON por linha
                    try:
                        obj = json.loads(line)
                        line = (
                            (obj.get("data") or obj.get("message") or line).rstrip() if isinstance(obj, dict) else line
                        )
                    except (ValueError, AttributeError):
                        pass
                    # o log do Kaggle às vezes chega com UTF-8 lido como Latin-1 ("binÃ¡rio")
                    with contextlib.suppress(UnicodeEncodeError, UnicodeDecodeError):
                        line = line.encode("latin-1").decode("utf-8")
                    index += 1
                    if index <= seen:
                        continue
                    seen = index
                    if line:
                        print(line, flush=True)
                    if m := re.search(r"KAGGLE_LLM_URL=(https://\S+)", line):
                        url = m.group(1)
                    if "[pronto]" in line and url:
                        ready = True
                        break
            finally:
                proc.terminate()
            if not ready:
                time.sleep(20)
    except KeyboardInterrupt:
        pass
    if url:
        write_env({"KAGGLE_LLM_BASE_URL": f"{url}/v1", "KAGGLE_LLM_API_KEY": api_key, "KAGGLE_LLM_MODEL": alias})
        print(f"\n✅ Servidor pronto: {url}/v1  (modelo {alias})")
        print(f"   Configuração salva em {ENV_FILE}. Abra o agente com:  ./iniciar.sh")
    else:
        print(
            "\nA URL ainda não apareceu. Rode `python3 kaggle_llm.py logs` para continuar acompanhando "
            "e `python3 kaggle_llm.py status` quando estiver pronto."
        )


def health(env):
    base = env.get("KAGGLE_LLM_BASE_URL", "").removesuffix("/v1")
    if not base:
        return "sem URL ainda"
    for i in range(3):
        try:
            req = urllib.request.Request(f"{base}/health", headers={"User-Agent": "kaggle-llm-cliente"})
            with urllib.request.urlopen(req, timeout=15) as r:
                return f"{r.status} {r.read().decode()[:80]}"
        except Exception:
            if i < 2:
                time.sleep(2)
    return "inacessível"


# Estados de um run que já terminou (o túnel dele não volta).
RUN_ENCERRADO = {"complete", "error", "cancelacknowledged", "cancelrequested"}


def cmd_status(_):
    r = subprocess.run([kaggle_bin(), "kernels", "status", ref()], text=True, capture_output=True)
    print((r.stdout + r.stderr).strip())
    env = read_env()
    m = re.search(r'status "(?:KernelWorkerStatus\.)?([A-Za-z_]+)"', r.stdout + r.stderr)
    if m and m.group(1).lower() in RUN_ENCERRADO and env.get("KAGGLE_LLM_BASE_URL"):
        # Sem a URL velha, o ./iniciar.sh não perde tempo procurando um túnel que já caiu.
        env["KAGGLE_LLM_BASE_URL"] = ""
        write_env(env)
        print("Run encerrado: URL antiga apagada (rode `python3 kaggle_llm.py up` para subir de novo).")
    print(f"URL:    {env.get('KAGGLE_LLM_BASE_URL') or '—'}")
    print(f"Modelo: {env.get('KAGGLE_LLM_MODEL') or '—'}")
    print(f"Saúde:  {health(env)}")


def cmd_logs(_):
    env = read_env()
    if env.get("KAGGLE_LLM_API_KEY") and not env.get("KAGGLE_LLM_BASE_URL"):
        follow_until_ready(env["KAGGLE_LLM_API_KEY"], env.get("KAGGLE_LLM_MODEL", ""))
    else:
        subprocess.run([kaggle_bin(), "kernels", "logs", ref(), "-f"])


def chamar_api(env, path, body=None, timeout=300, tentativas=3, pausa=5):
    """POST /v1/<path> com retry exponencial e máscara de segredos nos erros."""
    base = env.get("KAGGLE_LLM_BASE_URL", "").removesuffix("/v1")
    if not base:
        sys.exit("Sem servidor pronto em .env.kaggle; rode `up` primeiro.")
    url = f"{base}/v1/{path}"
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {env['KAGGLE_LLM_API_KEY']}",
        "User-Agent": "kaggle-llm-cliente",
    }
    ultimo = None
    for i in range(tentativas):
        try:
            data = json.dumps(body).encode() if body is not None else None
            req = urllib.request.Request(url, data=data, headers=headers, method="POST" if body else "GET")
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return json.loads(r.read())
        except Exception as e:
            ultimo = e
            if i < tentativas - 1:
                time.sleep(pausa * (2**i))
    msg = str(ultimo)
    for segredo in (env.get("KAGGLE_LLM_API_KEY", ""),):
        msg = msg.replace(segredo, "***")
    sys.exit(f"Falha ao chamar a API ({url}): {msg}")


def cmd_testar(a):
    env = read_env()
    body = {
        "model": env["KAGGLE_LLM_MODEL"],
        "max_tokens": a.max_tokens,
        "temperature": a.temperatura,
        "top_p": a.top_p,
        "stream": a.stream,
        "messages": [{"role": "user", "content": a.pergunta}],
    }
    out = chamar_api(env, "chat/completions", body=body, timeout=a.timeout)
    msg = out.get("choices", [{}])[0].get("message", {})
    print(msg.get("content", "(sem conteúdo)"))
    t = out.get("timings") or {}
    if t.get("predicted_per_second"):
        print(f"\n({t['predicted_per_second']:.1f} tokens/s)")


def cmd_modelos(_):
    for k, m in MODELOS.items():
        print(f"{k:12} {m['repo']}/{m['file']}  {m['gb']} GB  contexto {m['ctx']}")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    up = sub.add_parser("up", help="envia e inicia o servidor no Kaggle")
    up.add_argument("--modelo", choices=MODELOS, default="qwen36-35b")
    up.add_argument("--horas", type=float, default=4, help="tempo máximo no ar (máx. 12; limitado à cota restante)")
    up.add_argument("--ocioso", type=int, default=20, help="desliga após N min sem uso (0 = nunca)")
    up.add_argument("--ctx", type=int, help="tamanho do contexto (padrão do modelo)")
    up.add_argument("--llama-tag", default=LLAMA_TAG, help="release do llama.cpp (ex.: b13265 ou latest)")
    sub.add_parser("status", help="estado do run e saúde da URL")
    sub.add_parser("logs", help="log ao vivo")
    t = sub.add_parser("testar", help="pergunta rápida ao modelo")
    t.add_argument("pergunta", nargs="?", default="Escreva uma função Python que inverte uma string.")
    t.add_argument("--max-tokens", type=int, default=300, help="máximo de tokens de saída")
    t.add_argument("--temperatura", type=float, default=0.2, help="temperatura (0 = mais determinístico)")
    t.add_argument("--top-p", type=float, default=1.0, help="top-p (amostragem de núcleo)")
    t.add_argument("--stream", action="store_true", default=False, help="streaming de tokens (se o servidor suportar)")
    t.add_argument("--timeout", type=int, default=300, help="timeout da requisição em segundos")
    sub.add_parser("modelos", help="lista os modelos prontos")
    a = p.parse_args()
    if a.cmd == "up" and not 0 < a.horas <= 12:
        sys.exit("--horas deve estar entre 0 e 12 (limite do Kaggle).")
    {"up": cmd_up, "status": cmd_status, "logs": cmd_logs, "testar": cmd_testar, "modelos": cmd_modelos}[a.cmd](a)


if __name__ == "__main__":
    main()
