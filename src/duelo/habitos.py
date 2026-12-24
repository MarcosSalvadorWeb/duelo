"""O que o adversário sabe sobre você: por onde anda, quanto para e aonde vai.

O caminho vira uma sequência de zonas do mapa. A próxima zona é prevista por uma
cadeia de Markov de ordem 2, que recua para a ordem 1 e depois para "qualquer
vizinha" quando há poucos dados (suavização de Dirichlet em cascata):

    p2(z | anterior, atual) = (n2 + a·p1(z | atual)) / (N2 + a)
    p1(z | atual)           = (n1 + a·p0(z | atual)) / (N1 + a)

O tempo em cada zona é exponencial com a priori Gama. Contagens antigas perdem
peso pela meia-vida em rodadas: se você muda, o modelo muda junto.
"""

from dataclasses import dataclass, field

import numpy as np

from .mapa import Mapa

PASSO = .25  # segundos entre dois pontos gravados do caminho
ATACA, DEFENDE = "ataca", "defende"  # papel do jogador
FORCA = 1.5  # peso da priori em cada degrau da cascata


@dataclass
class Rodada:
    """Uma rodada gravada. Trilhas: listas de (x, y) a cada PASSO segundos."""
    mapa: str
    papel: str
    trilha: list
    rival: list
    venceu: bool  # o jogador venceu?
    motivo: int = 0
    estrategia: str = ""
    sitio: int = 0  # 1 = A, 2 = B, 0 = não chegou a nenhum
    compras: int = 0
    extra: dict = field(default_factory=dict)


def zonas_visitadas(mapa: Mapa, trilha) -> list[tuple[int, float]]:
    """[(zona, segundos nela)], com zonas seguidas sempre vizinhas uma da outra."""
    bruta = []
    for x, y in trilha:
        z = mapa.zona(x, y)
        if bruta and bruta[-1][0] == z:
            bruta[-1][1] += PASSO
        else:
            bruta.append([z, PASSO])
    limpa = []
    for i, (z, t) in enumerate(bruta):
        if limpa and limpa[-1][0] == z:
            limpa[-1][1] += t
            continue
        # Pisou só um instante na divisa e voltou ou seguiu: não conta como visita.
        depois = bruta[i + 1][0] if i + 1 < len(bruta) else None
        if t <= PASSO and limpa and depois is not None and depois in mapa.ligacoes[limpa[-1][0]]:
            limpa[-1][1] += t
            continue
        if limpa and z not in mapa.ligacoes[limpa[-1][0]]:
            meio = mapa.caminho(mapa.centro_da_zona(limpa[-1][0]), mapa.centro_da_zona(z))
            for w in dict.fromkeys(mapa.zona_da_casa[c] for c in meio):
                if w not in (limpa[-1][0], z):
                    limpa.append([w, 0.0])
        limpa.append([z, t])
    return [tuple(p) for p in limpa]


class Habitos:
    def __init__(self, mapa: Mapa, meia_vida: float = 12):
        self.mapa, self.n = mapa, len(mapa.zonas)
        self.esquece = .5 ** (1 / max(1, meia_vida))
        self.zerar()

    def zerar(self) -> None:
        n = self.n
        self.t2 = {p: np.zeros((n, n, n)) for p in (ATACA, DEFENDE)}  # anterior, atual, próxima
        self.t1 = {p: np.zeros((n, n)) for p in (ATACA, DEFENDE)}
        self.saidas = {p: np.zeros(n) for p in (ATACA, DEFENDE)}
        self.segundos = {p: np.zeros(n) for p in (ATACA, DEFENDE)}
        self.sitios = {p: np.zeros(2) for p in (ATACA, DEFENDE)}
        self.compras = np.zeros(10)
        self.rodadas = {ATACA: 0, DEFENDE: 0}
        self.p0 = np.zeros((n, n))
        for i, l in enumerate(self.mapa.ligacoes):
            for j in l - {i}:
                self.p0[i, j] = 1 / (len(l) - 1)

    # --- aprender ---

    def aprender(self, r: Rodada) -> None:
        p, f = r.papel, self.esquece
        for tabela in (self.t2, self.t1, self.saidas, self.segundos, self.sitios):
            tabela[p] *= f
        self.compras *= f
        visitas = zonas_visitadas(self.mapa, r.trilha)
        for i, (z, t) in enumerate(visitas):
            self.segundos[p][z] += t
            if i + 1 < len(visitas):
                proxima, anterior = visitas[i + 1][0], visitas[i - 1][0] if i else z
                self.t2[p][anterior, z, proxima] += 1
                self.t1[p][z, proxima] += 1
                self.saidas[p][z] += 1
        if r.sitio:
            self.sitios[p][r.sitio - 1] += 1
        for i in range(10):
            self.compras[i] += r.compras >> i & 1
        self.rodadas[p] += 1

    # --- prever ---

    def proxima(self, papel: str, anterior: int, atual: int, uso: float = 1.0) -> np.ndarray:
        """Distribuição da próxima zona. `uso` < 1 faz o adversário confiar menos no que aprendeu."""
        n1, n2 = self.t1[papel][atual], self.t2[papel][anterior, atual]
        p1 = (n1 + FORCA * self.p0[atual]) / (n1.sum() + FORCA)
        p2 = (n2 + FORCA * p1) / (n2.sum() + FORCA)
        return uso * p2 + (1 - uso) * self.p0[atual]

    def ritmo(self, papel: str) -> np.ndarray:
        """Chance por segundo de sair de cada zona. A priori: uma saída a cada 3 segundos."""
        return (1 + self.saidas[papel]) / (3 + self.segundos[papel])

    def chance_sitio(self, papel: str) -> np.ndarray:
        s = self.sitios[papel]
        return (s + 1) / (s.sum() + 2)

    def ocupacao(self, papel: str) -> np.ndarray:
        """Fração do tempo que você passa em cada zona."""
        s = self.segundos[papel] + 1.0
        return s / s.sum()

    def medir(self, r: Rodada) -> dict:
        """Quão bem o modelo previa esta rodada, ANTES de aprender com ela.

        `bits`: ganho médio de informação por movimento sobre quem não conhece você.
        """
        visitas = [z for z, _ in zonas_visitadas(self.mapa, r.trilha)]
        acertos, bits, base = [], [], []
        for i in range(len(visitas) - 1):
            atual, prox, anterior = visitas[i], visitas[i + 1], visitas[i - 1] if i else visitas[i]
            p = self.proxima(r.papel, anterior, atual)
            if self.p0[atual, prox] == 0 or (self.p0[atual] > 0).sum() < 2:
                continue  # beco de uma saída só: acertar ali não mostra nada
            acertos.append(float(p.argmax() == prox))
            base.append(float(self.p0[atual, prox]))
            bits.append(float(np.log2(p[prox] / self.p0[atual, prox])))
        sitio = float(self.chance_sitio(r.papel)[r.sitio - 1]) if r.sitio else None
        return {"movimentos": len(acertos), "acerto": float(np.mean(acertos)) if acertos else None,
                "acaso": float(np.mean(base)) if base else None, "bits": float(np.mean(bits)) if bits else None, "sitio": sitio}


