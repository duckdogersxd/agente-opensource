#!/usr/bin/env python3
"""Acompanha ao vivo o que o agente está fazendo com o contexto e com os limites dos provedores.

Rode num segundo terminal enquanto usa o OpenCode. A cada passo do agente mostra o modelo, o
tamanho do contexto em relação ao limite do modelo e quanto veio do cache, e marca os momentos
importantes:

  RESUMO           o modelo de compactação começou a resumir a conversa, ou o resumo entrou
                   (o contexto cai de, por exemplo, 150k para 17k)
  AVISO            o contexto passou de ~60% do limite: o resumo vai entrar em breve
  TROCA DE MODELO  a sessão passou a usar outro modelo (/models): o cache recomeça do zero
  ALERTA           passo grande quase sem cache (o provedor descartou o cache): passo caro
  RETRY / ERRO     o provedor recusou (429, 503...) e o motivo, ou o resumo falhou
  LIMITE           restam menos de 10% das requisições do período no provedor
  ORÇAMENTO        os tokens do dia de um provedor passaram de 80% ou de 100% do AGENTE_ORCAMENTO

Lê o registro do plugin `uso` (~/.local/state/agente-opensource/uso.jsonl). Não mostra prompts
nem respostas, porque o registro não os guarda.

Uso:
  python3 scripts/acompanhar.py                      # ao vivo (mostra os últimos 30 min antes)
  python3 scripts/acompanhar.py --sessao ses_d852... # só uma sessão (ids: opencode session list)
  python3 scripts/acompanhar.py --historico --minutos 120   # linha do tempo e sai
"""

import argparse
import json
import os
import re
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ESTADO = Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local" / "state")
USO = Path(os.environ.get("AGENTE_USO_ARQUIVO") or ESTADO / "agente-opensource" / "uso.jsonl")

CONTEXTO_MINIMO_ALERTA = 20_000  # abaixo disso, cache baixo não pesa
CACHE_BAIXO = 0.20
QUEDA_DE_RESUMO = 0.5  # contexto caiu para menos da metade no mesmo modelo: o resumo entrou
FOLGA_AVISO = 0.15  # avisa quando faltar isso para o gatilho do resumo
LIMITE_REQUISICOES_BAIXO = 0.10


CHAVES = Path(os.environ.get("AGENTE_CHAVES_DIR") or Path.home() / ".config" / "agente-chaves") / ".env"


def ler_orcamento(texto: str | None) -> dict[str, int]:
    """ "opencode=5M, cerebras=200k" -> {"opencode": 5_000_000, "cerebras": 200_000} (igual ao plugin uso)."""
    orcamento = {}
    for item in (texto or "").split(","):
        m = re.fullmatch(r"\s*([\w.-]+)\s*=\s*(\d+(?:\.\d+)?)\s*([kKmM]?)\s*", item)
        if m and float(m.group(2)) > 0:
            orcamento[m.group(1)] = round(float(m.group(2)) * {"k": 1e3, "m": 1e6}.get(m.group(3).lower(), 1))
    return orcamento


def orcamento_configurado(chaves: Path = CHAVES) -> dict[str, int]:
    """AGENTE_ORCAMENTO do ambiente ou, senão, só essa linha do .env das chaves (as chaves não são lidas)."""
    if os.environ.get("AGENTE_ORCAMENTO"):
        return ler_orcamento(os.environ["AGENTE_ORCAMENTO"])
    try:
        for linha in chaves.read_text(encoding="utf-8").splitlines():
            if linha.startswith("AGENTE_ORCAMENTO="):
                return ler_orcamento(linha.split("=", 1)[1].strip().strip("\"'"))
    except OSError:
        pass
    return {}


def gatilho_do_config(caminho: Path = ROOT / "opencode.jsonc") -> float:
    """Fração do contexto em que o resumo entra: 1 - compaction.buffer (padrão 25%)."""
    try:
        m = re.search(r'"buffer"\s*:\s*"(\d+(?:\.\d+)?)%"', caminho.read_text(encoding="utf-8"))
    except OSError:
        m = None
    return 1 - float(m.group(1)) / 100 if m else 0.75


def k(n: float) -> str:
    return f"{round(n / 1000)}k" if n >= 1000 else str(int(n))


def _hora(t_ms: float) -> str:
    return datetime.fromtimestamp(t_ms / 1000).strftime("%H:%M:%S")


def _sessao_curta(s: str | None) -> str:
    s = s or "?"
    return s if len(s) <= 12 else f"ses_…{s[-6:]}"


