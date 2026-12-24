"""Uma partida entre dois jogadores, cada um num processo do ViZDoom."""

import multiprocessing as mp
import random
import socket
import tempfile
from pathlib import Path

import vizdoom as vzd

from .mapa import ARMAS, gravar, ler

BOTOES = [vzd.Button.ATTACK, vzd.Button.MOVE_FORWARD, vzd.Button.MOVE_BACKWARD,
          vzd.Button.MOVE_LEFT, vzd.Button.MOVE_RIGHT, vzd.Button.TURN_LEFT_RIGHT_DELTA]
VARIAVEIS = [vzd.GameVariable.HEALTH, vzd.GameVariable.FRAGCOUNT, vzd.GameVariable.DEATHCOUNT, vzd.GameVariable.HITCOUNT,
             vzd.GameVariable.DAMAGECOUNT, vzd.GameVariable.SELECTED_WEAPON_AMMO, vzd.GameVariable.SELECTED_WEAPON,
             vzd.GameVariable.POSITION_X, vzd.GameVariable.POSITION_Y]
QUADROS_POR_DECISAO = 4  # o jogo roda a 35 quadros por segundo: ~9 decisões por segundo


def _porta_livre() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _criar(wad: Path, numero: int, porta: int, humano: bool, segundos: int, semente: int) -> vzd.DoomGame:
    jogo = vzd.DoomGame()
    jogo.set_doom_scenario_path(str(wad))
    jogo.set_doom_map("map01")
    jogo.set_available_buttons(BOTOES)
    jogo.set_available_game_variables(VARIAVEIS)
    jogo.set_labels_buffer_enabled(True)
    jogo.set_screen_resolution(vzd.ScreenResolution.RES_800X600 if humano else vzd.ScreenResolution.RES_160X120)
    jogo.set_window_visible(humano)
    jogo.set_render_hud(humano)
    jogo.set_mode(vzd.Mode.ASYNC_SPECTATOR if humano else vzd.Mode.PLAYER)
    jogo.set_seed(semente)
    if numero == 0:
        jogo.add_game_args(f"-host 2 -port {porta} -deathmatch +timelimit {segundos / 60:.2f} "
                           "+sv_forcerespawn 1 +sv_weaponstay 1 +sv_itemrespawn 1 +sv_noautoaim 1 +sv_respawnprotect 1 +sv_nocrouch 1")
    else:
        jogo.add_game_args(f"-join 127.0.0.1 -port {porta}")
    jogo.add_game_args(f"+name Jogador{numero + 1} +colorset {numero * 3}")
    jogo.init()
    return jogo


def _jogador(numero, wad, porta, agente, segundos, semente, saida):
    try:
        jogo = _criar(wad, numero, porta, agente is None, segundos, semente)
        while not jogo.is_episode_finished():
            if jogo.is_player_dead():
                jogo.respawn_player()
                continue
            if agente is None:
                jogo.advance_action()
                continue
            estado = jogo.get_state()
            if estado is None:
                break
            jogo.make_action(agente.agir(estado), QUADROS_POR_DECISAO)
        v = {x.name: jogo.get_game_variable(x) for x in VARIAVEIS}
        jogo.close()
        saida.put((numero, v))
    except Exception as e:  # o outro processo precisa saber que este caiu
        saida.put((numero, {"erro": f"{type(e).__name__}: {e}"}))


def duelar(mapa: Path, agentes: tuple, arma: str | None = None, segundos: int = 60, semente: int | None = None) -> dict:
    """Joga um duelo. `agentes` são dois objetos com `agir(estado)`; None é uma pessoa no teclado."""
    rng = random.Random(semente)
    arma = arma or rng.choice(list(ARMAS))
    if sum(a is None for a in agentes) and agentes[0] is not None:
        raise ValueError("A pessoa precisa ser o primeiro jogador.")
    ctx = mp.get_context("spawn")
    with tempfile.TemporaryDirectory() as pasta:
        wad = gravar(ler(mapa.read_text(encoding="utf-8")), arma, Path(pasta) / "duelo.wad")
        saida, porta = ctx.Queue(), _porta_livre()
        processos = [ctx.Process(target=_jogador, args=(i, wad, porta, a, segundos, rng.randrange(2**31), saida))
                     for i, a in enumerate(agentes)]
        for p in processos:
            p.start()
        try:
            resultado = dict(saida.get(timeout=segundos * 3 + 60) for _ in processos)
        finally:
            for p in processos:
                p.join(5)
                if p.is_alive():
                    p.kill()
    for r in resultado.values():
        if "erro" in r:
            raise RuntimeError(r["erro"])
    return {"mapa": mapa.stem, "arma": arma, "jogadores": [resultado[0], resultado[1]]}
