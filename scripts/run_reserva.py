#!/usr/bin/env python3
"""`agente run` com modelos de reserva: quando o modelo acaba a cota (ou o provedor cai), continua a
MESMA sessão com o próximo modelo, em vez de parar com o erro.

O ./iniciar.sh chama este script no lugar de `opencode run` quando há reservas (AGENTE_RESERVAS, uma
lista separada por espaços montada com as chaves que você tem; AGENTE_SEM_RESERVA=1 desliga). Ele roda
`opencode run --format json`, mostra o texto da resposta na saída padrão e as ferramentas usadas na
saída de erro (com --format json, repassa os eventos como vieram) e, num erro de cota, limite (429),
chave recusada ou servidor fora (5xx), roda `opencode run --session <a mesma> --model <reserva>`
pedindo para continuar de onde parou. O que já foi feito (arquivos, histórico) continua lá.

A troca dentro da interface (TUI) continua manual, com /models: o OpenCode 2 não deixa um plugin
trocar de provedor no meio da sessão.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys

CONTINUAR = (
    "O modelo anterior parou por limite de uso do provedor. Continue a tarefa de onde parou, "
    "sem refazer o que já foi feito; confira o estado dos arquivos antes de seguir."
)
# Opções do `opencode run` que recebem um valor.
COM_VALOR = {
    "-s",
    "--session",
    "-m",
    "--model",
    "--agent",
    "--format",
    "-f",
    "--file",
    "--title",
    "--log-level",
    "--server",
}
# Opções que a continuação repete (as outras valem só para o primeiro pedido ou para criar a sessão).
REPETIR = {"--agent", "--auto", "--thinking", "--log-level", "--server"}


def separar(args: list[str]) -> dict:
    """Lê as opções do `opencode run` que importam aqui; o resto segue como veio."""
    info = {"modelo": None, "formato": "default", "repetir": [], "worktree": False, "servidor": False}
    i = 0
    while i < len(args):
        a = args[i]
        nome, _, valor_junto = a.partition("=") if a.startswith("--") else (a, "", "")
        if nome in COM_VALOR:
            valor = valor_junto or (args[i + 1] if i + 1 < len(args) else "")
            if nome in ("-m", "--model"):
                info["modelo"] = valor
            elif nome == "--format":
                info["formato"] = valor
            elif nome == "--server":
                info["servidor"] = True
            if nome in REPETIR:
                info["repetir"] += [nome, valor]
            i += 1 if valor_junto else 2
            continue
        if nome in ("-w", "--worktree"):
            info["worktree"] = True
        elif nome in REPETIR:
            info["repetir"].append(nome)
        i += 1
    return info


def trocavel(erro: dict) -> str | None:
    """Motivo para tentar outro modelo, ou None quando trocar não resolve (pedido inválido, resumo...)."""
    tipo = str(erro.get("type") or "")
    status = erro.get("status")
    texto = f"{tipo} {erro.get('message') or ''}".lower()
    if "free-limit" in tipo or "freeusagelimit" in texto or "quota" in texto or "usage limit" in texto:
        return "cota esgotada"
    if status == 429 or "rate" in tipo:
        return "limite de uso (429)"
    if status in (401, 403) or "auth" in tipo:
        return "chave recusada"
    if isinstance(status, int) and status >= 500:
        return f"provedor fora do ar ({status})"
    if tipo.startswith("provider.") and ("timeout" in tipo or "unavailable" in tipo or "connect" in tipo):
        return "provedor fora do ar"
    return None


def proximas(reservas: list[str], usados: list[str]) -> list[str]:
    """As reservas ainda não usadas, na ordem, sem repetir."""
    vistas: list[str] = []
    for m in reservas:
        if m and m not in usados and m not in vistas:
            vistas.append(m)
    return vistas


def resumo_da_ferramenta(parte: dict) -> str:
    entrada = (parte.get("state") or {}).get("input") or {}
    detalhe = entrada.get("path") or entrada.get("filePath") or entrada.get("command") or entrada.get("pattern") or ""
    return f"· {parte.get('tool', '?')} {str(detalhe)[:100]}".rstrip()


def rodar(comando: list[str], formato: str) -> tuple[int, str | None, dict | None]:
    """Roda um `opencode run --format json` mostrando a saída; devolve (código, sessão, último erro)."""
    sessao, erro = None, None
    with subprocess.Popen(comando, stdout=subprocess.PIPE, text=True, bufsize=1) as proc:
        for linha in proc.stdout:
            if formato == "json":
                sys.stdout.write(linha)
                sys.stdout.flush()
            try:
                evento = json.loads(linha) if linha.startswith("{") else None
            except json.JSONDecodeError:
                evento = None
            if not evento:
                if formato != "json":
                    sys.stdout.write(linha)
                continue
            sessao = evento.get("sessionID") or sessao
            tipo = evento.get("type")
            if tipo == "error":
                erro = evento.get("error") or {}
            if formato == "json":
                continue
            parte = evento.get("part") or {}
            if tipo == "text" and parte.get("text"):
                print(parte["text"], flush=True)
            elif tipo == "tool_use":
                print(resumo_da_ferramenta(parte), file=sys.stderr, flush=True)
            elif tipo == "error":
                print(f"Erro: {erro.get('message') or erro.get('type')}", file=sys.stderr, flush=True)
    return proc.returncode, sessao, erro


def main(args: list[str]) -> int:
    info = separar(args)
    reservas = os.environ.get("AGENTE_RESERVAS", "").split()
    atual = info["modelo"] or os.environ.get("OPENCODE_MODEL", "")
    formato = info["formato"] if info["formato"] in ("default", "json") else "default"
    base = ["opencode", "run"] + ([] if info["servidor"] else ["--standalone"])
    primeiro = base + ["--format", "json"] + _sem_opcao(args, "--format")
    if info["worktree"]:  # a sessão nasce noutra pasta; continuar daqui não a acharia
        reservas = []

    codigo, sessao, erro = rodar(primeiro, formato)
    usados = [atual]
    while codigo != 0 and erro is not None:
        motivo = trocavel(erro)
        candidatas = proximas(reservas, usados)
        if not motivo or not candidatas:
            break
        proximo = candidatas[0]
        usados.append(proximo)
        print(f"[reserva] {motivo} em {usados[-2] or 'o modelo atual'}; seguindo com {proximo}", file=sys.stderr)
        if sessao:
            comando = base + ["--format", "json", "--session", sessao, "--model", proximo, *info["repetir"], CONTINUAR]
        else:  # caiu antes de criar a sessão: recomeça o pedido original no outro modelo
            comando = base + ["--format", "json", *_sem_opcao(_sem_opcao(args, "--format"), "--model", "-m")]
            comando += ["--model", proximo]
        codigo, sessao_nova, erro = rodar(comando, formato)
        sessao = sessao_nova or sessao
    return codigo


def _sem_opcao(args: list[str], *nomes: str) -> list[str]:
    """Os argumentos sem as opções `nomes` (e o valor delas)."""
    saida, i = [], 0
    while i < len(args):
        a = args[i]
        if a in nomes:
            i += 2
            continue
        if any(a.startswith(f"{n}=") for n in nomes if n.startswith("--")):
            i += 1
            continue
        saida.append(a)
        i += 1
    return saida


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
