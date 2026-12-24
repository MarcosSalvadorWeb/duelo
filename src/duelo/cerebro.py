"""A cabeça do adversário durante a rodada: segue o plano, procura, luta e usa a bomba.

Regra de honestidade: enquanto a rodada corre, ele só usa a sua posição quando o jogo
diz que ele está vendo ou ouvindo você. O caminho completo entra no aprendizado depois,
como quem assiste à gravação.
"""

import math

import numpy as np

from . import arsenal
from .habitos import ATACA, DEFENDE, Crenca, Habitos
from .jogo import COMPRA, FIM_RODADA, VALENDO, Estado, Motor, Nivel
from .mapa import LADO, Mapa
from .plano import Historico, Personalidade, Plano, escolher, opcoes

CORRER, USAR, RECARREGAR = 1, 2, 4
CAMPO = 57  # meio campo de visão, em graus


def angulo(de, ate) -> float:
    return math.degrees(math.atan2(ate[1] - de[1], ate[0] - de[0])) % 360


def diferenca(a, b) -> float:
    return abs((a - b + 540) % 360 - 180)


class Cerebro:
    def __init__(self, motor: Motor, mapa: Mapa, habitos: Habitos, historico: Historico, nivel: Nivel,
                 personalidade: Personalidade, rng: np.random.Generator):
        self.motor, self.mapa, self.h, self.hist = motor, mapa, habitos, historico
        self.nivel, self.p, self.rng = nivel, personalidade, rng
        self.dinheiro = arsenal.DINHEIRO_INICIAL
        self.arma, self.colete, self.bombas = 1, False, set()

    # --- começo da rodada ---

    def preparar(self, e: Estado) -> None:
        self.papel = ATACA if e.jogador_ataca else DEFENDE
        inicio = self.mapa.coisas["T" if e.jogador_ataca else "D"][0]
        self.crenca = Crenca(self.h, self.papel, self.mapa.zona_da_casa[inicio], self.nivel.raciocinio)
        lista = opcoes(self.mapa, self.h, self.crenca, self.papel, self.p)
        self.plano, self.teste = escolher(lista, self.hist, self.papel, self.p, self.nivel.raciocinio, self.rng)
        self.opcoes = [dict(chave=o.chave, nome=o.nome, nota=round(o.valor, 3), media=round(o.media, 3), vezes=round(o.vezes, 1)) for o in lista]
        self.sitio_previsto = self.crenca.sitio()
        self.plano_inicial, self.nome_inicial = self.plano.chave, self.plano.nome  # o plano pode mudar no meio
        self.diario = [[0.0, self._abertura()]]
        self._comprar(e)
        self.rota, self.meta, self.fase, self.espera = [], None, "ir", 0.0
        self.contato = -99.0  # quando viu ou ouviu você pela última vez
        self.ouvidos, self.antes, self.presa, self.lance = e.ouviu, (e.rx, e.ry), 0.0, -99.0
        self.lado, self.troca, self.usou, self.vendo = 1, 0.0, False, False
        self.vigia, self.cobertura, self.ultimo, self.minha_bomba = None, None, None, False
        self.previsoes, self.vida_antes = [], 100

    def _abertura(self) -> str:
        texto = f"{self.plano.nome}: {self.plano.porque}."
        return texto + (" Estou testando este plano." if self.teste else "")

    def _comprar(self, e: Estado) -> None:
        """Compra com o próprio dinheiro, pelas mesmas regras que valem para você."""
        a, d = self.p.agressividade, self.dinheiro
        forte = 6 if d >= 4900 and a < 60 and self.rng.random() < .5 else 4 if a >= 50 else 5
        if self.arma < 4:
            for i in (forte, 5, 4):
                if d >= arsenal.POR_ID[i].preco:
                    self.arma, d = i, d - arsenal.POR_ID[i].preco
                    break
            else:
                barata = 3 if a < 60 else 2
                if self.arma == 1 and d >= arsenal.POR_ID[barata].preco and d < 2000:
                    self.arma, d = barata, d - arsenal.POR_ID[barata].preco
        if not self.colete and d >= arsenal.COLETE:
            self.colete, d = True, d - arsenal.COLETE
        # Granadas: a de fumaça vale mais contra quem fica parado de longe.
        for n, (_, _, _, preco, _) in enumerate(arsenal.BOMBAS, 1):
            if n not in self.bombas and d >= preco and self.rng.random() < .75:
                self.bombas.add(n)
                d -= preco
        self.dinheiro = d
        self.motor.equipar(self.arma, self.colete)

    def acabou(self, e: Estado) -> None:
        venceu = e.vencedor == 2
        self.dinheiro = min(arsenal.DINHEIRO_MAXIMO, self.dinheiro + (arsenal.PREMIO_VITORIA if venceu else arsenal.PREMIO_DERROTA)
                            + (arsenal.PREMIO_ABATE if e.jvida <= 1 else 0))
        if e.rvida <= 0:
            self.arma, self.colete, self.bombas = 1, False, set()

    def trocar_lado(self) -> None:
        self.dinheiro, self.arma, self.colete, self.bombas = arsenal.DINHEIRO_INICIAL, 1, False, set()

    # --- a cada instante ---

    def anotar(self, t: float, texto: str) -> None:
        if self.diario[-1][1] != texto:
            self.diario.append([round(t, 1), texto])

    def pensar(self, e: Estado, dt: float) -> None:
        if e.rvida <= 0 or e.fase == FIM_RODADA:
            return
        m, eu = self.mapa, (e.rx, e.ry)
        t = 100 - e.relogio / 35 if e.fase == VALENDO else 0.0
        if e.fase == COMPRA:
            self.motor.ordem(e.rx, e.ry, 0, e.rang)
            return
        self.casa = m.casa(*eu)
        # Percepção.
        self.crenca.passar(dt)
        if e.vendo:
            self.crenca.ver(m.zona(e.visto_x, e.visto_y))
            self.ultimo, self.contato = (e.visto_x, e.visto_y), t
        elif not e.cego:
            self.crenca.nao_ver(frozenset(c for c in m.visao[self.casa] if c == self.casa or diferenca(angulo(eu, m.mundo(c)), e.rang) < CAMPO))
        if e.ouviu != self.ouvidos:
            self.ouvidos = e.ouviu
            self.crenca.ouvir(e.ox, e.oy)
            if not e.vendo:
                self.ultimo, self.contato = (e.ox, e.oy), t
                self.anotar(t, f"Ouvi você perto de {m.zonas[m.zona(e.ox, e.oy)][0]}.")
        zonas = self.crenca.zonas()
        self.previsoes.append(int(zonas.argmax()))

        if e.vendo or (self.vendo and t - self.contato < .5):
            if not self.vendo:
                self.anotar(t, f"Vi você em {m.zonas[m.zona(*self.ultimo)][0]}.")
                self.vida_antes = e.rvida
            self.vendo = True
            self._lutar(e, eu, t, dt)
            return
        self.vendo = False
        self._decidir(e, eu, t, dt, zonas)

    def prontidao(self, zona: int) -> tuple[int, int]:
        """(quadros até atirar, erro de mira), se você aparecer nesta zona.

        Segue a lei de Hick-Hyman: o tempo de reação cresce com a surpresa, -log2(p).
        Onde ele esperava você, reage rápido e já está mirando; num caminho novo, demora mais.
        """
        surpresa = min(1.0, -math.log2(max(1e-6, float(self.crenca.zonas()[zona]))) / 4)
        return round(self.nivel.reacao * (.35 + .9 * surpresa)), round(self.nivel.erro * (.5 + .7 * surpresa))

    # --- luta ---

    def _lutar(self, e: Estado, eu, t, dt) -> None:
        m, alvo = self.mapa, self.ultimo
        d, frente = math.dist(eu, alvo), angulo(eu, alvo)
        fraco = e.rvida < 35 + 25 * (1 - self.p.agressividade / 100)
        arma = arsenal.POR_ID[self.arma]
        ideal = 260 if arma.chave in ("vespa", "p9") else 900 if arma.chave == "coral" else 520
        self.troca -= dt
        if self.troca <= 0:
            self.lado = -self.lado if self.rng.random() < .75 else self.lado
            self.troca = float(self.rng.uniform(.35, .9))
        # Anda de lado para ser alvo difícil; aproxima ou afasta conforme a arma e o jeito.
        aperto = 0 if abs(d - ideal) < 150 else 1 if d > ideal else -1
        if fraco:
            aperto = -1
        elif self.p.agressividade > 65:
            aperto = 1 if d > 200 else 0
        elif self.p.paciencia > 65 and self.plano.tipo in ("segurar", "cortar"):
            aperto = min(0, aperto)
        a = math.radians(frente)
        # Você ainda não virou para ele: fica parado, que a mira é melhor.
        if not fraco and e.rvida >= self.vida_antes and diferenca(e.jang, angulo(alvo, eu)) > 40:
            self.motor.ordem(e.rx, e.ry, 0, frente)
            return
        for lado in (self.lado, -self.lado):
            dx = -math.sin(a) * lado * 80 + math.cos(a) * aperto * 60
            dy = math.cos(a) * lado * 80 + math.sin(a) * aperto * 60
            destino = (eu[0] + dx, eu[1] + dy)
            if m.reta_livre(eu, destino):
                break
            self.lado = -lado
        else:
            destino = eu
        if fraco and self.p.agressividade < 80:
            fuga = self._cobertura(alvo)
            if fuga:
                self._andar(eu, fuga, 1, frente)
                return
        if 1 in self.bombas and 260 < d < 700 and t - self.lance > 3 and self.rng.random() < .12:
            self._lancar(1, t)
        self.motor.ordem(*destino, 0, frente)

    def _cobertura(self, alvo):
        casa_alvo = self.mapa.casa(*alvo)
        perto = [c for c in self.mapa.livres if abs(c[0] - self.casa[0]) + abs(c[1] - self.casa[1]) <= 5 and casa_alvo not in self.mapa.visao[c]]
        return min(perto, key=lambda c: len(self.mapa.caminho(self.casa, c)), default=None) if perto else None

    def _lancar(self, n: int, t: float) -> None:
        self.bombas.discard(n)
        self.lance = t
        self.motor.lancar(n)
        self.anotar(t, f"Joguei {('uma explosiva', 'uma fumaça', 'um clarão')[n - 1]}.")

    # --- decisões ---

    def _decidir(self, e: Estado, eu, t, dt, zonas) -> None:
        m, a, p = self.mapa, self.p.agressividade / 100, self.p.paciencia / 100
        modo, resta = 0, e.relogio / 35
        ataca = not e.jogador_ataca
        bomba = m.casa(e.bx, e.by) if e.bomba == 1 else None

        # Bomba no chão muda tudo.
        if bomba and not ataca:
            longe = len(m.caminho(self.casa, bomba)) * LADO / (11 * 35)
            folga = e.btempo / 35 - 5 - longe
            if self.casa == bomba or math.dist(eu, (e.bx, e.by)) < 60:
                perigo = sum(zonas[z] for z in m.ligacoes[m.zona_da_casa[bomba]])
                if folga < 4 or perigo < .35 + .5 * a or t - self.contato > 3:
                    if 2 in self.bombas:
                        self._lancar(2, t)
                    self.anotar(t, "Desarmando a bomba.")
                    self.motor.ordem(e.rx, e.ry, USAR, self._olhar(eu, zonas))
                    return
            self.anotar(t, "Bomba plantada, vou até ela.")
            self._andar(eu, bomba, CORRER if folga < 12 or a > .5 else 0, None, zonas, e, t)
            return
        if bomba and ataca:
            if self.vigia is None:
                lugares = m.escondidas(bomba, (2, 9)) or [bomba]
                self.vigia = lugares[int(self.rng.integers(min(4, len(lugares))))]
                self.anotar(t, "Plantei. Agora vigio a bomba escondido.")
            self._andar(eu, self.vigia, CORRER, self._olhar(eu, zonas, (e.bx, e.by)), zonas, e, t)
            return

        # Plantar quando chega ao local certo.
        if ataca and self.plano.tipo in ("plantar", "enganar", "cacar"):
            if self.plano.tipo == "cacar" and resta < 45 and self.fase == "ir":
                self.fase, self.plano.sitio = "plantar", min("AB", key=lambda l: zonas[m.zona_da_casa[m.sitio(l)]])
                self.anotar(t, f"Não achei você. Vou plantar em {self.plano.sitio}.")
            if self.plano.tipo == "plantar" or self.fase == "plantar" or resta < 35:
                sitio = m.sitio(self.plano.sitio or "A")
                if math.dist(eu, m.mundo(sitio)) < 90:
                    if 2 in self.bombas and self.rng.random() < .5:
                        self._lancar(2, t)
                    self.anotar(t, f"Plantando em {self.plano.sitio}.")
                    self.motor.ordem(*m.mundo(sitio), USAR, self._olhar(eu, zonas))
                    return

        # Ouviu ou viu você há pouco: vai atrás ou segura o ângulo.
        recente = self.ultimo and t - self.contato < 2 + 5 * a
        if recente and self.rng.random() < .05 and t - self.lance > 4 and self.bombas - {2} and self._mirando(e, eu, 250, 800):
            self._lancar(3 if 3 in self.bombas else 1, t)
        if recente and a > .55 and resta > 40 and self.plano.tipo != "cortar":
            alvo = m.casa(*self.ultimo)
            if alvo != self.casa:
                self.anotar(t, "Vou atrás de você.")
                self._andar(eu, alvo, CORRER, None, zonas, e, t)
                return

        meta = self._meta(e, t, zonas, resta)
        if meta == self.casa and math.dist(eu, m.mundo(meta)) < 30:
            self.espera += dt
            recarrega = RECARREGAR if t - self.contato > 3 else 0
            self.motor.ordem(*m.mundo(meta), recarrega, self._olhar(eu, zonas))
            self._chegou(e, t, zonas, resta)
            return
        # Corre para chegar antes de você; só anda em silêncio no fim, se você pode estar perto.
        perto = sum(zonas[z] for z in m.ligacoes[m.zona_da_casa[self.casa]])
        falta = len(m.caminho(self.casa, meta))
        modo = 0 if falta <= 5 and perto > .3 + .6 * a and resta > 30 and t > 8 else CORRER
        self._andar(eu, meta, modo, None, zonas, e, t)

    def _meta(self, e, t, zonas, resta):
        """A casa para onde o plano manda ir agora."""
        m, pl = self.mapa, self.plano
        if self.meta is not None:
            return self.meta
        if pl.tipo in ("segurar", "cortar"):
            alvo = m.sitio(pl.sitio) if pl.sitio else m.centro_da_zona(pl.zona)
            if self.p.paciencia > 40 or pl.tipo == "cortar":
                lugares = m.escondidas(alvo, (4, 12))
                # Só vale tocaia que ele alcança antes de você.
                lugares = [c for c in lugares if len(m.caminho(self.casa, c)) < 30] or [alvo]
                self.meta = lugares[int(self.rng.integers(min(5, len(lugares))))]
            else:
                self.meta = alvo
        elif pl.tipo == "avancar":
            self.meta = m.centro_da_zona(pl.zona)
        elif pl.tipo == "plantar" or self.fase == "plantar" or resta < 35:
            sitio = m.sitio(pl.sitio or "A")
            if pl.rota and self.fase == "ir":
                meio = pl.rota[len(pl.rota) // 2]
                if self.casa == meio or len(m.caminho(self.casa, sitio)) < len(pl.rota) // 2:
                    self.fase = "plantar"
                else:
                    return meio
            return sitio
        elif pl.tipo == "enganar":
            self.meta = m.centro_da_zona(pl.zona)
            caminho = m.caminho(self.casa, self.meta)
            self.meta = caminho[max(0, int(len(caminho) * .7))]
        else:
            self.meta = m.centro_da_zona(pl.zona)
        return self.meta

    def _chegou(self, e, t, zonas, resta) -> None:
        """Está no lugar. Fica, muda ou passa para a próxima parte do plano?"""
        m, p = self.mapa, self.p.paciencia / 100
        if self.plano.tipo == "enganar" and self.fase == "ir":
            self.fase, self.meta = "plantar", None
            self.anotar(t, f"Fiz barulho aqui. Agora corro para o {self.plano.sitio}.")
            return
        if self.plano.tipo == "cacar" and self.espera > 2 + 4 * p:
            self.espera, self.meta = 0.0, m.centro_da_zona(int(zonas.argmax()))
            return
        if self.plano.tipo in ("segurar", "cortar", "avancar"):
            sitio = self.crenca.sitio()
            i = int(sitio.argmax())
            if self.espera > 1.5 and sitio[i] > .66 + .2 * p and self.plano.sitio != "AB"[i]:
                self.plano.sitio, self.plano.tipo, self.meta, self.espera = "AB"[i], "segurar", None, 0.0
                self.anotar(t, f"Você deve estar indo para o {'AB'[i]} ({sitio[i]:.0%}). Vou para lá.")
            elif self.espera > 6 + 22 * p:
                z = int(zonas.argmax())
                self.meta, self.espera = m.centro_da_zona(z), 0.0
                self.anotar(t, f"Demorou demais. Vou procurar em {m.zonas[z][0]}.")

    # --- andar e olhar ---

    def _andar(self, eu, casa, modo, olhar=None, zonas=None, e=None, t=0.0) -> None:
        """Vai até a casa pelo caminho mais curto, cortando em linha reta quando dá."""
        m = self.mapa
        if math.dist(eu, self.antes) > 25:
            self.antes, self.presa = eu, t
        elif t - self.presa > 1.5:  # empacou numa quina
            self.presa = t
            vizinhas = [v for v, _ in m.vizinhas(self.casa)]
            if vizinhas:
                self.motor.ordem(*m.mundo(vizinhas[int(self.rng.integers(len(vizinhas)))]), modo, angulo(eu, m.mundo(casa)))
                return
        caminho = m.caminho(self.casa, casa)
        ponto = m.mundo(caminho[min(1, len(caminho) - 1)])
        for c in caminho[2:9]:
            if not m.reta_livre(eu, m.mundo(c)):
                break
            ponto = m.mundo(c)
        if olhar is None:
            frente = caminho[min(len(caminho) - 1, 6)]
            olhar = angulo(eu, m.mundo(frente)) if frente != self.casa else angulo(eu, ponto)
            if zonas is not None:  # vira para onde você pode aparecer, se der para ver
                melhor, massa = self._setor(eu, zonas)
                if massa > .3 and diferenca(melhor, olhar) < 110:
                    olhar = melhor
        self.motor.ordem(*ponto, modo, olhar)

    def _setor(self, eu, zonas) -> tuple[float, float]:
        """Direção com mais chance de você estar, entre o que dá para ver, e essa chance."""
        m = self.mapa
        massa = np.zeros(24)
        for c in m.visao[self.casa]:
            if c != self.casa:
                z = m.zona_da_casa[c]
                massa[int(angulo(eu, m.mundo(c)) // 15) % 24] += zonas[z] / len(self.crenca.casas[z])
        suave = massa + .6 * (np.roll(massa, 1) + np.roll(massa, -1))
        i = int(suave.argmax())
        return i * 15 + 7.5, float(massa.sum())

    def _olhar(self, eu, zonas, alem=None) -> float:
        """Parado, vigia o lado por onde você deve aparecer."""
        melhor, massa = self._setor(eu, zonas)
        if massa > .02:
            return melhor
        # Nada à vista: olha para o próximo passo do caminho até a zona mais provável.
        m = self.mapa
        destino = m.centro_da_zona(int(zonas.argmax()))
        caminho = m.caminho(self.casa, destino)
        visiveis = [c for c in caminho if c in m.visao[self.casa] and c != self.casa]
        if visiveis:
            return angulo(eu, m.mundo(visiveis[-1]))
        return angulo(eu, alem) if alem else melhor

    def _mirando(self, e, eu, minimo, maximo) -> bool:
        return minimo < math.dist(eu, self.ultimo) < maximo and diferenca(angulo(eu, self.ultimo), e.rang) < 14
