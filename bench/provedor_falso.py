#!/usr/bin/env python3
"""Provedor de modelo falso, compatível com a API da OpenAI, para testar o harness sem rede.

Responde com um roteiro fixo em vez de um modelo: no primeiro passo pede uma ferramenta (ler um
arquivo), depois responde CONCLUIDO; pedidos sem ferramentas (resumo da conversa, título) recebem
um texto de resumo. Serve para exercitar, no OpenCode de verdade, caminhos difíceis de provocar com
provedores reais:

  falhas_429=N        as N primeiras chamadas do agente recebem 429 (o plugin retry-429 espera)
  tokens_entrada=T    o primeiro passo declara T tokens de entrada (provoca a compactação quando
                      passa do corte do modelo falso)
  resumo_valido=False o resumo não segue o modelo de títulos que o OpenCode exige
  sem_cota="agente"   o modelo com esse nome responde "cota gratuita esgotada" (429 FreeUsageLimit),
                      como o Zen; outro modelo (falso/reserva) segue o roteiro: o agente run deve
                      continuar a sessão nele. `modelos` guarda os modelos pedidos, na ordem
  leituras=N          pede a mesma leitura N vezes seguidas, como um modelo em laço (o plugin
                      repeticao deve avisar); `ultimo_resultado` guarda o que o modelo recebeu e
                      `podadas`, quantas saídas chegaram cortadas pelo plugin poda no último pedido

Usado pelo bench/resiliencia.py. Só biblioteca padrão; escuta em 127.0.0.1.
"""

import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

RESPOSTA_FINAL = "CONCLUIDO"
MARCA_DA_PODA = "caracteres do meio cortados para economizar contexto"  # .opencode/plugins/poda
# O OpenCode (2.5.1 e 2.6.4) só aceita o resumo se ele tiver os títulos do modelo dele (## Objective...):
# senão pede de novo uma vez e depois falha com "did not match the required template".
RESUMO = """## Objective
- Ler o README.md e responder CONCLUIDO.
## Work State
### Completed
- (none)
### Active
- Ler o README.md
## Next Move
1. Responder CONCLUIDO.
"""


def _texto(mensagem: dict) -> str:
    conteudo = mensagem.get("content")
    if isinstance(conteudo, list):
        return " ".join(p.get("text", "") for p in conteudo if isinstance(p, dict))
    return conteudo or ""


def tipo_do_pedido(corpo: dict) -> str:
    """'resumo' (o OpenCode pede o resumo com o modelo dele, mesmo com ferramentas), 'texto' (título,
    sem ferramentas), 'resultado' (já recebeu o resultado de uma ferramenta) ou 'agente'."""
    mensagens = corpo.get("messages") or []
    if mensagens and "<template>" in _texto(mensagens[-1]):
        return "resumo"
    if not corpo.get("tools"):
        return "texto"
    ultima_do_usuario = max((i for i, m in enumerate(mensagens) if m.get("role") == "user"), default=-1)
    if any(m.get("role") == "tool" for m in mensagens[ultima_do_usuario + 1 :]):
        return "resultado"
    return "agente"


def ferramenta_de_leitura(corpo: dict) -> str | None:
    nomes = [t.get("function", {}).get("name") for t in corpo.get("tools") or []]
    return next((n for n in ("read", "Read") if n in nomes), None)


def eventos_sse(conteudo: str | None, chamada: dict | None, tokens_entrada: int, modelo: str) -> list[dict]:
    """Os pedaços de uma resposta em streaming no formato chat.completion.chunk."""
    base = {"id": "falso-1", "object": "chat.completion.chunk", "created": int(time.time()), "model": modelo}

    def pedaco(delta, fim=None, uso=None):
        p = {**base, "choices": [{"index": 0, "delta": delta, "finish_reason": fim}]}
        if uso is not None:
            p["choices"] = []
            p["usage"] = uso
        return p

    eventos = [pedaco({"role": "assistant", "content": ""})]
    if chamada:
        eventos.append(
            pedaco(
                {
                    "tool_calls": [
                        {
                            "index": 0,
                            "id": "chamada-1",
                            "type": "function",
                            "function": {"name": chamada["nome"], "arguments": json.dumps(chamada["argumentos"])},
                        }
                    ]
                }
            )
        )
        eventos.append(pedaco({}, "tool_calls"))
    else:
        eventos.append(pedaco({"content": conteudo or ""}))
        eventos.append(pedaco({}, "stop"))
    eventos.append(
        pedaco(None, uso={"prompt_tokens": tokens_entrada, "completion_tokens": 5, "total_tokens": tokens_entrada + 5})
    )
    return eventos


