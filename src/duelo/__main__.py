"""`python -m duelo jogar` abre um duelo seu contra o Caçador."""

import argparse
import random
from pathlib import Path

from .agentes import Aleatorio, Cacador, Parado
from .jogo import duelar
from .mapa import ARMAS

MAPAS = Path(__file__).resolve().parents[2] / "mapas"
AGENTES = {"parado": Parado, "aleatorio": Aleatorio, "cacador": Cacador}


def main() -> None:
    p = argparse.ArgumentParser(prog="duelo")
    p.add_argument("comando", choices=["jogar", "medir"], help="jogar: você contra a IA; medir: IA contra IA")
    p.add_argument("--mapa", choices=sorted(m.stem for m in MAPAS.glob("*.txt")), help="sorteado se não informar")
    p.add_argument("--arma", choices=list(ARMAS), help="sorteada se não informar")
    p.add_argument("--contra", choices=list(AGENTES), default="cacador")
    p.add_argument("--segundos", type=int, default=120)
    p.add_argument("--rodadas", type=int, default=5)
    a = p.parse_args()

    placar = [0, 0]
    for rodada in range(a.rodadas):
        mapa = MAPAS / f"{a.mapa or random.choice([m.stem for m in MAPAS.glob('*.txt')])}.txt"
        primeiro = None if a.comando == "jogar" else Cacador(rodada)
        r = duelar(mapa, (primeiro, AGENTES[a.contra]()), a.arma, a.segundos)
        frags = [int(j["FRAGCOUNT"]) for j in r["jogadores"]]
        if frags[0] != frags[1]:
            placar[frags[1] > frags[0]] += 1
        print(f"\nRodada {rodada + 1}, {r['mapa']}, {r['arma']}: {frags[0]} a {frags[1]}. Placar: {placar[0]} a {placar[1]}")


if __name__ == "__main__":
    main()
