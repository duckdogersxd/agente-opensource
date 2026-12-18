#!/usr/bin/env python3
"""Diagnóstico do agente: junta num relatório tudo o que ajuda a entender um erro.

Seções: ambiente, modelos escolhidos, chaves preenchidas (só os nomes), situação dos provedores,
erros recentes do log do OpenCode (agrupados, com a causa provável quando o erro é conhecido) e
erros e retries registrados pelo plugin `uso`. Com --sessao, mostra só o que envolve aquela sessão.

Tudo passa por um filtro que troca chaves, tokens e a sua pasta pessoal por marcadores, então o
relatório pode ser colado numa issue. Confira antes mesmo assim.

Uso:
  python3 scripts/diagnosticar.py                      # últimas 24 h
  python3 scripts/diagnosticar.py --horas 2
  python3 scripts/diagnosticar.py --sessao ses_d852...  # ids: opencode session list
  python3 scripts/diagnosticar.py --sem-rede            # não testa os provedores
"""

import argparse
import collections
import concurrent.futures as cf
import json
import os
import platform
import re
import subprocess
import sys
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DADOS = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share")
ESTADO = Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local" / "state")
LOG_OPENCODE = DADOS / "opencode" / "log" / "opencode.log"
USO = Path(os.environ.get("AGENTE_USO_ARQUIVO") or ESTADO / "agente-opensource" / "uso.jsonl")

# Sem chave, um serviço no ar responde 401/403; 5xx ou nenhuma resposta indicam problema deles.
PROVEDORES = {
    "OpenCode Zen (conta)": "https://opencode.ai/console/api/v2/config",
    "OpenCode Zen (modelos)": "https://opencode.ai/inference/openai/v1/models",
    "Cerebras": "https://api.cerebras.ai/v1/models",
    "Groq": "https://api.groq.com/openai/v1/models",
    "NVIDIA": "https://integrate.api.nvidia.com/v1/models",
    "OpenRouter": "https://openrouter.ai/api/v1/key",
    "AIHubMix": "https://aihubmix.com/v1/models",
    "Kilo": "https://api.kilo.ai/api/gateway/models",
    "Vercel AI Gateway": "https://ai-gateway.vercel.sh/v1/models",
}

# Erros conhecidos: trecho da mensagem -> causa provável e o que fazer.
DICAS = [
    (
        "To use free AI Gateway credit, add a credit card",
        "A Vercel só libera o crédito gratuito do AI Gateway com um cartão cadastrado no painel da Vercel "
        "(você faz isso; o crédito de US$ 5/mês continua gratuito). Enquanto isso, use outro provedor.",
    ),
    (
        "has been retired and is no longer available",
        "O provedor aposentou esse modelo, mas o catálogo do OpenCode ainda o lista. Escolha outro com /models.",
    ),
    (
        "configuration normalization diagnostic",
        "O OpenCode foi aberto sem o ./iniciar.sh (ou o comando `agente`): as variáveis OPENCODE_*_MODEL "
        "estavam vazias e os agentes ficaram sem o modelo da camada. Abra pelo ./iniciar.sh.",
    ),
    (
        "Account authentication is unavailable",
        "Instabilidade do serviço de contas do OpenCode Zen (503 do lado deles, não da sua chave). "
        "O plugin retry-429 espera até ~4 min; se continuar, troque com /models (ex.: cerebras/qwen-3.8-27b).",
    ),
    ("FreeUsageLimitError", "Cota gratuita do Zen esgotada. Troque de modelo com /models e volte mais tarde."),
    (
        "SignedOut",
        "Conta do OpenCode Console desconectada. Reconecte (`opencode` → /connect, ou confira a "
        "OPENCODE_API_KEY em ~/.config/agente-chaves/.env).",
    ),
    ("Invalid credential", "Chave recusada. Rode ./scripts/verificar_chaves.sh e gere a chave de novo no provedor."),
    ("1113", "Z.AI sem saldo ou pacote de recursos: recarregue na conta da Z.AI."),
    ("Payment required", "Cerebras exige billing configurado, mesmo no plano gratuito (cloud.cerebras.ai)."),
    (
        "context length",
        "A conversa passou do contexto do modelo. Use /compact ou um modelo com mais contexto.",
    ),
    (
        "ECONNREFUSED",
        "Nada respondendo no endereço. Se for o Kaggle: python3 kaggle_llm.py status (o túnel muda a cada up).",
    ),
    ("trycloudflare", "Túnel do Kaggle: confira com python3 kaggle_llm.py status; a URL muda a cada up."),
    (
        re.compile(r"(?<![\w.])429(?![\w.])"),
        "Limite por minuto do provedor. O retry-429 espera e tenta de novo; veja /uso para o limite restante.",
    ),
]

