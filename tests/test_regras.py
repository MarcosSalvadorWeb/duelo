"""As regras dentro do motor: loja, bomba, itens, granadas e fim de rodada."""

import pytest

from duelo import mapa
from duelo.jogo import COMPRA, FIM_RODADA, VALENDO, Motor, Nivel

PARADO = Nivel("Parado", 9999, 100, 1, 1, 0, "")
USAR, ATIRAR = 6, 5


class Mesa:
    """Uma partida controlada passo a passo, com um rival que não atira."""

    def __init__(self, papel, chave="telhados"):
        self.m = mapa.carregar(chave)
        self.j = Motor(self.m, janela=False, resolucao="160X120", semente=1)
        self.j.comecar(papel, 6, PARADO)
        self.passa(15)

    def passa(self, quadros, *botoes):
        acao = [float(i in botoes) for i in range(len(self.j.botoes))]
        self.j.avancar(acao, quadros)
        return self.j.estado()

    def compra(self, *itens):
        for i in itens:
            self.j.mandar(f"puke 921 {i}")
            self.passa(3)
        return self.j.estado()

    def ate(self, fase, limite=5000):
        for _ in range(limite // 5):
            if (e := self.passa(5)).fase == fase:
                return e
        raise AssertionError(f"não chegou à fase {fase}")

    def leva(self, casa):
        self.j.mandar("warp %d %d" % self.m.mundo(casa))
        return self.passa(8)


@pytest.fixture
def ataca():
    t = Mesa(0)
    yield t
    t.j.fechar()


@pytest.fixture
def defende():
    t = Mesa(1)
    yield t
    t.j.fechar()


def test_loja_cobra_e_recusa(ataca):
    assert ataca.j.estado().fase == COMPRA
    e = ataca.compra(2, 8)
    assert (e.dinheiro, e.jarma) == (0, 2) and e.compras == (1 << 2 | 1 << 8)
    assert ataca.compra(3).jarma == 2  # sem dinheiro


def test_plantar_e_explodir(ataca):
    ataca.ate(VALENDO)
    assert ataca.passa(120, USAR).bomba == 0  # fora do local não planta
    ataca.leva(ataca.m.sitio("A"))
    assert ataca.passa(60, USAR).jusa > 40
    assert ataca.passa(3).jusa == 0  # soltou, recomeça
    e = ataca.passa(115, USAR)
    assert e.bomba == 1 and abs(e.bx - ataca.m.mundo(ataca.m.sitio("A"))[0]) < 40
    ataca.leva(ataca.m.coisas["T"][0])
    e = ataca.ate(FIM_RODADA)
    assert (e.vencedor, e.motivo, e.placar_jogador) == (1, 2, 1)


def test_rival_planta_e_voce_desarma(defende):
    defende.ate(VALENDO)
    m, sitio = defende.m, defende.m.sitio("B")
    for c in m.caminho(m.coisas["T"][0], sitio):
        for _ in range(30):
            defende.j.ordem(*m.mundo(c), 1, 90)
            e = defende.passa(2)
            if abs(e.rx - m.mundo(c)[0]) + abs(e.ry - m.mundo(c)[1]) < 14:
                break
    defende.j.ordem(*m.mundo(sitio), 2, 90)
    assert defende.passa(120).bomba == 1
    defende.leva(sitio)
    e = defende.passa(185, USAR)
    assert (e.vencedor, e.motivo) == (1, 3)


def test_tempo_esgotado_favorece_a_defesa(defende):
    e = defende.ate(FIM_RODADA)
    assert (e.vencedor, e.motivo) == (1, 4)


def test_moeda_e_reliquia(ataca):
    e = ataca.ate(VALENDO)
    antes = e.dinheiro
    ataca.leva(ataca.m.coisas["$"][0])
    assert ataca.passa(4, 0).dinheiro == antes + 150
    ataca.leva(ataca.m.coisas["r"][2])
    assert ataca.passa(4, 0).reliquias == 0b100


def test_clarao_cega_e_explosiva_fere(ataca):
    ataca.compra(7, 9)
    e = ataca.ate(VALENDO)
    # A granada sobe a coluna ao lado do rival, que está olhando para lá.
    x, y = ataca.m.casa(e.rx, e.ry)
    ataca.leva((x - 1, y + 2))
    ataca.j.ordem(e.rx, e.ry, 0, 180)
    ataca.passa(200)
    ataca.j.mandar("slot 6")
    ataca.passa(25)
    ataca.passa(12, ATIRAR)
    assert max(ataca.passa(4).cego for _ in range(20)) > 0
    ataca.j.mandar("slot 4")
    ataca.passa(30)
    ataca.passa(12, ATIRAR)
    assert ataca.passa(90).rvida < 100


def test_morte_perde_as_armas(ataca):
    ataca.compra(2)
    ataca.ate(VALENDO)
    ataca.leva(ataca.m.sitio("A"))
    ataca.passa(115, USAR)
    e = ataca.ate(FIM_RODADA)  # ficou do lado da própria bomba
    assert e.jvida == 1 and e.vencedor == 1
    e = ataca.ate(COMPRA)
    assert e.jarma == 1 and e.jvida == 100 and e.dinheiro == 300 + 300 + 3000
