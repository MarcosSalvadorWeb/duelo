"""Os primeiros adversários, escritos à mão. São a régua para a IA que vem depois."""

import random

LARGURA = 160
CAMPO_DE_VISAO = 90
QUADROS = 4  # o giro se repete nos 4 quadros de cada decisão
QUIETO = [0, 0, 0, 0, 0, 0]


class Parado:
    def agir(self, estado):
        return QUIETO


class Aleatorio:
    def __init__(self, semente=0):
        self.rng = random.Random(semente)

    def agir(self, estado):
        return [int(self.rng.random() < 0.5) for _ in range(5)] + [self.rng.uniform(-20, 20)]


class Cacador:
    """Procura, mira e atira. `erro_graus` e `giro_maximo` o deixam humano."""

    def __init__(self, semente=0, erro_graus=3.0, giro_maximo=24.0):
        self.rng = random.Random(semente)
        self.erro, self.giro_maximo = erro_graus, giro_maximo
        self.lado, self.ate_trocar = 1, 0
        self.onde, self.andou, self.virando, self.giro = (0, 0), False, 0, 10

    def agir(self, estado):
        self.ate_trocar -= 1
        if self.ate_trocar <= 0:
            self.lado, self.ate_trocar = -self.lado, self.rng.randint(4, 12)
        alvo = max((l for l in estado.labels if l.object_name == "DoomPlayer" and l.value != 255),
                   key=lambda l: l.width * l.height, default=None)
        if alvo is None:
            return self._procurar(estado)
        centro = alvo.x + alvo.width / 2
        angulo = (centro / LARGURA - 0.5) * CAMPO_DE_VISAO + self.rng.gauss(0, self.erro)
        giro = max(-self.giro_maximo, min(self.giro_maximo, angulo))
        folga = max(4, alvo.width / LARGURA * CAMPO_DE_VISAO / 2)
        de_lado = abs(angulo) < 15
        return [int(abs(angulo) < folga), int(alvo.height < 40), 0,
                int(de_lado and self.lado < 0), int(de_lado and self.lado > 0), giro / QUADROS]

    def _procurar(self, estado):
        """Anda reto e, quando bate numa parede ou de tempos em tempos, vira."""
        x, y = estado.game_variables[-2:]
        parado = self.andou and abs(x - self.onde[0]) + abs(y - self.onde[1]) < 4
        self.onde = (x, y)
        if self.virando == 0 and (parado or self.rng.random() < 0.06):
            self.virando, self.giro = self.rng.randint(2, 7), self.rng.choice((-24, 24))
        if self.virando:
            self.virando -= 1
            self.andou = False
            return [0, 0, 0, 0, 0, self.giro / QUADROS]
        self.andou = True
        return [0, 1, 0, 0, 0, 0]