class Crenca:
    """Onde o adversário acha que você está. Só usa o que ele viu e ouviu.

    Filtro de Bayes sobre pares (zona anterior, zona atual).
    """

    def __init__(self, habitos: Habitos, papel: str, inicio: int, uso: float = 1.0):
        self.h, self.papel = habitos, papel
        m = self.mapa = habitos.mapa
        self.pares = [(a, z) for z, l in enumerate(m.ligacoes) for a in l]
        self.indice = {p: i for i, p in enumerate(self.pares)}
        self.zona_do_par = np.array([z for _, z in self.pares])
        n = len(self.pares)
        self.T = np.zeros((n, n))
        for i, (a, z) in enumerate(self.pares):
            p = habitos.proxima(papel, a, z, uso)
            for j in np.flatnonzero(p):
                self.T[i, self.indice[(z, int(j))]] = p[j]
        ritmo = habitos.ritmo(papel)
        self.ritmo = (uso * ritmo + (1 - uso) / 3)[self.zona_do_par]
        self.b = np.zeros(n)
        self.b[self.indice[(inicio, inicio)]] = 1
        self.casas = [[] for _ in range(habitos.n)]
        for c, z in m.zona_da_casa.items():
            self.casas[z].append(c)
        self.alvos = self._chegadas(uso)
        self.inicio = self.b.copy()

    def _chegadas(self, uso) -> np.ndarray:
        """Para cada par, a chance de chegar primeiro em A e primeiro em B."""
        m = self.mapa
        ab = [m.zona_da_casa[m.sitio(l)] for l in "AB"]
        final = np.isin(self.zona_do_par, ab)
        Q = np.where(final[:, None], 0, self.T) * .985  # pequena chance de não ir a lugar nenhum
        r = np.stack([(self.zona_do_par == z).astype(float) for z in ab], 1)
        return np.linalg.solve(np.eye(len(Q)) - Q, r)

    def zonas(self) -> np.ndarray:
        return np.bincount(self.zona_do_par, self.b, self.h.n)

    def passar(self, segundos: float) -> None:
        sai = self.b * (1 - np.exp(-self.ritmo * segundos))
        self.b = self.b - sai + sai @ self.T
        self.b /= self.b.sum()

    def ver(self, zona: int) -> None:
        """Está vendo você: agora sabe a zona."""
        b = np.where(self.zona_do_par == zona, self.b + 1e-6, 0)
        self.b = b / b.sum()

    def nao_ver(self, visiveis: frozenset) -> None:
        """Olhou e não viu: as zonas à vista ficam menos prováveis."""
        fora = np.array([1 - .9 * sum(c in visiveis for c in casas) / max(1, len(casas)) for casas in self.casas])
        b = self.b * fora[self.zona_do_par]
        if b.sum() > 1e-9:
            self.b = b / b.sum()

    def ouvir(self, x: float, y: float) -> None:
        """Barulho: provavelmente nessa zona, talvez numa vizinha."""
        z = self.mapa.zona(x, y)
        peso = np.full(self.h.n, .03)
        peso[list(self.mapa.ligacoes[z])] = .25
        peso[z] = 1
        b = (self.b + 1e-4) * peso[self.zona_do_par]
        self.b = b / b.sum()

    def sitio(self) -> np.ndarray:
        """Chance de você ir para A ou B, juntando hábito e o que ele viu na rodada."""
        priori = self.h.chance_sitio(self.papel)
        p = priori * (self.b @ self.alvos + 1e-3) / (self.inicio @ self.alvos + 1e-3)
        return p / p.sum()

    def passa_por(self, zona: int) -> float:
        """Chance de você passar pela zona antes de chegar a um local de bomba."""
        ab = [self.mapa.zona_da_casa[self.mapa.sitio(l)] for l in "AB"]
        final = np.isin(self.zona_do_par, ab) | (self.zona_do_par == zona)
        Q = np.where(final[:, None], 0, self.T) * .985
        h = np.linalg.solve(np.eye(len(Q)) - Q, (self.zona_do_par == zona).astype(float))
        return float(self.b @ h)
