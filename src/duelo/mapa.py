"""Transforma um mapa desenhado em texto num mapa de verdade, e sabe andar nele.

Paredes:  # pedra   % prédio alto   = tijolo
Chão:     . terra (céu aberto)   , calçada (céu aberto)   i interior (com teto)
          A B  locais da bomba
Cobertura: c caixote baixo   C caixote alto   a b caixote com a letra do local   m n contêiner azul e vermelho
Coisas:   T atacante   D defensor   k kit   $ moeda   s escopeta   e submetralhadora   r relíquia

O começo do arquivo traz nome, céu e as zonas: `zona Nome x y`, em casas, com a
origem no canto de cima à esquerda. Cada casa livre pertence à zona mais próxima
andando. A IA aprende os seus caminhos em termos dessas zonas.
"""

import heapq
import struct
from dataclasses import dataclass, field
from functools import cached_property
from pathlib import Path

LADO = 96  # unidades por casa
PASTA = Path(__file__).parent / "mapas"
PAREDES, COBERTURA, COISAS = "#%=", "cCabmn", "TDk$ser"
CHAO = ".,iAB"
# altura do chão, teto, textura do chão, textura da lateral, escala da textura
ALTO = 640
PECAS = {
    ".": (0, ALTO, "AREIA", "PEDRA"), ",": (0, ALTO, "PISO", "PEDRA"), "i": (0, 136, "PISO", "REBOCO"),
    "A": (0, ALTO, "SITIO", "PEDRA"), "B": (0, ALTO, "SITIO", "PEDRA"),
    "#": (184, ALTO, "REBOCO", "PEDRA"), "%": (288, ALTO, "REBOCO", "REBOCO"), "=": (232, ALTO, "CONCRETO", "TIJOLO"),
    "c": (32, ALTO, "CAIXA", "CAIXA"), "C": (96, ALTO, "CAIXA", "CAIXA"),
    "a": (96, ALTO, "CAIXA", "CAIXAA"), "b": (96, ALTO, "CAIXA", "CAIXAB"),
    "m": (120, ALTO, "METALAZ", "METALAZ"), "n": (120, ALTO, "METALVE", "METALVE"),
}
TIDS = {"T": (1, 1), "D": (2, 1), "r": (10, 5), "s": (20, 4), "e": (24, 4), "$": (30, 10), "k": (40, 6)}


class MapaInvalido(ValueError):
    pass


