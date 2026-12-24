"""Como o adversário escolhe o que tentar em cada rodada, e como testa coisas novas.

Cada plano tem uma nota inicial, que sai do que ele sabe de você, e um histórico de
vitórias e derrotas. A escolha é por amostragem de Thompson: sorteia a força de cada
plano da distribuição Beta dele e fica com o maior. Plano pouco testado tem Beta
larga, então às vezes ganha o sorteio, e é assim que ele experimenta.
"""

from dataclasses import dataclass, field

import numpy as np

from .habitos import ATACA, DEFENDE, Crenca, Habitos
from .mapa import Mapa


@dataclass(frozen=True)
class Personalidade:
    """Botões de 0 a 100, menos a memória, que é em rodadas."""
    agressividade: int = 50
    paciencia: int = 50
    curiosidade: int = 35
    memoria: int = 12


ATITUDES = {
    "agressivo": ("Agressivo", Personalidade(90, 15, 30, 10), "Procura briga, corre e avança quando ouve você."),
    "cauteloso": ("Cauteloso", Personalidade(20, 75, 25, 14), "Segura posição, recua ferido e espera você errar."),
    "emboscador": ("Emboscador", Personalidade(45, 95, 30, 16), "Estuda o seu caminho e espera escondido nele."),
    "imprevisivel": ("Imprevisível", Personalidade(60, 40, 90, 6), "Troca de plano o tempo todo e testa coisas novas."),
}


@dataclass
class Plano:
    chave: str
    nome: str
    tipo: str  # segurar, cortar, avancar, plantar, enganar, cacar
    valor: float  # nota inicial, de 0 a 1
    zona: int | None = None
    sitio: str | None = None
    rota: list = field(default_factory=list)  # casas
    media: float = 0.0
    vezes: float = 0.0
    sorteio: float = 0.0
    porque: str = ""