class Narrador:
    """Transforma registros do uso.jsonl em linhas legíveis, guardando o estado de cada sessão."""

    def __init__(self, sessao: str | None = None, gatilho: float = 0.75, orcamento: dict[str, int] | None = None):
        self.sessao = sessao
        self.gatilho = gatilho
        self.estado: dict[str, dict] = {}
        self.orcamento = orcamento or {}
        self.usado: dict[tuple[str, str], int] = {}  # (dia, provedor) -> tokens
        self.avisado: set[tuple[str, str, int]] = set()

    def _orcamento(self, r: dict) -> list[str]:
        """O orçamento é do dia inteiro, em todas as sessões: conta antes do filtro de sessão."""
        provedor = r.get("provedor")
        if r.get("tipo") != "passo" or provedor not in self.orcamento:
            return []
        dia = datetime.fromtimestamp(r["t"] / 1000).strftime("%Y-%m-%d")
        chave = (dia, provedor)
        self.usado[chave] = self.usado.get(chave, 0) + sum(r.get(c) or 0 for c in ("entrada", "cacheLido", "saida"))
        limite = self.orcamento[provedor]
        pct = 100 * self.usado[chave] / limite
        for nivel in (100, 80):
            if pct >= nivel and (dia, provedor, nivel) not in self.avisado:
                self.avisado.update((dia, provedor, n) for n in (80, 100) if n <= nivel)
                estado = "excedido" if nivel == 100 else "perto do fim"
                return [
                    f"{_hora(r['t'])} ORÇAMENTO {provedor}: {k(self.usado[chave])} de {k(limite)} tokens hoje "
                    f"({round(pct)}%): {estado}"
                ]
        return []

    def narrar(self, r: dict) -> list[str]:
        alerta = self._orcamento(r)
        if self.sessao and r.get("sessao") != self.sessao:
            return alerta
        return self._narrar(r) + alerta

    def _narrar(self, r: dict) -> list[str]:
        st = self.estado.setdefault(r.get("sessao") or "?", {})
        prefixo = f"{_hora(r['t'])} {_sessao_curta(r.get('sessao'))}"
        modelo = f"{r.get('provedor') or '?'}/{r.get('modelo') or '?'}"
        tipo = r.get("tipo")
        if tipo == "passo":
            return self._passo(r, st, prefixo, modelo)
        if tipo == "evento":
            nome = r.get("nome") or ""
            if nome.endswith(".delta"):
                return []  # pedaços do texto do resumo (versões antigas do plugin uso gravavam)
            st["resumo_recente"] = True
            if nome.endswith(".started"):
                st["resumo_inicio"] = r["t"]
            elif nome.endswith((".failed", ".interrupted")):
                inicio = st.pop("resumo_inicio", None)
                duracao = f" depois de {round((r['t'] - inicio) / 1000)} s" if inicio else ""
                return [
                    f"{prefixo} ERRO o resumo falhou ou foi interrompido{duracao} "
                    "(o contexto continua cheio; veja docs/contexto.md)"
                ]
            return [f"{prefixo} RESUMO evento do servidor: {nome}"]
        if tipo == "retry":
            motivo = r.get("mensagem") or r.get("erro") or "sem mensagem"
            nova = max(1, int(r.get("tentativa") or 2) - 1)
            return [f"{prefixo} RETRY {r.get('status') or '?'} em {modelo}: {motivo} (nova tentativa {nova})"]
        if tipo == "requisicao":
            return self._requisicao(r, prefixo, modelo)
        return []

    def _requisicao(self, r: dict, prefixo: str, modelo: str) -> list[str]:
        out = []
        status = r.get("status") or 0
        if r.get("tipoChamada") == "compaction" and status < 400:
            out.append(f"{prefixo} RESUMO começou ({modelo})")
        elif status >= 400:
            out.append(f"{prefixo} ERRO {status} em {modelo} ({r.get('tipoChamada') or '?'})")
        lim = r.get("limites") or {}
        try:
            total = int(lim["x-ratelimit-limit-requests"])
            resta = int(lim["x-ratelimit-remaining-requests"])
        except (KeyError, ValueError):
            return out
        if total > 0 and resta / total < LIMITE_REQUISICOES_BAIXO:
            renova = lim.get("x-ratelimit-reset-requests")
            out.append(
                f"{prefixo} LIMITE {modelo}: restam {resta} de {total} requisições"
                + (f" (renova em {renova})" if renova else "")
            )
        return out

    def _passo(self, r: dict, st: dict, prefixo: str, modelo: str) -> list[str]:
        out = []
        contexto = (r.get("entrada") or 0) + (r.get("cacheLido") or 0)
        cache = r.get("cacheLido") or 0
        limite = r.get("limite")
        esperado_sem_cache = st.pop("resumo_recente", False)

        anterior = st.get("modelo")
        if anterior and anterior != modelo:
            extra = f"; limite agora {k(limite)}, resumo perto de {k(limite * self.gatilho)}" if limite else ""
            out.append(f"{prefixo} TROCA DE MODELO {anterior} → {modelo} (o cache recomeça{extra})")
            esperado_sem_cache = True
            st["avisou"] = False
        elif (
            anterior and st.get("contexto", 0) > CONTEXTO_MINIMO_ALERTA and contexto < st["contexto"] * QUEDA_DE_RESUMO
        ):
            out.append(f"{prefixo} RESUMO aplicado: {k(st['contexto'])} → {k(contexto)}")
            esperado_sem_cache = True
            st["avisou"] = False

        uso_limite = f"/{k(limite)} ({round(100 * contexto / limite)}%)" if limite else ""
        pct_cache = round(100 * cache / contexto) if contexto else 0
        out.append(
            f"{prefixo} passo {modelo} contexto {k(contexto)}{uso_limite} cache {pct_cache}% saída {r.get('saida') or 0}"
        )

        if contexto > CONTEXTO_MINIMO_ALERTA and contexto and cache / contexto < CACHE_BAIXO and not esperado_sem_cache:
            out.append(
                f"{prefixo} ALERTA cache {pct_cache}% com {k(contexto)} de contexto: passo caro "
                "(o provedor descartou o cache ou o começo da conversa mudou)"
            )
        if limite and not st.get("avisou") and contexto / limite >= self.gatilho - FOLGA_AVISO:
            st["avisou"] = True
            out.append(
                f"{prefixo} AVISO contexto em {round(100 * contexto / limite)}% do limite: o resumo entra perto de "
                f"{round(100 * self.gatilho)}% ({k(limite * self.gatilho)})"
            )
        st["modelo"], st["contexto"] = modelo, contexto
        return out


