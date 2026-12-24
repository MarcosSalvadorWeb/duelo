"""Um jogador de mentira, com hábitos conhecidos, para testar a IA sem uma pessoa.

Faz sempre a mesma coisa com certa frequência (`gosto`): se a IA aprende, a previsão
dela sobe nas rodadas em que ele repete o hábito.
"""

import math

import numpy as np

from .jogo import COMPRA, VALENDO
from .plano import rotas


class Boneco:
    def __init__(self, gosto: float = .85, sitio: str = "B", mira: float = 1.0, reacao: int = 5, campo: float = 60, semente: int = 0):
        self.gosto, self.sitio, self.mira, self.reacao, self.campo = gosto, sitio, mira, reacao, campo
        self.rng = np.random.default_rng(semente)

    def preparar(self, e, m, motor) -> None:
        for item in (5, 4, 0, 3 if e.dinheiro < 2000 else 0):
            motor.mandar(f"puke 921 {item}")
        letra = self.sitio if self.rng.random() < self.gosto else "BA"["AB".index(self.sitio)]
        de = m.coisas["T" if e.jogador_ataca else "D"][0]
        opcoes = rotas(m, de, letra)
        self.caminho = [m.mundo(c) for c in opcoes[0 if self.rng.random() < self.gosto else len(opcoes) - 1][1]]
        self.i, self.atraso, self.gatilho, self.preso, self.antes, self.destino = 0, 0, 0, 0, None, letra
        self.pausa = int(self.rng.integers(0, 60))

    def agir(self, e, m) -> list:
        a = [0.0] * 10
        if e.fase != VALENDO or e.jvida <= 1:
            return a
        eu = (e.jx, e.jy)
        # Vê o rival? Mira com erro e atira.
        casa, dele = m.casa(*eu), m.casa(e.rx, e.ry)
        para = math.degrees(math.atan2(e.ry - e.jy, e.rx - e.jx))
        if e.rvida > 0 and dele in m.visao[casa] and abs((para - e.jang + 540) % 360 - 180) < self.campo:
            self.atraso += 1
            if self.atraso > self.reacao:
                falta = (para - e.jang + 540) % 360 - 180 + float(self.rng.normal(0, self.mira))
                a[8] = -max(-9.0, min(9.0, falta * .22))  # gira como uma pessoa, não de uma vez
                self.gatilho += 1
                a[5] = float(abs(falta) < 8 and self.gatilho % 7 < 5)
                a[2 + (self.gatilho // 18) % 2] = 1.0
                return a
        else:
            self.atraso = 0
        if e.bomba == 1 and not e.jogador_ataca:
            alvo = (e.bx, e.by)
            if math.dist(eu, alvo) < 60:
                a[6] = 1.0
                return a
            if not self.destino == "bomba":
                self.destino, self.i = "bomba", 0
                self.caminho = [m.mundo(c) for c in m.caminho(casa, m.casa(*alvo))]
        if self.i >= len(self.caminho):
            if e.jogador_ataca and e.bomba == 0:
                a[6] = 1.0  # planta
            else:
                a[8] = 1.2  # vigia girando
            return a
        if self.pausa > 0:
            self.pausa -= 1
            return a
        alvo = self.caminho[self.i]
        if math.dist(eu, alvo) < 40:
            self.i += 1
        if self.antes == eu:
            self.preso += 1
            if self.preso > 20:
                a[2 + int(self.rng.integers(2))] = 1.0
        else:
            self.preso = 0
        self.antes = eu
        falta = (math.degrees(math.atan2(alvo[1] - eu[1], alvo[0] - eu[0])) - e.jang + 540) % 360 - 180
        a[8] = -max(-24.0, min(24.0, falta)) / 2
        a[0], a[4] = float(abs(falta) < 35), 1.0
        return a