# Valores inteiros a trocar e, depois, valores que vêm depois de um prefixo (o prefixo fica).
# Cobre os formatos de .opencode/lib/segredos.ts (os testes usam os mesmos exemplos).
PADROES_SEGREDO = [
    re.compile(p)
    for p in (
        r"\bsk-[A-Za-z0-9_-]{16,}",
        r"\bnvapi-[A-Za-z0-9_-]{16,}",
        r"\bgsk_[A-Za-z0-9]{16,}",
        r"\bcsk-[A-Za-z0-9]{16,}",
        r"\boc_sk[A-Za-z0-9_-]{8,}",
        r"\bkgl[a-z]*_[A-Za-z0-9]{16,}",
        r"\bAIza[0-9A-Za-z_-]{30,}",
        r"\bAQ\.Ab[0-9A-Za-z_-]{16,}",
        r"\bgh[pousr]_[A-Za-z0-9]{20,}",
        r"\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]*",
        r"\bAKIA[0-9A-Z]{16}\b",
        r"\bgithub_pat_[A-Za-z0-9_]{20,}",
        r"\bxox[abprs]-[A-Za-z0-9-]{10,}",
        r"-----BEGIN [A-Z ]*PRIVATE KEY-----[\s\S]*?(?:-----END [A-Z ]*PRIVATE KEY-----|$)",
    )
]
PREFIXOS_SEGREDO = [
    re.compile(p)
    for p in (
        r"(?i)(bearer )[A-Za-z0-9._~+/=-]{8,}",
        r"(?i)([?&](?:key|token|api_key|apikey)=)[^&\s\"']+",
        r"(?i)((?:api[_-]?key|token|secret|password|passwd|senha)[\"']?\s*[:=]\s*[\"']?)[^\s\"',}]{8,}",
        r"(://[^/\s:@]+:)[^/\s@]+(?=@)",  # usuário:senha@host em URL: troca só a senha
    )
]


def redigir(texto: str, home: str | None = None) -> str:
    """Troca chaves, tokens e a pasta pessoal por marcadores."""
    for p in PADROES_SEGREDO:
        texto = p.sub("[REDIGIDO]", texto)
    for p in PREFIXOS_SEGREDO:
        texto = p.sub(r"\1[REDIGIDO]", texto)
    home = home if home is not None else str(Path.home())
    return texto.replace(home, "~") if home else texto


_CAMPO = re.compile(r'([\w.]+)=("(?:[^"\\]|\\.)*"|\S*)')


def ler_logfmt(linha: str) -> dict:
    campos = {}
    for chave, valor in _CAMPO.findall(linha):
        if valor.startswith('"'):
            valor = valor[1:-1].replace('\\"', '"').replace("\\n", "\n")
        campos[chave] = valor
    return campos if "timestamp" in campos else {}


def _quando(ts: str) -> datetime | None:
    try:
        return datetime.fromisoformat(ts.replace("Z", "+00:00"))
    except ValueError:
        return None


def entradas_relevantes(linhas, desde: datetime) -> list[dict]:
    """Linhas WARN/ERROR do log do OpenCode a partir de `desde`."""
    out = []
    for linha in linhas:
        if "level=WARN" not in linha and "level=ERROR" not in linha:
            continue
        e = ler_logfmt(linha)
        quando = _quando(e.get("timestamp", ""))
        if e and quando and quando >= desde:
            out.append(e)
    return out


def _causa_curta(e: dict) -> str:
    causa = (e.get("cause") or "").strip().splitlines()
    return causa[0][:200] if causa else ""