def rotas(m: Mapa, de, sitio: str, quantas: int = 3) -> list[tuple[int, list]]:
    """Caminhos diferentes até o local, cada um com a zona que o distingue."""
    pesos, saida, vistas = {}, [], []
    for _ in range(quantas + 2):
        caminho = m.caminho(de, m.sitio(sitio), pesos)
        zonas = list(dict.fromkeys(m.zona_da_casa[c] for c in caminho))
        for z in zonas[1:-1]:
            pesos[z] = pesos.get(z, 0) + 1.2
        if zonas not in vistas and len(caminho) < 2.4 * max(8, len(m.caminho(de, m.sitio(sitio)))):
            outras = {z for v in vistas for z in v}
            proprias = [z for z in zonas[1:-1] if z not in outras] or zonas[1:-1] or zonas
            vistas.append(zonas)
            if all(proprias[len(proprias) // 2] != marca for marca, _ in saida):
                saida.append((proprias[len(proprias) // 2], caminho))
        if len(saida) == quantas:
            break
    return saida


class Historico:
    """Vitórias e derrotas do adversário por plano, com esquecimento."""

    def __init__(self, meia_vida: float = 12):
        self.esquece = .5 ** (1 / max(1, meia_vida))
        self.placar: dict[tuple[str, str], list[float]] = {}

    def anotar(self, papel_jogador: str, chave: str, venceu: bool) -> None:
        for (p, _), v in self.placar.items():
            if p == papel_jogador:
                v[0] *= self.esquece
                v[1] *= self.esquece
        self.placar.setdefault((papel_jogador, chave), [0.0, 0.0])[0 if venceu else 1] += 1

    def de(self, papel_jogador: str, chave: str) -> tuple[float, float]:
        return tuple(self.placar.get((papel_jogador, chave), (0.0, 0.0)))


def opcoes(m: Mapa, h: Habitos, crenca: Crenca, papel_jogador: str, pers: Personalidade) -> list[Plano]:
    """Os planos possíveis nesta rodada, com a nota que o conhecimento sobre você dá."""
    a, p = pers.agressividade / 100, pers.paciencia / 100
    nome = lambda z: m.zonas[z][0]
    lista = []
    if papel_jogador == ATACA:  # ele defende
        sitio = crenca.sitio()
        for i, letra in enumerate("AB"):
            z = m.zona_da_casa[m.sitio(letra)]
            lista.append(Plano(f"segurar {letra}", f"Segurar o local {letra}", "segurar", .15 + .65 * sitio[i] + .08 * (p - .5), z, letra,
                               porque=f"acho que você vai ao {letra} em {sitio[i]:.0%} das vezes"))
        # Cortar o caminho: zonas por onde você costuma passar e que ele alcança antes.
        casa_j, casa_r = m.coisas["T"][0], m.coisas["D"][0]
        proibidas = {m.zona_da_casa[casa_j], m.zona_da_casa[casa_r], *(m.zona_da_casa[m.sitio(l)] for l in "AB")}
        cortes = []
        for z in range(h.n):
            if z in proibidas:
                continue
            c = m.centro_da_zona(z)
            if len(m.caminho(casa_r, c)) <= len(m.caminho(casa_j, c)) * 1.25 + 2:
                cortes.append((crenca.passa_por(z), z))
        for chance, z in sorted(cortes, reverse=True)[:3]:
            lista.append(Plano(f"cortar {nome(z)}", f"Esperar você em {nome(z)}", "cortar", .1 + .5 * chance + .12 * (p - .5), z,
                               porque=f"você passa por {nome(z)} em {chance:.0%} das vezes"))
        ocupa = h.ocupacao(papel_jogador)
        perto = max((z for z in m.ligacoes[m.zona_da_casa[casa_j]] if z != m.zona_da_casa[casa_j]), key=lambda z: h.proxima(ATACA, m.zona_da_casa[casa_j], m.zona_da_casa[casa_j])[z])
        lista.append(Plano("avançar", f"Avançar até {nome(perto)}", "avancar", .3 + .3 * (a - .5) + .2 * float(ocupa[perto]), perto,
                           porque=f"quero pegar você saindo por {nome(perto)}"))
    else:  # ele ataca
        ocupa = h.ocupacao(papel_jogador)
        de = m.coisas["T"][0]
        for letra in "AB":
            z_sitio = m.zona_da_casa[m.sitio(letra)]
            guarda = float(ocupa[list(m.ligacoes[z_sitio])].sum())
            for via, caminho in rotas(m, de, letra):
                zonas = {m.zona_da_casa[c] for c in caminho}
                risco = float(sum(ocupa[z] for z in zonas))
                valor = .8 - .7 * guarda - .35 * risco
                lista.append(Plano(f"{letra} por {nome(via)}", f"Plantar em {letra} por {nome(via)}", "plantar", valor, z_sitio, letra, caminho,
                                   porque=f"você fica perto do {letra} {guarda:.0%} do tempo"))
        cheio, vazio = sorted("AB", key=lambda l: -ocupa[m.zona_da_casa[m.sitio(l)]])
        lista.append(Plano(f"fingir {cheio}", f"Fazer barulho no {cheio} e plantar no {vazio}", "enganar", .34 + .1 * a,
                           m.zona_da_casa[m.sitio(cheio)], vazio, porque=f"você costuma cuidar do {cheio}"))
        z = int(ocupa.argmax())
        lista.append(Plano(f"caçar {nome(z)}", f"Ir atrás de você em {nome(z)}", "cacar", .22 + .3 * float(ocupa[z]) + .28 * (a - .5), z,
                           porque=f"você passa {ocupa[z]:.0%} do tempo em {nome(z)}"))
    for o in lista:
        o.valor = float(np.clip(o.valor, .05, .95))
        if not h.rodadas[papel_jogador]:
            o.porque = "ainda não conheço o seu jeito neste papel"
    return lista


def escolher(lista: list[Plano], hist: Historico, papel_jogador: str, pers: Personalidade, uso: float, rng) -> tuple[Plano, bool]:
    """Devolve o plano e se ele é um teste (não era o melhor até agora)."""
    calor = .35 + 2.4 * pers.curiosidade / 100
    peso = 2 + 3 * uso  # quantas "rodadas imaginárias" vale a nota inicial
    for o in lista:
        v, d = hist.de(papel_jogador, o.chave)
        o.vezes = v + d
        o.media = (v + peso * o.valor) / (v + d + peso)
        o.sorteio = float(rng.beta(.3 + (v + peso * o.valor) / calor, .3 + (d + peso * (1 - o.valor)) / calor))
    eleito = max(lista, key=lambda o: o.sorteio)
    melhor = max(lista, key=lambda o: o.media)
    return eleito, eleito is not melhor and eleito.vezes < 1.5
