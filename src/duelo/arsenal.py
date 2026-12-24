"""As armas, os preços e os números delas. O jogo, a loja e a IA leem daqui."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Arma:
    id: int
    chave: str
    nome: str
    tipo: str  # pistola, forte, achado
    preco: int
    dano: int
    balas: int  # projéteis por tiro
    intervalo: int  # quadros entre tiros (35 por segundo)
    pente: int
    reserva: int
    abertura: float  # graus
    recarga: int  # quadros
    automatica: bool
    coice: float
    descricao: str


ARMAS = (
    Arma(1, "p9", "P9", "pistola", 0, 24, 1, 7, 15, 60, 1.0, 40, False, .5, "Confiável, já vem com você"),
    Arma(2, "vespa", "Vespa", "pistola", 500, 17, 1, 3, 20, 80, 2.4, 42, True, .5, "Rajada curta, boa de perto"),
    Arma(3, "falcao", "Falcão", "pistola", 700, 52, 1, 13, 7, 35, 1.2, 50, False, 1.8, "Dois tiros resolvem"),
    Arma(4, "sertao", "Sertão", "forte", 2700, 32, 1, 4, 30, 90, 1.7, 62, True, .8, "Fuzil pesado, coice forte"),
    Arma(5, "mare", "Maré", "forte", 2900, 27, 1, 4, 25, 75, .8, 56, True, .45, "Carabina precisa de longe"),
    Arma(6, "coral", "Coral", "forte", 4200, 115, 1, 44, 5, 20, .1, 80, False, 2.6, "Um tiro. Botão direito: luneta"),
    Arma(7, "escorpiao", "Escorpião", "achado", 0, 19, 1, 3, 30, 60, 2.2, 46, True, .4, "Só no mapa"),
    Arma(8, "escopeta", "Cano Curto", "achado", 0, 11, 8, 30, 6, 18, 5.0, 60, False, 2.4, "Só no mapa"),
)
POR_ID = {a.id: a for a in ARMAS}
POR_CHAVE = {a.chave: a for a in ARMAS}

BOMBAS = (  # número na loja, chave, nome, preço, descrição
    (7, "he", "Explosiva", 300, "Dano em área"),
    (8, "fumaca", "Fumaça", 300, "Tapa a visão por 12 segundos"),
    (9, "clarao", "Clarão", 200, "Cega quem estiver olhando"),
)
COLETE = 650
DINHEIRO_INICIAL, DINHEIRO_MAXIMO = 800, 9000
PREMIO_VITORIA, PREMIO_DERROTA, PREMIO_ABATE, PREMIO_BOMBA = 3000, 1900, 300, 300


def itens_da_loja():
    """(tecla, nome, descrição, preço, desenho), na ordem do cartaz."""
    lista = [(a.id, a.nome, a.descricao, a.preco, a.chave) for a in ARMAS[:6]]
    lista += [(n, nome, texto, preco, chave) for n, chave, nome, preco, texto in BOMBAS]
    return lista + [(0, "Colete", "absorve metade do dano", COLETE, None)]
