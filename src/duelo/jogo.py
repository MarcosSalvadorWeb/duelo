"""Liga o motor do DOOM com o nosso jogo dentro, manda ordens e lê o que acontece."""

import atexit
import shutil
import tempfile
from dataclasses import dataclass
from pathlib import Path

import vizdoom as vzd

from . import mapa as mapas

MOD = Path(__file__).parent / "mod/duelo.pk3"
COMPRA, VALENDO, FIM_RODADA, FIM_JOGO = range(4)
QUADROS = 35  # por segundo
MOTIVOS = {1: "abate", 2: "bomba explodiu", 3: "bomba desarmada", 4: "tempo esgotado"}
CAMPOS = ("fase rodada placar_jogador placar_rival relogio jx jy jang jvida rx ry rang rvida vendo bomba bx by btempo ouviu ox oy "
          "dinheiro jarma compras evento ev_tipo ev_valor reliquias vencedor motivo jogador_ataca rarma rusa jusa quadro cego "
          "jcorre visto_x visto_y acertos").split()
VARIAVEIS = [getattr(vzd.GameVariable, f"USER{i}") for i in range(1, len(CAMPOS) + 1)]
TECLAS = {
    "w": "+forward", "s": "+back", "a": "+moveleft", "d": "+moveright", "shift": "+speed", "space": "+jump", "ctrl": "+crouch",
    "mouse1": "+attack", "mouse2": "+altattack", "e": "+use", "r": "+reload", "b": "puke 920", "q": "weapprev",
    "mwheelup": "weapprev", "mwheeldown": "weapnext",
    **{str(n): f"puke 921 {n}; slot {n}" for n in range(1, 7)}, **{str(n): f"puke 921 {n}" for n in (7, 8, 9, 0)},
}


@dataclass
class Estado:
    fase: int; rodada: int; placar_jogador: int; placar_rival: int; relogio: int
    jx: int; jy: int; jang: int; jvida: int; rx: int; ry: int; rang: int; rvida: int
    vendo: int; bomba: int; bx: int; by: int; btempo: int; ouviu: int; ox: int; oy: int
    dinheiro: int; jarma: int; compras: int; evento: int; ev_tipo: int; ev_valor: int
    reliquias: int; vencedor: int; motivo: int; jogador_ataca: int; rarma: int; rusa: int
    jusa: int; quadro: int; cego: int; jcorre: int; visto_x: int; visto_y: int; acertos: int


@dataclass(frozen=True)
class Nivel:
    nome: str
    reacao: int  # quadros até atirar depois de ver
    erro: int  # centésimos de grau
    giro: int  # graus por quadro
    cadencia: int  # % da cadência da arma
    raciocinio: float  # 0 a 1: quanto usa bem o que aprendeu
    descricao: str


NIVEIS = {
    "recruta": Nivel("Recruta", 42, 1000, 4, 35, .5, "Demora a reagir e erra bastante."),
    "veterano": Nivel("Veterano", 20, 340, 7, 72, .85, "Reage como um bom jogador e usa o que aprendeu."),
    "elite": Nivel("Elite", 11, 180, 11, 95, 1.0, "Rápido, preciso e explora os seus hábitos."),
}


