"""Transforma a memória da IA em coisas que dá para ler: frases, mapas e curvas."""

import numpy as np

from . import arsenal
from .dados import Banco
from .habitos import ATACA, DEFENDE, PASSO, Habitos, zonas_visitadas
from .jogo import MOTIVOS
from .mapa import CHAVES, Mapa, carregar


def resumo_do_mapa(m: Mapa) -> dict:
    return dict(chave=m.chave, nome=m.nome, descricao=m.descricao, linhas=m.linhas, lado=96, zonas=[dict(nome=n, x=x, y=y) for n, x, y in m.zonas],
                A=m.sitio("A"), B=m.sitio("B"), T=m.coisas["T"][0], D=m.coisas["D"][0], reliquias=len(m.coisas["r"]))


def aprendido(banco: Banco, chave: str, memoria: float) -> dict:
    m = carregar(chave)
    linhas = banco.rodadas(chave, banco.desde(chave))
    h, hist = banco.reconstruir(m, memoria)
    saida = {"rodadas": len(linhas), "esquecidas": len(banco.rodadas(chave)) - len(linhas), "papeis": {}}
    for papel in (ATACA, DEFENDE):
        suas = [l for l in linhas if l["papel"] == papel]
        calor = {}
        for i, l in enumerate(suas):
            peso = h.esquece ** (len(suas) - 1 - i)
            for p in l["trilha"]:
                c = m.casa(*p)
                calor[c] = calor.get(c, 0) + peso
        teto = max(calor.values(), default=1)
        planos = {}
        for l in suas:
            p = planos.setdefault(l["plano"], dict(nome=l["plano_nome"], vezes=0, vitorias=0, testes=0, ultima=0))
            p["vezes"] += 1
            p["vitorias"] += 1 - l["venceu"]
            p["testes"] += l["teste"]
            p["ultima"] = l["id"]
        for chave_plano, p in planos.items():
            v, d = hist.de(papel, chave_plano)
            p["agora"] = round((v + 1) / (v + d + 2), 3)
        saida["papeis"][papel] = dict(
            rodadas=len(suas), calor=[[*c, round(v / teto, 3)] for c, v in calor.items()], setas=setas(m, h, papel),
            frases=frases(m, h, papel, suas), planos=sorted(planos.values(), key=lambda p: -p["vezes"]),
            sitio=[round(float(v), 3) for v in h.chance_sitio(papel)])
    return saida


def setas(m: Mapa, h: Habitos, papel: str) -> list[dict]:
    """O passo mais comum a partir de cada zona, com a chance e quantas vezes foi visto."""
    lista = []
    for z in range(h.n):
        n = h.t1[papel][z]
        if n.sum() >= 1:
            j = int(n.argmax())
            p = (n[j] + 1.5 * h.p0[z, j]) / (n.sum() + 1.5)
            lista.append({"de": z, "para": j, "chance": round(float(p), 3), "vezes": round(float(n[j]), 1)})
    return lista


def frases(m: Mapa, h: Habitos, papel: str, linhas: list[dict]) -> list[str]:
    nome = lambda z: m.zonas[z][0]
    if len(linhas) < 2:
        return []
    saida = []
    com_sitio = [l for l in linhas if l["sitio"]]
    if com_sitio:
        p = h.chance_sitio(papel)
        i = int(p.argmax())
        verbo = "Atacando, você vai ao local" if papel == ATACA else "Defendendo, você fica mais perto do local"
        vezes = sum(l["sitio"] == i + 1 for l in com_sitio)
        if p[i] > .57:
            saida.append(f"{verbo} {'AB'[i]}: foi assim em {vezes} de {len(com_sitio)} rodadas, e ele aposta {p[i]:.0%} na próxima.")
        else:
            saida.append(f"{'Atacando' if papel == ATACA else 'Defendendo'}, você divide bem entre A e B. Ele ainda não sabe qual esperar.")
    rotas = {}
    for l in linhas:
        z = [v for v, _ in zonas_visitadas(m, l["trilha"])][:4]
        if len(z) >= 3:
            rotas[tuple(z)] = rotas.get(tuple(z), 0) + 1
    if rotas:
        r, n = max(rotas.items(), key=lambda k: k[1])
        if n >= 2:
            saida.append(f"Começo preferido: {', '.join(nome(z) for z in r)} ({n} de {len(linhas)} rodadas).")
    fortes = [s for s in setas(m, h, papel) if s["vezes"] >= 2 and s["chance"] > .6 and (h.p0[s["de"]] > 0).sum() > 1]
    for s in sorted(fortes, key=lambda s: -s["chance"] * s["vezes"])[:3]:
        saida.append(f"De {nome(s['de'])}, você segue para {nome(s['para'])} em {s['chance']:.0%} das vezes.")
    ocupa = h.segundos[papel]
    if ocupa.sum():
        z = int(ocupa.argmax())
        saida.append(f"Você passa {ocupa[z] / ocupa.sum():.0%} do tempo em {nome(z)}.")
    compras = np.array([sum(l["compras"] >> i & 1 for l in linhas) for i in range(10)])
    if compras[1:7].sum():
        i = int(compras[1:7].argmax()) + 1
        saida.append(f"Arma que você mais compra: {arsenal.POR_ID[i].nome} ({compras[i]} vezes).")
    return saida


def evolucao(banco: Banco, chave: str | None, janela: int = 10) -> dict:
    """Curvas por rodada. A previsão é sempre medida antes de a IA aprender com a rodada."""
    linhas = [l for l in banco.rodadas(chave) if l["medida"]]
    pontos, desde = [], {c: banco.desde(c) for c in CHAVES}
    for i, l in enumerate(linhas):
        recentes = linhas[max(0, i - janela + 1): i + 1]

        def media(f):
            v = [f(r) for r in recentes if f(r) is not None]
            return round(float(np.mean(v)), 3) if v else None

        pontos.append(dict(id=l["id"], n=i + 1, mapa=l["mapa"], papel=l["papel"], plano=l["plano_nome"], teste=l["teste"], venceu=l["venceu"],
                           motivo=MOTIVOS.get(l["motivo"], ""), acerto=media(lambda r: r["medida"].get("acerto")), acaso=media(lambda r: r["medida"].get("acaso")),
                           vitorias=media(lambda r: 1 - r["venceu"]), onde=media(lambda r: r["extra"].get("onde")), esquecida=l["id"] <= desde[l["mapa"]]))
    return {"janela": janela, "pontos": pontos}


def partida(banco: Banco, numero: int) -> list[dict]:
    m, saida = None, []
    for l in banco.rodadas(partida=numero):
        m = m or carregar(l["mapa"])
        saida.append({k: l[k] for k in ("id", "n", "papel", "venceu", "sitio", "plano_nome", "teste", "trilha", "rival", "diario", "opcoes", "medida", "extra")}
                     | {"motivo": MOTIVOS.get(l["motivo"], ""), "passo": PASSO})
    return saida


