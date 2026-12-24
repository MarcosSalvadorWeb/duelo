"""Transforma um mapa desenhado em texto num mapa de DOOM (arquivo WAD).

    #  parede      .  chão      1 e 2  onde cada jogador nasce

Cada casa vira um quadrado de 128 unidades. A arma da rodada é colocada embaixo dos
dois jogadores, então os dois nascem com a mesma.
"""

import struct
from pathlib import Path

LADO = 128
ARMAS = {  # nome: (número da arma no DOOM, número da munição, tecla da arma)
    "escopeta": (2001, 2049, 3),
    "escopeta dupla": (82, 2049, 3),
    "metralhadora": (2002, 2048, 4),
    "lança-foguetes": (2003, 2046, 5),
    "plasma": (2004, 17, 6),
}


class MapaInvalido(ValueError):
    pass


def ler(texto: str) -> list[str]:
    linhas = [l for l in texto.strip().splitlines() if l.strip()]
    if len({len(l) for l in linhas}) != 1:
        raise MapaInvalido("Todas as linhas precisam ter o mesmo tamanho.")
    tudo = "".join(linhas)
    if set(tudo) - set("#.12"):
        raise MapaInvalido("Use só # . 1 e 2.")
    if tudo.count("1") != 1 or tudo.count("2") != 1:
        raise MapaInvalido("O mapa precisa de um 1 e um 2.")
    if set(linhas[0] + linhas[-1] + "".join(l[0] + l[-1] for l in linhas)) != {"#"}:
        raise MapaInvalido("A borda precisa ser toda de parede.")
    if not _ligados(linhas):
        raise MapaInvalido("Não há caminho entre o 1 e o 2.")
    return linhas


def _achar(linhas, letra) -> tuple[int, int]:
    return next((x, y) for y, l in enumerate(linhas) for x, c in enumerate(l) if c == letra)


def _ligados(linhas) -> bool:
    fila, vistos = [_achar(linhas, "1")], set()
    while fila:
        x, y = fila.pop()
        if (x, y) in vistos or linhas[y][x] == "#":
            continue
        vistos.add((x, y))
        fila += [(x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)]
    return _achar(linhas, "2") in vistos


def _textmap(linhas: list[str], arma: str) -> str:
    altura = len(linhas)
    vertices, partes, lados = {}, [], 0
    parede = lambda x, y: linhas[y][x] == "#"

    def vertice(x, y):
        return vertices.setdefault((x, y), len(vertices))

    linedefs = []
    for y, linha in enumerate(linhas):
        for x, c in enumerate(linha):
            if c == "#":
                continue
            e, d, topo, base = x, x + 1, altura - y, altura - y - 1
            # O chão fica sempre à direita de quem anda do primeiro ponto ao segundo.
            for vizinho, a, b in (((x, y - 1), (e, topo), (d, topo)), ((x + 1, y), (d, topo), (d, base)),
                                  ((x, y + 1), (d, base), (e, base)), ((x - 1, y), (e, base), (e, topo))):
                if parede(*vizinho):
                    linedefs.append((vertice(*a), vertice(*b)))
    partes.append('namespace="zdoom";')
    partes += [f"vertex{{x={x * LADO}.0;y={y * LADO}.0;}}" for x, y in vertices]
    for a, b in linedefs:
        partes.append(f"linedef{{v1={a};v2={b};sidefront={lados};blocking=true;}}")
        partes.append('sidedef{sector=0;texturemiddle="STARTAN3";}')
        lados += 1
    partes.append('sector{heightfloor=0;heightceiling=128;texturefloor="FLOOR0_1";textureceiling="CEIL1_1";lightlevel=208;}')

    (x1, y1), (x2, y2) = _achar(linhas, "1"), _achar(linhas, "2")
    numero_arma, municao, _ = ARMAS[arma]
    for (x, y), tipo, (ox, oy) in (((x1, y1), 1, (x2, y2)), ((x2, y2), 2, (x1, y1))):
        cx, cy = x * LADO + LADO // 2, (altura - y - 1) * LADO + LADO // 2
        angulo = 0 if abs(ox - x) >= abs(oy - y) and ox > x else 180 if abs(ox - x) >= abs(oy - y) else 270 if oy > y else 90
        for coisa in (tipo, 11, numero_arma, municao):
            partes.append(f"thing{{x={cx}.0;y={cy}.0;angle={angulo};type={coisa};" + "".join(f"skill{i}=true;" for i in range(1, 6))
                          + "single=true;dm=true;coop=true;}")
    return "\n".join(partes)


def gravar(linhas: list[str], arma: str, destino: Path) -> Path:
    """Escreve o WAD. O motor calcula o resto ao abrir."""
    blocos = [(b"MAP01", b""), (b"TEXTMAP", _textmap(linhas, arma).encode()), (b"ENDMAP", b"")]
    dados, indice = b"", b""
    for nome, conteudo in blocos:
        indice += struct.pack("<ii8s", 12 + len(dados), len(conteudo), nome)
        dados += conteudo
    destino.write_bytes(struct.pack("<4sii", b"PWAD", len(blocos), 12 + len(dados)) + dados + indice)
    return destino
