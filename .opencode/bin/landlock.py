#!/usr/bin/env python3
"""Isolamento de arquivos pelo Landlock, para quando o bwrap não pode rodar (dentro de contêineres).

    landlock.py --testar                        sai 0 se o kernel aplica o Landlock aqui
    landlock.py --gravavel DIR ... --negado CAMINHO ... -- comando args...

O comando roda com o disco só para leitura, menos as pastas --gravavel, e sem acesso nenhum aos
caminhos --negado (pastas de credenciais). Quem barra é o kernel; o limite vale para os filhos do
comando também e não pode ser desfeito por eles. O Landlock também impede o comando de ler o
ambiente de processos de fora (/proc/<pid>/environ do OpenCode, onde estão as chaves).

Diferenças para o bwrap: não esconde a rede (por isso o modo privado continua exigindo o bwrap) e
os arquivos novos criados depois, numa pasta que contém uma credencial (a sua pasta pessoal),
ficam fora da leitura até a próxima vez que o comando rodar.

Feito só com a biblioteca padrão: chamadas de sistema pelo ctypes. Sem o Landlock, sai com 126
em vez de rodar o comando sem isolamento.
"""

from __future__ import annotations

import ctypes
import os
import platform
import sys

# Números das chamadas na tabela genérica (x86_64, aarch64, riscv64 e outras usam os mesmos).
SYS_CREATE_RULESET, SYS_ADD_RULE, SYS_RESTRICT_SELF = 444, 445, 446
CREATE_RULESET_VERSION = 1
RULE_PATH_BENEATH = 1
PR_SET_NO_NEW_PRIVS = 38

EXECUTE, WRITE_FILE, READ_FILE, READ_DIR = 1 << 0, 1 << 1, 1 << 2, 1 << 3
REMOVE_DIR, REMOVE_FILE, MAKE_CHAR, MAKE_DIR = 1 << 4, 1 << 5, 1 << 6, 1 << 7
MAKE_REG, MAKE_SOCK, MAKE_FIFO, MAKE_BLOCK, MAKE_SYM = 1 << 8, 1 << 9, 1 << 10, 1 << 11, 1 << 12
REFER, TRUNCATE, IOCTL_DEV = 1 << 13, 1 << 14, 1 << 15  # ABI 2, 3 e 5

LEITURA = EXECUTE | READ_FILE | READ_DIR
SO_ARQUIVO = EXECUTE | WRITE_FILE | READ_FILE | TRUNCATE | IOCTL_DEV  # o que vale numa regra de arquivo


def acessos_da_abi(abi: int) -> int:
    """Todos os direitos de arquivo que o kernel com esta versão do Landlock sabe controlar."""
    tudo = (1 << 13) - 1
    if abi >= 2:
        tudo |= REFER
    if abi >= 3:
        tudo |= TRUNCATE
    if abi >= 5:
        tudo |= IOCTL_DEV
    return tudo


def dentro(caminho: str, raiz: str) -> bool:
    return caminho == raiz or caminho.startswith(raiz.rstrip("/") + "/")


def cobrir(raiz: str, negados: list[str]) -> list[str]:
    """Caminhos que, juntos, cobrem `raiz` inteira menos os `negados`.

    O Landlock só soma permissões (não dá para liberar / e negar ~/.ssh), então a leitura é
    liberada pasta por pasta ao redor de cada caminho negado. Links simbólicos ficam de fora: o
    kernel confere o destino, e o destino já está coberto ou é um negado.
    """
    perto = [n for n in negados if dentro(n, raiz)]
    if not perto:
        return [raiz]
    if raiz in perto:
        return []
    try:
        nomes = sorted(os.listdir(raiz))
    except OSError:
        return []
    caminhos: list[str] = []
    for nome in nomes:
        filho = os.path.join(raiz, nome)
        if os.path.islink(filho):
            continue
        caminhos += cobrir(filho, perto)
    return caminhos


class _Regra(ctypes.Structure):
    _pack_ = 1
    _fields_ = [("allowed_access", ctypes.c_uint64), ("parent_fd", ctypes.c_int32)]


def _libc():
    libc = ctypes.CDLL(None, use_errno=True)
    libc.syscall.restype = ctypes.c_long
    return libc


def versao_abi() -> int:
    """Versão do Landlock no kernel; 0 quando não existe ou está desligado."""
    if platform.system() != "Linux":
        return 0
    libc = _libc()
    abi = libc.syscall(SYS_CREATE_RULESET, None, ctypes.c_size_t(0), ctypes.c_uint32(CREATE_RULESET_VERSION))
    return abi if abi > 0 else 0