class Motor:
    """Uma partida. `janela=True` abre o jogo para uma pessoa; `False` serve para testes."""

    def __init__(self, mapa: mapas.Mapa, janela: bool = True, resolucao: str = "1280X720", tela_cheia: bool = False,
                 sensibilidade: float = 1.5, semente: int | None = None):
        self.mapa = mapa
        self._pasta = tempfile.TemporaryDirectory(prefix="duelo-")
        pasta = Path(self._pasta.name)
        wad = mapas.gravar(mapa, pasta / "mapa.wad")
        g = self.g = vzd.DoomGame()
        g.set_doom_game_path(str(Path(vzd.scenarios_path).parent / "freedoom2.wad"))
        g.set_doom_config_path(str(pasta / "duelo.ini"))
        g.set_doom_map(f"MAP{mapa.numero:02d}")
        if semente is not None:
            g.set_seed(semente)
        # Uma cópia na pasta temporária: o motor não aceita caminho com espaço.
        mod = Path(shutil.copy(MOD, pasta))
        g.add_game_args(f'-file {mod} {wad} +viz_nocheat 0 +sv_cheats 0 +am_cheat 0 +vid_fps 0 +con_notifytime 0 +cl_run 0 '
                        "+crosshair 0 +sv_noweaponspawn 0 +sv_infiniteammo 0 +movebob 0.18 +gl_vid_multisample 0 +screenblocks 12")
        g.set_screen_resolution(getattr(vzd.ScreenResolution, f"RES_{resolucao}"))
        g.set_render_hud(False)
        g.set_render_crosshair(False)
        g.set_render_messages(False)
        g.set_window_visible(janela)
        g.set_sound_enabled(janela)
        g.set_episode_timeout(0)
        g.set_console_enabled(False)
        self.botoes = [vzd.Button.MOVE_FORWARD, vzd.Button.MOVE_BACKWARD, vzd.Button.MOVE_LEFT, vzd.Button.MOVE_RIGHT, vzd.Button.SPEED,
                       vzd.Button.ATTACK, vzd.Button.USE, vzd.Button.RELOAD, vzd.Button.TURN_LEFT_RIGHT_DELTA, vzd.Button.LOOK_UP_DOWN_DELTA]
        if janela:  # o motor só obedece às teclas das ações listadas
            B = vzd.Button
            self.botoes += [B.JUMP, B.CROUCH, B.ALTATTACK, B.SELECT_NEXT_WEAPON, B.SELECT_PREV_WEAPON, *(getattr(B, f"SELECT_WEAPON{i}") for i in range(1, 7))]
        g.set_available_buttons(self.botoes)
        if janela:
            (pasta / "teclas.cfg").write_text("unbindall\nbind escape menu_main\n" + "".join(f'bind {t} "{c}"\n' for t, c in TECLAS.items()))
            g.add_game_args(f"+exec {pasta / 'teclas.cfg'}")
            g.add_game_args(f"+freelook 1 +mouse_sensitivity {sensibilidade:.2f} +fullscreen {int(tela_cheia)} +vid_vsync 1")
            g.set_mode(vzd.Mode.ASYNC_SPECTATOR)
        else:
            g.set_mode(vzd.Mode.PLAYER)
        self.janela = janela
        self._ordem = None
        g.init()
        atexit.register(self.fechar)

    def comecar(self, papel: int, rodadas: int, nivel: Nivel) -> None:
        """`papel`: 0 você ataca, 1 você defende, 2 troca na metade."""
        self.mandar(f"puke 902 {papel} {rodadas} {nivel.reacao} {nivel.erro}")
        self.mandar(f"puke 903 {nivel.giro} {nivel.cadencia} 1")

    def mandar(self, comando: str) -> None:
        self.g.send_game_command(comando)

    def ordem(self, x: int, y: int, modo: int, olhar: int) -> None:
        """Para onde andar e olhar. `modo`: 1 correr, 2 usar (plantar, desarmar), 4 recarregar."""
        nova = (int(x), int(y), int(modo), int(olhar) % 360)
        if nova != self._ordem:
            self._ordem = nova
            self.mandar("puke 900 %d %d %d %d" % nova)

    def equipar(self, arma: int, colete: bool) -> None:
        self.mandar(f"puke 901 {arma} {int(colete)} 0")

    def lancar(self, bomba: int) -> None:
        """1 explosiva, 2 fumaça, 3 clarão, na direção em que está olhando."""
        self.mandar(f"puke 901 0 -1 {bomba}")

    def estado(self) -> Estado:
        return Estado(*(int(self.g.get_game_variable(v)) for v in VARIAVEIS))

    def avancar(self, acao: list | None = None, quadros: int = 1) -> bool:
        """Passa o tempo. Devolve False quando a janela foi fechada."""
        try:
            if self.janela:
                self.g.advance_action(quadros)
            else:
                self.g.make_action(acao or [0] * len(self.botoes), quadros)
            return not self.g.is_episode_finished()
        except (vzd.ViZDoomUnexpectedExitException, vzd.ViZDoomErrorException, vzd.SignalException):
            return False

    def imagem(self):
        s = self.g.get_state()
        return None if s is None else s.screen_buffer

    def fechar(self) -> None:
        try:
            self.g.close()
        except Exception:
            pass
        self._pasta.cleanup()
        atexit.unregister(self.fechar)