def _registro(linha: str) -> dict | None:
    try:
        r = json.loads(linha)
    except ValueError:
        return None
    return r if isinstance(r, dict) and isinstance(r.get("t"), (int, float)) and r.get("tipo") else None


class Seguidor:
    """Lê as linhas novas do arquivo, como `tail -f`, e reabre quando o plugin gira o arquivo."""

    def __init__(self, caminho: Path, do_inicio: bool = True):
        self.caminho = caminho
        self.inode = None
        self.posicao = 0
        if not do_inicio and caminho.exists():
            st = caminho.stat()
            self.inode, self.posicao = st.st_ino, st.st_size

    def novos(self) -> list[dict]:
        try:
            st = self.caminho.stat()
        except OSError:
            return []
        if st.st_ino != self.inode or st.st_size < self.posicao:
            self.inode, self.posicao = st.st_ino, 0
        with self.caminho.open("rb") as f:
            f.seek(self.posicao)
            dados = f.read()
        fim = dados.rfind(b"\n")
        if fim < 0:
            return []
        self.posicao += fim + 1
        linhas = dados[: fim + 1].decode("utf-8", errors="replace").splitlines()
        return [r for r in map(_registro, linhas) if r]


def historico(caminho: Path, desde_ms: float, narrador: Narrador) -> list[str]:
    """Passa todos os registros pelo narrador (para ele saber o estado) e devolve as linhas da janela."""
    out = []
    for r in Seguidor(caminho).novos():
        linhas = narrador.narrar(r)
        if r["t"] >= desde_ms:
            out += linhas
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--sessao", help="só esta sessão (ids: opencode session list)")
    ap.add_argument("--minutos", type=float, default=30, help="quanto do passado mostrar antes (padrão 30)")
    ap.add_argument("--historico", action="store_true", help="mostra a linha do tempo e sai, sem acompanhar")
    ap.add_argument("--arquivo", type=Path, default=USO, help=f"registro do plugin uso (padrão {USO})")
    a = ap.parse_args(argv)

    narrador = Narrador(sessao=a.sessao, gatilho=gatilho_do_config(), orcamento=orcamento_configurado())
    seguidor = Seguidor(a.arquivo, do_inicio=False)
    linhas = historico(a.arquivo, (time.time() - a.minutos * 60) * 1000, narrador)
    if not a.arquivo.exists():
        print(f"Ainda não há registro em {a.arquivo}: ele aparece na primeira sessão com o plugin uso.")
    print("\n".join(linhas) if linhas else f"(nada nos últimos {a.minutos:g} min)")
    if a.historico:
        return 0
    print(f"--- acompanhando {a.arquivo} (Ctrl+C para sair) ---", flush=True)
    try:
        while True:
            for r in seguidor.novos():
                for linha in narrador.narrar(r):
                    print(linha, flush=True)
            time.sleep(0.5)
    except KeyboardInterrupt:
        return 0


if __name__ == "__main__":
    sys.exit(main())