def _falhar(msg: str) -> None:
    print(f"landlock: {msg}; o comando não rodou sem isolamento", file=sys.stderr)
    raise SystemExit(126)


def restringir(gravaveis: list[str], negados: list[str]) -> None:
    """Aplica o limite neste processo (e nos que ele criar)."""
    abi = versao_abi()
    if abi < 1:
        _falhar("o kernel não oferece o Landlock")
    libc = _libc()
    controlados = acessos_da_abi(abi)
    atributo = ctypes.c_uint64(controlados)  # landlock_ruleset_attr: só o primeiro campo
    regras = libc.syscall(SYS_CREATE_RULESET, ctypes.byref(atributo), ctypes.c_size_t(8), ctypes.c_uint32(0))
    if regras < 0:
        _falhar(f"não criou as regras ({os.strerror(ctypes.get_errno())})")

    negados = [os.path.realpath(n) for n in negados if os.path.lexists(n)]

    def liberar(caminho: str, direitos: int) -> None:
        try:
            fd = os.open(caminho, os.O_PATH | os.O_CLOEXEC)
        except OSError:
            return  # sumiu entre a listagem e a regra
        try:
            if not os.path.isdir(caminho):
                direitos &= SO_ARQUIVO
            regra = _Regra(direitos & controlados, fd)
            if libc.syscall(SYS_ADD_RULE, regras, ctypes.c_uint32(RULE_PATH_BENEATH), ctypes.byref(regra), 0) < 0:
                _falhar(f"não liberou {caminho} ({os.strerror(ctypes.get_errno())})")
        finally:
            os.close(fd)

    for caminho in cobrir("/", negados):
        liberar(caminho, LEITURA)
    # Terminais, /dev/null e afins: leitura, escrita e ioctl, sem criar nada fora de /dev/shm.
    liberar("/dev", LEITURA | WRITE_FILE | TRUNCATE | IOCTL_DEV)
    for caminho in ["/dev/shm", *gravaveis]:  # noqa: S108 (a pasta é liberada, não usada aqui)
        real = os.path.realpath(caminho)
        if os.path.isdir(real):
            for parte in cobrir(real, negados):  # um projeto na pasta pessoal não libera o ~/.ssh
                liberar(parte, controlados)

    if libc.prctl(PR_SET_NO_NEW_PRIVS, 1, 0, 0, 0) != 0:
        _falhar("o prctl(NO_NEW_PRIVS) falhou")
    if libc.syscall(SYS_RESTRICT_SELF, regras, ctypes.c_uint32(0)) < 0:
        _falhar(f"o kernel recusou o limite ({os.strerror(ctypes.get_errno())})")
    os.close(regras)


def ler_argumentos(argv: list[str]) -> tuple[list[str], list[str], list[str]]:
    """--gravavel A B --negado C -- comando...  ->  (gravaveis, negados, comando)"""
    if "--" not in argv:
        raise SystemExit("uso: landlock.py [--gravavel DIR...] [--negado CAMINHO...] -- comando...")
    corte = argv.index("--")
    listas: dict[str, list[str]] = {"--gravavel": [], "--negado": []}
    atual = None
    for arg in argv[:corte]:
        if arg in listas:
            atual = listas[arg]
        elif atual is None:
            raise SystemExit(f"landlock.py: argumento inesperado: {arg}")
        else:
            atual.append(arg)
    return listas["--gravavel"], listas["--negado"], argv[corte + 1 :]


def main(argv: list[str]) -> int:
    if argv == ["--testar"]:
        if versao_abi() < 1:
            return 1
        pid = os.fork()
        if pid == 0:  # aplica num filho, para não prender este processo
            try:
                restringir([], [])
                os._exit(0)
            except BaseException:
                os._exit(1)
        _, status = os.waitpid(pid, 0)
        return 0 if os.WIFEXITED(status) and os.WEXITSTATUS(status) == 0 else 1
    gravaveis, negados, comando = ler_argumentos(argv)
    if not comando:
        raise SystemExit("landlock.py: falta o comando depois de --")
    restringir(gravaveis, negados)
    try:
        os.execvp(comando[0], comando)  # noqa: S606 (o comando vem do isolar, já aprovado)
    except OSError as erro:
        print(f"landlock: não executou {comando[0]}: {erro.strerror}", file=sys.stderr)
        return 127


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
