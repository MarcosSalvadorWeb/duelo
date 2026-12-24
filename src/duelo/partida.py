"""Uma partida inteira: liga o motor, o cérebro e o banco."""

from dataclasses import asdict

import numpy as np

from . import mapa as mapas
from .cerebro import Cerebro
from .dados import Banco
from .habitos import ATACA, PASSO, Rodada
from .jogo import COMPRA, FIM_JOGO, FIM_RODADA, NIVEIS, QUADROS, VALENDO, Motor
from .plano import ATITUDES, Personalidade


def sitio_da_rodada(m: mapas.Mapa, papel: str, trilha, e) -> int:
    """Para onde você foi: onde plantou ou, sem bomba, o local perto do qual ficou mais tempo."""
    if papel == ATACA and e.bomba:
        return 1 if m.zona(e.bx, e.by) == m.zona_da_casa[m.sitio("A")] else 2
    a, b = (m.zona_da_casa[m.sitio(l)] for l in "AB")
    zonas = [m.zona(*p) for p in trilha]
    if papel == ATACA:
        chegou = [z for z in zonas if z in (a, b)]
        if chegou:
            return 1 if chegou[-1] == a else 2
        # Não chegou, mas dá para saber aonde ia se já estava bem mais perto de um deles.
        da, db = (len(m.caminho(m.casa(*trilha[-1]), m.sitio(l))) for l in "AB")
        return 1 if da < .6 * db else 2 if db < .6 * da else 0
    perto_a, perto_b = m.ligacoes[a], m.ligacoes[b]
    na, nb = sum(z in perto_a and z not in perto_b for z in zonas), sum(z in perto_b and z not in perto_a for z in zonas)
    return 0 if na == nb else 1 if na > nb else 2


def jogar(banco: Banco, chave_mapa: str = "duna", nivel: str = "veterano", atitude: str = "cauteloso",
          personalidade: Personalidade | None = None, papel: int = 2, rodadas: int = 10, janela: bool = True,
          humano=None, semente: int | None = None, aprende: bool = True, **motor) -> int:
    """Joga até o fim e devolve o número da partida. `humano` joga no seu lugar (só em testes)."""
    pers = personalidade or ATITUDES[atitude][1]
    m, n, rng = mapas.carregar(chave_mapa), NIVEIS[nivel], np.random.default_rng(semente)
    habitos, historico = banco.reconstruir(m, pers.memoria)
    partida = banco.nova_partida(chave_mapa, nivel, atitude, asdict(pers), papel, rodadas)
    jogo = Motor(m, janela=janela, semente=semente, **motor)
    cerebro = Cerebro(jogo, m, habitos, historico, n, pers, rng)
    jogo.mandar(f"puke 904 {banco.ler(f'reliquias:{chave_mapa}', 0)}")
    jogo.comecar(papel, rodadas, n)
    rodada, quadro, fase, trilha, rival, proximo, e, reacao = 0, 0, -1, [], [], 0.0, None, None
    situacao = "interrompida"
    try:
        while True:
            vivo = jogo.avancar(humano.agir(e, m) if humano and e else None, quadros=4 if janela else 2)
            if not vivo:
                break
            e = jogo.estado()
            if e.rodada == 0:
                continue
            if e.rodada != rodada:
                if papel == 2 and rodada and e.rodada == rodadas // 2 + 1:
                    cerebro.trocar_lado()
                rodada, trilha, rival, proximo = e.rodada, [], [], 0.0
                jogo._ordem = None
                cerebro.preparar(e)
                if humano:
                    humano.preparar(e, m, jogo)
            dt, quadro = (e.quadro - quadro) / QUADROS, e.quadro
            if e.fase in (COMPRA, VALENDO) and dt > 0:
                cerebro.pensar(e, min(dt, .5))
                if not e.vendo and e.fase == VALENDO:  # papel de juiz: o cérebro não recebe esta posição
                    pronto = cerebro.prontidao(m.zona(e.jx, e.jy))
                    if pronto != reacao:
                        reacao = pronto
                        jogo.mandar(f"puke 905 {pronto[0]} {pronto[1]}")
            if e.fase == VALENDO:
                proximo -= dt
                if proximo <= 0 and e.jvida > 1:
                    trilha.append((e.jx, e.jy))
                    rival.append((e.rx, e.ry, int(e.rvida > 0), int(e.vendo > 0), cerebro.previsoes[-1] if cerebro.previsoes else -1))
                    proximo += PASSO
            if e.fase == FIM_RODADA and fase != FIM_RODADA:
                cerebro.acabou(e)
                r = Rodada(chave_mapa, cerebro.papel, trilha, rival, e.vencedor == 1, e.motivo, cerebro.plano_inicial, 0, e.compras)
                r.sitio = sitio_da_rodada(m, r.papel, trilha, e)
                certas = [ponto[4] == m.zona(*p) for p, ponto in zip(trilha, rival) if not ponto[3] and ponto[4] >= 0]
                r.extra = dict(vida=e.jvida, vida_rival=e.rvida, acertos=e.acertos, bomba=[e.bx, e.by] if e.bomba else None,
                               segundos=len(trilha) * PASSO, previsto=[round(float(v), 3) for v in cerebro.sitio_previsto],
                               onde=float(np.mean(certas)) if certas else None, arma_rival=e.rarma)
                medida = habitos.medir(r) if trilha else {}
                cerebro.diario.append([round(len(trilha) * PASSO, 1), fecho(m, r, cerebro)])
                banco.nova_rodada(partida, rodada, r, plano_nome=cerebro.nome_inicial, teste=int(cerebro.teste),
                                  diario=cerebro.diario, opcoes=cerebro.opcoes, medida=medida)
                if aprende and trilha:
                    habitos.aprender(r)
                    historico.anotar(r.papel, r.estrategia, not r.venceu)
                banco.placar(partida, e.placar_jogador, e.placar_rival, "jogando")
                banco.gravar(f"reliquias:{chave_mapa}", e.reliquias)
            fase = e.fase
            if fase == FIM_JOGO:
                situacao = "terminada"
                if janela:
                    jogo.avancar(quadros=4 * QUADROS)
                break
    finally:
        banco.placar(partida, e.placar_jogador if e else 0, e.placar_rival if e else 0, situacao)
        jogo.fechar()
    return partida


def fecho(m: mapas.Mapa, r: Rodada, c: Cerebro) -> str:
    """O que ele conclui da rodada, em uma ou duas frases."""
    como = {1: "por abate", 2: "com a bomba explodindo", 3: "com a bomba desarmada", 4: "no relógio"}[r.motivo]
    texto = f"{'Perdi' if r.venceu else 'Ganhei'} {como}."
    if r.sitio:
        letra, chance = "AB"[r.sitio - 1], c.sitio_previsto[r.sitio - 1]
        verbo = "foi ao" if r.papel == ATACA else "ficou mais perto do"
        texto += f" Você {verbo} {letra}; eu dava {chance:.0%} para isso no começo."
    return texto