@dataclass
class Mapa:
    nome: str
    linhas: list[str]
    zonas: list[tuple[str, int, int]]
    chave: str = "mapa"
    numero: int = 1
    luz: int = 208
    descricao: str = ""
    coisas: dict[str, list[tuple[int, int]]] = field(default_factory=dict)

    @property
    def largura(self) -> int:
        return len(self.linhas[0])

    @property
    def altura(self) -> int:
        return len(self.linhas)

    def livre(self, x: int, y: int) -> bool:
        return 0 <= x < self.largura and 0 <= y < self.altura and self.linhas[y][x] in CHAO

    def mundo(self, casa) -> tuple[int, int]:
        """Centro da casa, em unidades do jogo."""
        return casa[0] * LADO + LADO // 2, (self.altura - casa[1] - 1) * LADO + LADO // 2

    def casa(self, x: float, y: float) -> tuple[int, int]:
        """Casa onde está o ponto. Se for parede ou caixote, a livre mais próxima."""
        c = int(x // LADO), self.altura - 1 - int(y // LADO)
        if self.livre(*c):
            return c
        return min(self.livres, key=lambda l: (l[0] + .5 - x / LADO) ** 2 + (self.altura - l[1] - .5 - y / LADO) ** 2)

    @cached_property
    def livres(self) -> list[tuple[int, int]]:
        return [(x, y) for y in range(self.altura) for x in range(self.largura) if self.livre(x, y)]

    def vizinhas(self, c):
        x, y = c
        for dx, dy, custo in ((1, 0, 1), (-1, 0, 1), (0, 1, 1), (0, -1, 1), (1, 1, 1.42), (1, -1, 1.42), (-1, 1, 1.42), (-1, -1, 1.42)):
            if self.livre(x + dx, y + dy) and (custo == 1 or (self.livre(x + dx, y) and self.livre(x, y + dy))):
                yield (x + dx, y + dy), custo

    @cached_property
    def zona_da_casa(self) -> dict[tuple[int, int], int]:
        """Zona de cada casa: a semente mais próxima, andando."""
        dono, fila = {}, [(0.0, i, (x, y)) for i, (_, x, y) in enumerate(self.zonas)]
        heapq.heapify(fila)
        while fila:
            d, i, c = heapq.heappop(fila)
            if c in dono:
                continue
            dono[c] = i
            for v, custo in self.vizinhas(c):
                if v not in dono:
                    heapq.heappush(fila, (d + custo, i, v))
        return dono

    def zona(self, x: float, y: float) -> int:
        return self.zona_da_casa[self.casa(x, y)]

    @cached_property
    def ligacoes(self) -> list[set[int]]:
        """Zonas vizinhas de cada zona (inclui ela mesma)."""
        l = [{i} for i in range(len(self.zonas))]
        for c, i in self.zona_da_casa.items():
            for v, _ in self.vizinhas(c):
                l[i].add(self.zona_da_casa[v])
        return l

    def centro_da_zona(self, i: int) -> tuple[int, int]:
        return self.zonas[i][1], self.zonas[i][2]

    def sitio(self, letra: str) -> tuple[int, int]:
        """Casa central do local da bomba."""
        casas = [c for c in self.livres if self.linhas[c[1]][c[0]] == letra]
        mx, my = sum(c[0] for c in casas) / len(casas), sum(c[1] for c in casas) / len(casas)
        return min(casas, key=lambda c: (c[0] - mx) ** 2 + (c[1] - my) ** 2)

    def caminho(self, de, ate, pesos=None) -> list[tuple[int, int]]:
        """Menor caminho entre duas casas (A*). `pesos`: custo extra por zona a evitar."""
        pesos, fila, custo, veio = pesos or {}, [(0.0, de)], {de: 0.0}, {}
        while fila:
            _, c = heapq.heappop(fila)
            if c == ate:
                saida = [c]
                while c in veio:
                    c = veio[c]
                    saida.append(c)
                return saida[::-1]
            for v, passo in self.vizinhas(c):
                novo = custo[c] + passo * (1 + pesos.get(self.zona_da_casa[v], 0)) + .12 * self._aperto[v]
                if novo < custo.get(v, 1e9):
                    custo[v], veio[v] = novo, c
                    heapq.heappush(fila, (novo + max(abs(v[0] - ate[0]), abs(v[1] - ate[1])), v))
        return [de]

    @cached_property
    def _aperto(self) -> dict[tuple[int, int], int]:
        return {(x, y): sum(not self.livre(x + a, y + b) for a in (-1, 0, 1) for b in (-1, 0, 1)) for x, y in self.livres}

    def enxerga(self, a, b) -> bool:
        """Há linha livre entre duas casas? Caixote baixo não tampa."""
        n = max(abs(a[0] - b[0]), abs(a[1] - b[1])) * 3
        for i in range(1, n):
            x, y = a[0] + (b[0] - a[0]) * i / n, a[1] + (b[1] - a[1]) * i / n
            if self.linhas[round(y)][round(x)] in PAREDES + "Cabmn":
                return False
        return True

    def reta_livre(self, p, q, folga: int = 20) -> bool:
        """Dá para andar em linha reta entre dois pontos do jogo, com a largura do corpo?"""
        dx, dy = q[0] - p[0], q[1] - p[1]
        d = (dx * dx + dy * dy) ** .5
        if d < 1:
            return True
        px, py = -dy / d * folga, dx / d * folga
        n = int(d / 24) + 1
        for i in range(n + 1):
            x, y = p[0] + dx * i / n, p[1] + dy * i / n
            for s in (-1, 1):
                cx, cy = x + px * s, y + py * s
                if not self.livre(int(cx // LADO), self.altura - 1 - int(cy // LADO)):
                    return False
        return True

    @cached_property
    def visao(self) -> dict[tuple[int, int], frozenset]:
        """Casas visíveis a partir de cada casa."""
        v = {c: {c} for c in self.livres}
        for i, a in enumerate(self.livres):
            for b in self.livres[i + 1:]:
                if (a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2 <= 27 ** 2 and self.enxerga(a, b):
                    v[a].add(b)
                    v[b].add(a)
        return {c: frozenset(s) for c, s in v.items()}

    def escondidas(self, alvo, raio=(4, 14)) -> list[tuple[int, int]]:
        """Bons lugares de tocaia: veem o alvo e têm cobertura do lado."""
        saida = []
        for c in self.visao[alvo]:
            d = max(abs(c[0] - alvo[0]), abs(c[1] - alvo[1]))
            if raio[0] <= d <= raio[1]:
                saida.append((self._aperto[c] * 2 - len(self.visao[c]) / 40, c))
        return [c for _, c in sorted(saida, reverse=True)[:12]] or [alvo]


def ler(texto: str, chave: str = "mapa", numero: int = 1) -> Mapa:
    nome, zonas, grade, luz, descricao = chave, [], [], 208, ""
    for linha in texto.splitlines():
        if linha.startswith("nome "):
            nome = linha[5:].strip()
        elif linha.startswith("luz "):
            luz = int(linha[4:])
        elif linha.startswith("descricao "):
            descricao = linha[10:].strip()
        elif linha.startswith("zona "):
            *partes, x, y = linha[5:].split()
            zonas.append((" ".join(partes), int(x), int(y)))
        elif linha.strip():
            grade.append(linha.rstrip())
    if not grade or len({len(l) for l in grade}) != 1:
        raise MapaInvalido("Todas as linhas do desenho precisam ter o mesmo tamanho.")
    desconhecidos = set("".join(grade)) - set(PAREDES + COBERTURA + CHAO + COISAS)
    if desconhecidos:
        raise MapaInvalido(f"Não conheço estes símbolos: {' '.join(sorted(desconhecidos))}")
    if set(grade[0] + grade[-1] + "".join(l[0] + l[-1] for l in grade)) - set(PAREDES):
        raise MapaInvalido("A borda precisa ser toda de parede.")
    coisas, linhas = {c: [] for c in COISAS}, [list(l) for l in grade]
    for y, linha in enumerate(grade):
        for x, c in enumerate(linha):
            if c in COISAS:
                coisas[c].append((x, y))
                perto = [grade[y + b][x + a] for a, b in ((0, 1), (1, 0), (0, -1), (-1, 0)) if grade[y + b][x + a] in CHAO]
                linhas[y][x] = max(set(perto), key=perto.count) if perto else "."
    if len(coisas["T"]) != 1 or len(coisas["D"]) != 1:
        raise MapaInvalido("O mapa precisa de um T e um D.")
    for c, (_, maximo) in TIDS.items():
        if len(coisas[c]) > maximo:
            raise MapaInvalido(f"O símbolo {c} pode aparecer no máximo {maximo} vezes.")
    m = Mapa(nome, ["".join(l) for l in linhas], zonas, chave, numero, luz, descricao, coisas)
    if not all(any(l in linha for linha in m.linhas) for l in "AB"):
        raise MapaInvalido("O mapa precisa dos locais A e B.")
    if len(zonas) < 3 or not all(m.livre(x, y) for _, x, y in zonas):
        raise MapaInvalido("São precisas pelo menos 3 zonas, cada uma numa casa livre.")
    if len(m.zona_da_casa) != len(m.livres):
        raise MapaInvalido("Há partes do mapa sem caminho até as zonas.")
    return m


CHAVES = ("duna", "porto", "telhados")


def carregar(chave: str) -> Mapa:
    if chave not in CHAVES:
        raise MapaInvalido(f"Mapa desconhecido: {chave}")
    return ler((PASTA / f"{chave}.txt").read_text(encoding="utf-8"), chave, CHAVES.index(chave) + 1)


def _textmap(m: Mapa) -> str:
    vertices, partes, lados, setor = {}, [], 0, {}
    v = lambda p: vertices.setdefault(p, len(vertices))

    def dono(x, y):
        c = m.linhas[y][x] if 0 <= x < m.largura and 0 <= y < m.altura else None
        return None if c is None else setor.setdefault(c, len(setor))

    # Arestas entre casas diferentes, juntando as que ficam em linha.
    arestas = []
    for y in range(m.altura + 1):
        corrida = None
        for x in range(m.largura + 1):
            par = (dono(x, y), dono(x, y - 1)) if x < m.largura else None  # abaixo, acima
            if par and par[0] == par[1]:
                par = None
            if corrida and corrida[1] != par:
                arestas.append(((corrida[0], y), (x, y), *corrida[1]))
                corrida = None
            if par and not corrida:
                corrida = (x, par)
    for x in range(m.largura + 1):
        corrida = None
        for y in range(m.altura + 1):
            par = (dono(x - 1, y), dono(x, y)) if y < m.altura else None  # esquerda, direita
            if par and par[0] == par[1]:
                par = None
            if corrida and corrida[1] != par:
                arestas.append(((x, corrida[0]), (x, y), *corrida[1]))
                corrida = None
            if par and not corrida:
                corrida = (y, par)
    letra = {i: c for c, i in setor.items()}
    linhas = []
    for a, b, direita, esquerda in arestas:  # direita: lado da frente de quem anda de a para b
        if direita is None:
            a, b, direita, esquerda = b, a, esquerda, None
        i1, i2 = v((a[0], m.altura - a[1])), v((b[0], m.altura - b[1]))

        def lado(meu, outro):
            if outro is None:
                return f'sidedef{{sector={meu};texturemiddle="REBOCO";}}'
            peca, minha = PECAS[letra[outro]], PECAS[letra[meu]]
            escala = ""
            if letra[outro] in COBERTURA:
                escala = f"scalex_bottom={128 / LADO:.5f};scaley_bottom={128 / peca[0]:.5f};"
            topo = minha[3] if letra[meu] not in "i" else "MADEIRA"
            return f'sidedef{{sector={meu};texturebottom="{peca[3]}";texturetop="{PECAS["i"][3] if letra[outro] == "i" else topo}";{escala}}}'

        linhas.append(lado(direita, esquerda))
        frente, lados = lados, lados + 1
        extra = "blocking=true;"
        if esquerda is not None:
            linhas.append(lado(esquerda, direita))
            extra, lados = f"twosided=true;sideback={lados};", lados + 1
        linhas.append(f"linedef{{v1={i1};v2={i2};sidefront={frente};{extra}}}")
    partes.append('namespace="ZDoom";')
    partes += [f"vertex{{x={x * LADO}.0;y={y * LADO}.0;}}" for x, y in vertices]
    partes += linhas
    for c, _ in sorted(setor.items(), key=lambda k: k[1]):
        chao, teto, piso, _ = PECAS[c]
        ceu = c != "i"
        luz = m.luz if ceu else max(96, m.luz - 60)
        escala = f"xscalefloor={128 / LADO:.5f};yscalefloor={128 / LADO:.5f};" if c in COBERTURA + "AB" else ""
        partes.append(f'sector{{heightfloor={chao};heightceiling={teto};texturefloor="{piso}";textureceiling="{"F_SKY1" if ceu else "MADEIRA"}";lightlevel={luz};{escala}}}')

    def coisa(tipo, casa, tid=0, angulo=0):
        x, y = m.mundo(casa)
        partes.append(f"thing{{x={x}.0;y={y}.0;angle={angulo};type={tipo};id={tid};" + "".join(f"skill{i}=true;" for i in range(1, 6))
                      + "single=true;dm=true;coop=true;class1=true;class2=true;class3=true;}")

    coisa(1, m.coisas["T"][0], 0, 90)
    for c, (tid, _) in TIDS.items():
        for i, casa in enumerate(m.coisas[c]):
            coisa(9001, casa, tid + i, {"T": 90, "D": 270}.get(c, 0))
    coisa(9001, m.sitio("A"), 3)
    coisa(9001, m.sitio("B"), 4)
    return "\n".join(partes)


def gravar(m: Mapa, destino: Path) -> Path:
    """Escreve o WAD do mapa. O motor calcula o resto ao abrir."""
    blocos = [(f"MAP{m.numero:02d}".encode(), b""), (b"TEXTMAP", _textmap(m).encode()), (b"ENDMAP", b"")]
    dados, indice = b"", b""
    for nome, conteudo in blocos:
        indice += struct.pack("<ii8s", 12 + len(dados), len(conteudo), nome)
        dados += conteudo
    destino.write_bytes(struct.pack("<4sii", b"PWAD", len(blocos), 12 + len(dados)) + dados + indice)
    return destino
