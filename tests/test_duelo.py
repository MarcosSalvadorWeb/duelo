from pathlib import Path

import pytest

from duelo.agentes import Aleatorio, Cacador
from duelo.jogo import duelar
from duelo.mapa import ARMAS, MapaInvalido, gravar, ler

MAPAS = sorted((Path(__file__).parents[1] / "mapas").glob("*.txt"))


@pytest.mark.parametrize("texto, motivo", [
    ("###\n#1#\n###", "um 1 e um 2"),
    ("#####\n#1#2#\n#####", "caminho"),
    ("####\n#12.\n####", "borda"),
    ("####\n#12#\n###", "tamanho"),
    ("####\n#1X2\n####", "Use só"),
])
def test_recusa_mapa_ruim(texto, motivo):
    with pytest.raises(MapaInvalido, match=motivo):
        ler(texto)


@pytest.mark.parametrize("mapa", MAPAS, ids=lambda m: m.stem)
def test_mapas_do_projeto_sao_validos(mapa, tmp_path):
    assert gravar(ler(mapa.read_text(encoding="utf-8")), "plasma", tmp_path / "m.wad").stat().st_size > 500


@pytest.mark.parametrize("arma", ARMAS)
def test_nasce_com_a_arma_sorteada(arma):
    """Abre o jogo de verdade, nos dois lados."""
    r = duelar(MAPAS[-1], (Cacador(1), Aleatorio(1)), arma, segundos=6, semente=1)
    assert r["arma"] == arma and [j["SELECTED_WEAPON"] for j in r["jogadores"]] == [ARMAS[arma][2]] * 2


def test_cacador_vence_o_aleatorio():
    frags = [0, 0]
    for i, mapa in enumerate(MAPAS):
        r = duelar(mapa, (Cacador(i), Aleatorio(i)), segundos=40, semente=i)
        frags = [f + j["FRAGCOUNT"] for f, j in zip(frags, r["jogadores"])]
    assert frags[0] > frags[1]