class Provedor:
    """Estado do roteiro, compartilhado entre as requisições."""

    def __init__(
        self,
        falhas_429: int = 0,
        tokens_entrada: int = 500,
        resumo_valido: bool = True,
        leituras: int = 1,
        sem_cota: str | None = None,
    ):
        self.falhas_429 = falhas_429
        self.sem_cota = sem_cota
        self.modelos: list[str] = []
        self.leituras = leituras
        self.ultimo_resultado = ""
        self.podadas = 0
        self.resumo_valido = resumo_valido
        self.tokens_entrada = tokens_entrada
        self.pedidos: list[dict] = []
        self.resumos = 0
        self.ferramentas = 0
        self.trava = threading.Lock()

    def responder(self, corpo: dict) -> tuple[int, dict, list[dict] | dict]:
        """(status, cabeçalhos extras, eventos SSE ou corpo JSON)."""
        tipo = tipo_do_pedido(corpo)
        modelo_pedido = str(corpo.get("model", ""))
        with self.trava:
            if tipo in ("agente", "resultado"):
                self.modelos.append(modelo_pedido)
                if self.sem_cota and modelo_pedido == self.sem_cota:
                    erro = {"error": {"message": "FreeUsageLimitError: Free usage limit reached", "code": 429}}
                    return 429, {}, erro
            self.pedidos.append({"tipo": tipo, "mensagens": len(corpo.get("messages") or []), "t": time.time()})
            if tipo in ("agente", "resultado") and self.falhas_429 > 0:
                self.falhas_429 -= 1
                erro = {"error": {"message": "Rate limit exceeded (provedor falso)", "type": "rate_limit", "code": 429}}
                return 429, {"retry-after": "1"}, erro
            if tipo == "resumo":
                self.resumos += 1
            if tipo == "resultado":
                resultados = [m for m in corpo.get("messages") or [] if m.get("role") == "tool"]
                self.ultimo_resultado = _texto(resultados[-1]) if resultados else ""
                self.podadas = sum(MARCA_DA_PODA in _texto(m) for m in resultados)
            # `leituras` leituras, nenhuma depois de um resumo: o roteiro sempre termina.
            em_laco = tipo == "resultado" and self.leituras > 1
            pedir_ferramenta = (tipo == "agente" or em_laco) and self.ferramentas < self.leituras and self.resumos == 0
            if pedir_ferramenta:
                self.ferramentas += 1
        modelo = corpo.get("model", "falso")
        if pedir_ferramenta and (nome := ferramenta_de_leitura(corpo)):
            chamada = {"nome": nome, "argumentos": {"path": "README.md"}}
            return 200, {}, eventos_sse(None, chamada, self.tokens_entrada, modelo)
        if tipo == "resumo":
            texto = RESUMO if self.resumo_valido else "Resumo livre, sem os títulos pedidos."
            return 200, {}, eventos_sse(texto, None, 300, modelo)
        if tipo == "texto":
            return 200, {}, eventos_sse("Título da sessão", None, 300, modelo)
        return 200, {}, eventos_sse(RESPOSTA_FINAL, None, 300, modelo)


def servidor(provedor: Provedor, porta: int = 0) -> ThreadingHTTPServer:
    class Tratador(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def do_GET(self):
            corpo = json.dumps({"object": "list", "data": [{"id": "agente", "object": "model"}]}).encode()
            self.send_response(200)
            self.send_header("content-type", "application/json")
            self.send_header("content-length", str(len(corpo)))
            self.end_headers()
            self.wfile.write(corpo)

        def do_POST(self):
            tamanho = int(self.headers.get("content-length") or 0)
            corpo = json.loads(self.rfile.read(tamanho) or b"{}")
            status, cabecalhos, resposta = provedor.responder(corpo)
            if isinstance(resposta, dict) or not corpo.get("stream"):
                if isinstance(resposta, list):  # sem streaming: junta os pedaços numa resposta só
                    resposta = _sem_streaming(resposta)
                dados = json.dumps(resposta).encode()
                self.send_response(status)
                for k, v in {"content-type": "application/json", **cabecalhos}.items():
                    self.send_header(k, v)
                self.send_header("content-length", str(len(dados)))
                self.end_headers()
                self.wfile.write(dados)
                return
            self.send_response(status)
            self.send_header("content-type", "text/event-stream")
            self.send_header("cache-control", "no-cache")
            self.end_headers()
            for evento in resposta:
                self.wfile.write(f"data: {json.dumps(evento)}\n\n".encode())
            self.wfile.write(b"data: [DONE]\n\n")

    return ThreadingHTTPServer(("127.0.0.1", porta), Tratador)


def _sem_streaming(eventos: list[dict]) -> dict:
    mensagem: dict = {"role": "assistant", "content": ""}
    fim, uso = "stop", {}
    for e in eventos:
        if e.get("usage"):
            uso = e["usage"]
        for c in e.get("choices") or []:
            d = c.get("delta") or {}
            mensagem["content"] += d.get("content") or ""
            if d.get("tool_calls"):
                mensagem["tool_calls"] = [{k: v for k, v in tc.items() if k != "index"} for tc in d["tool_calls"]]
            fim = c.get("finish_reason") or fim
    return {
        "id": "falso-1",
        "object": "chat.completion",
        "choices": [{"index": 0, "message": mensagem, "finish_reason": fim}],
        "usage": uso,
    }