def agrupar(entradas: list[dict]) -> list[dict]:
    """Agrupa por nível, mensagem e primeira linha da causa; mais frequentes primeiro."""
    grupos: dict[tuple, dict] = {}
    for e in entradas:
        chave = (e.get("level"), e.get("message", ""), _causa_curta(e))
        g = grupos.setdefault(chave, {"n": 0, "nivel": chave[0], "mensagem": chave[1], "causa": chave[2]})
        g["n"] += 1
        g["ultimo"] = max(g.get("ultimo", ""), e["timestamp"])
    return sorted(grupos.values(), key=lambda g: (-g["n"], g["ultimo"]))


def entradas_da_sessao(linhas, sessao: str) -> list[dict]:
    """Erros e avisos dos processos (run=) do OpenCode que tocaram na sessão."""
    linhas = list(linhas)
    runs = {ler_logfmt(linha).get("run") for linha in linhas if sessao in linha}
    runs.discard(None)
    epoca = datetime(1970, 1, 1, tzinfo=timezone.utc)
    return [e for e in entradas_relevantes(linhas, epoca) if e.get("run") in runs]


def dica(texto: str) -> str | None:
    for trecho, explicacao in DICAS:
        if trecho.search(texto) if isinstance(trecho, re.Pattern) else trecho in texto:
            return explicacao
    return None


def situacao(status: int | None) -> str:
    if status is None:
        return "sem resposta"
    if status == 429:
        return "limitando (429)"
    if status >= 500:
        return f"fora do ar ({status})"
    return "no ar"


def ler_uso(arquivo: Path) -> list[dict]:
    try:
        texto = arquivo.read_text(encoding="utf-8")
    except OSError:
        return []
    out = []
    for linha in texto.splitlines():
        try:
            r = json.loads(linha)
        except ValueError:
            continue
        if isinstance(r, dict) and isinstance(r.get("t"), (int, float)) and r.get("tipo"):
            out.append(r)
    return out


def resumo_uso(registros: list[dict], desde_ms: float, sessao: str | None = None) -> list[str]:
    """Uma linha por provedor: requisições, erros, retries e as mensagens de erro mais comuns."""
    por = collections.defaultdict(lambda: {"req": 0, "erros": 0, "retries": 0, "msgs": collections.Counter()})
    for r in registros:
        if r["tipo"] not in ("requisicao", "retry") or r["t"] < desde_ms or (sessao and r.get("sessao") != sessao):
            continue
        p = por[r.get("provedor") or "?"]
        status = r.get("status") or 0
        if r["tipo"] == "requisicao":
            p["req"] += 1
            p["erros"] += status >= 400
        elif r["tipo"] == "retry":
            p["retries"] += 1
            p["msgs"][f"{status or '?'}: {r.get('mensagem') or r.get('erro') or 'sem mensagem'}"] += 1
    linhas = []
    for prov, p in sorted(por.items(), key=lambda kv: (-kv[1]["erros"], -kv[1]["req"], kv[0])):
        msgs = "; ".join(f"{n}× {m}" for m, n in p["msgs"].most_common(3))
        linhas.append(
            f"{prov}: {p['req']} requisições, {p['erros']} com erro, {p['retries']} nova(s) tentativa(s)"
            + (f" — {msgs}" if msgs else "")
        )
    return linhas


# ---------------------------------------------------------------- coleta (efeitos colaterais)


def _rodar(cmd: list[str], **kw) -> str:
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=30, **kw)
        return (r.stdout + r.stderr).strip("\n")
    except (OSError, subprocess.SubprocessError) as e:
        return f"(falhou: {e})"


def _status_http(url: str) -> int | None:
    req = urllib.request.Request(url, headers={"User-Agent": "agente-opensource-diagnostico"})
    try:
        with urllib.request.urlopen(req, timeout=10) as r:  # noqa: S310 (URLs fixas acima)
            return r.status
    except urllib.error.HTTPError as e:
        return e.code
    except (urllib.error.URLError, TimeoutError, OSError):
        return None


def _hora_local(ts: str) -> str:
    q = _quando(ts)
    return q.astimezone().strftime("%d/%m %H:%M:%S") if q else ts


