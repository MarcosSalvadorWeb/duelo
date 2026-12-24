"""A IA melhora por aprender com você? Compara a mesma IA com e sem memória.

O adversário é um boneco com hábitos conhecidos (vai quase sempre ao mesmo local pelo
mesmo caminho), reação de 0,3 s e giro limitado. Mede vitórias da IA e a qualidade da previsão ao longo das rodadas.

    python experimentos/medir_aprendizado.py [mapa] [nivel] [atitude] [partidas] [gosto] [mira]
"""

import math
import sys
import tempfile
from multiprocessing import Pool
from pathlib import Path

import numpy as np

from duelo import jogo
from duelo.boneco import Boneco
from duelo.dados import Banco
from duelo.partida import jogar

POR_PARTIDA = 10
# Mira fraca e uso total do que aprendeu: deixa a disputa equilibrada, para a diferença aparecer.
jogo.NIVEIS["medida"] = jogo.Nivel("Medida", 45, 1300, 4, 30, 1.0, "Só para o experimento.")


def serie(args):
    mapa, nivel, atitude, partidas, gosto, mira, aprende, semente = args
    with tempfile.TemporaryDirectory() as pasta:
        b = Banco(Path(pasta) / "t.db")
        boneco = Boneco(gosto, "AB"[semente % 2], mira, semente=semente)
        for i in range(partidas):
            jogar(b, mapa, nivel, atitude, papel=2, rodadas=POR_PARTIDA, janela=False, humano=boneco, semente=1000 * semente + i,
                  aprende=aprende, resolucao="160X120")
            if not aprende:
                b.esquecer(mapa)
        return [(r["papel"], 1 - r["venceu"], r["medida"].get("bits"), r["medida"].get("acerto"), r["medida"].get("acaso"),
                 r["medida"].get("sitio"), r["extra"]["onde"], r["motivo"], r["plano"].split(" ")[0], r["teste"]) for r in b.rodadas(mapa)]


if __name__ == "__main__":
    mapa, nivel, atitude, partidas, gosto, mira = (sys.argv[1:] + ["duna", "medida", "emboscador", "8", "0.85", "1.0"][len(sys.argv) - 1:])[:6]
    sementes = range(12)
    with Pool(2) as p:
        tarefas = [(mapa, nivel, atitude, int(partidas), float(gosto), float(mira), ap, s) for ap in (True, False) for s in sementes]
        tudo = p.map(serie, tarefas, chunksize=1)
    print(f"{mapa}, {nivel}, {atitude}, boneco repete o hábito em {float(gosto):.0%}")
    for nome, series in (("com memória", tudo[:12]), ("sem memória", tudo[12:])):
        r = [l for s in series for l in s]
        tarde = [l for s in series for l in s[len(s) // 3:]]
        for rotulo, l in ((f"{nome}, todas", r), (f"{nome}, depois do 1º terço", tarde)):
            v = np.mean([x[1] for x in l])
            media = lambda i: np.mean([x[i] for x in l if x[i] is not None])
            print(f"  {rotulo:38s} rodadas {len(l):4d}  IA vence {v:.1%} ± {1.96 * math.sqrt(v * (1 - v) / len(l)):.1%}  "
                  f"bits {media(2):+.2f}  acerto {media(3):.0%} (acaso {media(4):.0%})  local {media(5):.0%}  onde {media(6):.0%}")
        for papel in ("ataca", "defende"):
            l = [x for x in tarde if x[0] == papel]
            print(f"      boneco {papel}: IA vence {np.mean([x[1] for x in l]):.1%} de {len(l)};  motivos {[sum(x[7] == k for x in l) for k in (1, 2, 3, 4)]}")
            for tipo in sorted({x[8] for x in l}):
                t = [x for x in l if x[8] == tipo]
                print(f"          {tipo:10s} {len(t):4d} vezes, IA vence {np.mean([x[1] for x in t]):.0%}")