def relatorio(horas: float, sessao: str | None, com_rede: bool) -> str:
    agora = datetime.now(timezone.utc)
    desde = agora - timedelta(hours=horas)
    out = [f"# Diagnóstico do agente-opensource ({agora.astimezone():%d/%m/%Y %H:%M})", ""]

    out += ["## Ambiente", "```"]
    out.append(f"SO: {platform.system()} {platform.release()} | Python {platform.python_version()}")
    out.append(f"OpenCode: {_rodar(['opencode', '--version'])} | Node: {_rodar(['node', '--version'])}")
    out += ["```", "", "## Modelos escolhidos pelo iniciar.sh", "```"]
    out.append(_rodar([str(ROOT / "iniciar.sh")], cwd=ROOT, env={**os.environ, "AGENTE_SO_MOSTRAR": "1"}))
    out += ["```", "", "## Chaves (só os nomes)", "```", _rodar([str(ROOT / "scripts" / "verificar_chaves.sh")]), "```"]

    if com_rede:
        out += ["", "## Provedores agora (sem enviar chave)"]
        with cf.ThreadPoolExecutor(len(PROVEDORES)) as ex:
            status = dict(zip(PROVEDORES, ex.map(_status_http, PROVEDORES.values()), strict=True))
        out += [f"- {nome}: {situacao(s)} ({s if s is not None else '—'})" for nome, s in status.items()]

    linhas = LOG_OPENCODE.read_text(encoding="utf-8", errors="replace").splitlines() if LOG_OPENCODE.exists() else []
    if sessao:
        entradas = entradas_da_sessao(linhas, sessao)
        out += ["", f"## Erros e avisos do OpenCode na sessão {sessao}"]
    else:
        entradas = entradas_relevantes(linhas, desde)
        out += ["", f"## Erros e avisos do OpenCode nas últimas {horas:g} h"]
    if not LOG_OPENCODE.exists():
        out.append(f"(log não encontrado em {LOG_OPENCODE})")
    grupos = agrupar(entradas)
    dicas = {}
    for g in grupos[:15]:
        causa = f" — {g['causa']}" if g["causa"] else ""
        out.append(f"- {g['n']}× {g['nivel']} {g['mensagem']}{causa} (última: {_hora_local(g['ultimo'])})")
        texto = f"{g['mensagem']} {g['causa']}"
        if (d := dica(texto)) is not None:
            dicas[d] = None
    if (
        sessao
        and not any(sessao in linha for linha in linhas)
        and not any(r.get("sessao") == sessao for r in ler_uso(USO))
    ):
        out.append(
            f"Nenhum registro da sessão {sessao} no log do OpenCode nem no plugin uso. Confira o id em "
            "`opencode session list` (o log guarda só os dias recentes)."
        )
    elif not grupos and LOG_OPENCODE.exists():
        out.append("Nenhum erro ou aviso.")

    registros = ler_uso(USO)
    titulo = f"na sessão {sessao}" if sessao else f"nas últimas {horas:g} h"
    out += ["", f"## Uso registrado pelo plugin `uso` {titulo}"]
    resumo = resumo_uso(registros, 0 if sessao else desde.timestamp() * 1000, sessao)
    out += [f"- {linha}" for linha in resumo] or ["Nenhum registro (o plugin grava a partir da primeira sessão)."]
    for linha in resumo:
        if (d := dica(linha)) is not None:
            dicas[d] = None

    out += ["", "## Causas prováveis"]
    out += [f"- {d}" for d in dicas] or ["Nenhum erro conhecido encontrado. Veja docs/provedores.md."]
    return redigir("\n".join(out))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--horas", type=float, default=24, help="janela dos erros e do uso (padrão 24)")
    ap.add_argument("--sessao", help="id da sessão para ver só o que a envolve (liste com: opencode session list)")
    ap.add_argument("--sem-rede", action="store_true", help="não testa os provedores pela internet")
    a = ap.parse_args(argv)
    if a.sessao and not re.fullmatch(r"ses_[A-Za-z0-9]+", a.sessao):
        ap.error(
            f"id de sessão inválido: {a.sessao!r}. Troque pelo id real, que começa com ses_ e só tem letras e "
            "números. Para ver os ids, rode na pasta do projeto: opencode session list"
        )
    print(relatorio(max(a.horas, 0.1), a.sessao, not a.sem_rede))
    return 0


if __name__ == "__main__":
    sys.exit(main())
