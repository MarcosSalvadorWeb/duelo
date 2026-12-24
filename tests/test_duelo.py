"""Mapas, memória, planos, banco, central e partidas de verdade no motor (sem janela)."""

import numpy as np
import pytest
from fastapi.testclient import TestClient

from duelo import analise, arsenal, mapa
from duelo.boneco import Boneco
from duelo.dados import Banco, para_rodada
from duelo.habitos import ATACA, DEFENDE, Crenca, Habitos, Rodada, zonas_visitadas
from duelo.jogo import NIVEIS
from duelo.partida import jogar
from duelo.plano import ATITUDES, Historico, Personalidade, escolher, opcoes
from duelo.web.app import criar


@pytest.fixture(params=mapa.CHAVES)
def m(request):
    return mapa.carregar(request.param)


def caminhada(m, letra, papel="T"):
    casas = m.caminho(m.coisas[papel][0], m.sitio(letra))
    pontos = [m.mundo(c) for c in casas]
    return pontos + [pontos[-1]] * 12


def rodada(m, letra, venceu=False, plano="x"):
    return Rodada(m.chave, ATACA, caminhada(m, letra), [], venceu, 1, plano, sitio="AB".index(letra) + 1)


# --- mapas ---

def test_mapas_sao_jogaveis(m):
    t, d = m.coisas["T"][0], m.coisas["D"][0]
    for letra in "AB":
        assert len(m.caminho(t, m.sitio(letra))) > 8
    assert len(m.coisas["r"]) == 5 and m.coisas["$"] and m.coisas["k"]
    assert d not in m.visao[t], "os dois não podem se ver no nascimento"


def test_quem_defende_chega_antes(m):
    t, d = m.coisas["T"][0], m.coisas["D"][0]
    assert all(len(m.caminho(d, m.sitio(l))) < len(m.caminho(t, m.sitio(l))) for l in "AB")


def test_toda_casa_tem_zona(m):
    assert set(m.zona_da_casa) == set(m.livres)
    assert set(m.zona_da_casa.values()) == set(range(len(m.zonas)))


@pytest.mark.parametrize("troca, erro", [(("T", "."), "um T"), (("T", "?"), "símbolos"), (("A", "."), "locais")])
def test_mapa_ruim_e_recusado(troca, erro):
    texto = (mapa.PASTA / "telhados.txt").read_text(encoding="utf-8")
    cabeca, grade = texto.split("\n\n")
    with pytest.raises(mapa.MapaInvalido, match=erro):
        mapa.ler(cabeca + "\n\n" + grade.replace(*troca))


# --- memória ---

def test_visitas_sempre_vizinhas(m):
    for letra in "AB":
        z = [v for v, _ in zonas_visitadas(m, caminhada(m, letra)[::3])]
        assert all(b in m.ligacoes[a] and a != b for a, b in zip(z, z[1:]))


def test_aprende_o_caminho(m):
    h = Habitos(m)
    antes = h.medir(rodada(m, "B"))
    for _ in range(6):
        h.aprender(rodada(m, "B"))
    depois = h.medir(rodada(m, "B"))
    assert antes["bits"] == pytest.approx(0)
    assert depois["bits"] > .5 and depois["acerto"] == 1
    assert h.chance_sitio(ATACA)[1] > .75


def test_muda_quando_voce_muda(m):
    h = Habitos(m, meia_vida=4)
    for letra in "BBBBBBBBAAAAAA":
        h.aprender(rodada(m, letra))
    assert h.chance_sitio(ATACA)[0] > .6


def test_probabilidades_somam_um(m):
    h = Habitos(m)
    h.aprender(rodada(m, "A"))
    for a in range(h.n):
        for z in m.ligacoes[a]:
            assert h.proxima(ATACA, a, z).sum() == pytest.approx(1)


def test_crenca_usa_so_o_que_viu(m):
    h = Habitos(m)
    c = Crenca(h, ATACA, m.zona_da_casa[m.coisas["T"][0]])
    for _ in range(40):
        c.passar(.25)
    espalhada = c.zonas().max()
    c.ver(3)
    assert c.zonas()[3] == pytest.approx(1) and espalhada < .5
    c.passar(3)
    c.nao_ver(frozenset(x for x, z in m.zona_da_casa.items() if z == 3))
    assert c.zonas()[3] < .3
    assert c.b.sum() == pytest.approx(1) and c.sitio().sum() == pytest.approx(1)


# --- planos ---

def test_plano_segue_o_seu_habito():
    m = mapa.carregar("duna")
    h = Habitos(m)
    for _ in range(8):
        h.aprender(rodada(m, "B"))
    c = Crenca(h, ATACA, m.zona_da_casa[m.coisas["T"][0]])
    notas = {o.chave: o.valor for o in opcoes(m, h, c, ATACA, Personalidade())}
    assert notas["segurar B"] > notas["segurar A"] + .2


def test_testa_coisas_novas_conforme_a_curiosidade():
    m = mapa.carregar("duna")
    h, hist, rng = Habitos(m), Historico(), np.random.default_rng(0)
    for _ in range(12):
        h.aprender(rodada(m, "B"))
        hist.anotar(ATACA, "segurar B", True)
    c = Crenca(h, ATACA, m.zona_da_casa[m.coisas["T"][0]])

    def testes(curiosidade):
        p = Personalidade(curiosidade=curiosidade)
        return sum(escolher(opcoes(m, h, c, ATACA, p), hist, ATACA, p, 1, rng)[1] for _ in range(300))

    pouco, muito = testes(0), testes(100)
    assert 0 < pouco < muito


# --- partidas no motor ---

@pytest.fixture(scope="module")
def jogado(tmp_path_factory):
    b = Banco(tmp_path_factory.mktemp("d") / "t.db")
    boneco = Boneco(sitio="B", semente=2)
    for i, (chave, atitude) in enumerate((("duna", "emboscador"), ("porto", "agressivo"), ("telhados", "imprevisivel"))):
        jogar(b, chave, "recruta", atitude, papel=2, rodadas=6, janela=False, humano=boneco, semente=i, resolucao="160X120")
    return b


def test_partidas_terminam_e_ficam_guardadas(jogado):
    for p in jogado.partidas():
        rodadas = jogado.rodadas(partida=p["id"])
        assert p["situacao"] == "terminada" and len(rodadas) == p["placar_jogador"] + p["placar_rival"]
        assert {r["papel"] for r in rodadas} == {ATACA, DEFENDE}
        for r in rodadas:
            assert len(r["trilha"]) == len(r["rival"]) > 3 and r["motivo"] in (1, 2, 3, 4)
            assert r["diario"][0][1].startswith(r["plano_nome"])


def test_rival_sai_do_lugar_e_luta(jogado):
    m = mapa.carregar("duna")
    for r in jogado.rodadas("duna"):
        assert len({m.casa(x, y) for x, y, *_ in r["rival"]}) > 3
    assert sum(r["extra"]["acertos"] for r in jogado.rodadas()) > 5


def test_memoria_e_refeita_do_banco(jogado):
    m = mapa.carregar("duna")
    h, _ = jogado.reconstruir(m, 12)
    outra = Habitos(m, 12)
    for l in jogado.rodadas("duna"):
        outra.aprender(para_rodada(l))
    assert np.allclose(h.t2[ATACA], outra.t2[ATACA]) and h.rodadas == outra.rodadas


def test_esquecer_e_recuperar(jogado):
    antes = analise.aprendido(jogado, "porto", 12)
    jogado.esquecer("porto")
    vazio = analise.aprendido(jogado, "porto", 12)
    assert vazio["rodadas"] == 0 and vazio["esquecidas"] == antes["rodadas"]
    jogado.lembrar_tudo("porto")
    assert analise.aprendido(jogado, "porto", 12) == antes


def test_central(jogado):
    abertos = []

    class Processo:
        returncode = None

        def __init__(self, comando, **_):
            abertos.append(comando)

        def poll(self):
            return self.returncode

        def terminate(self):
            self.returncode = Processo.returncode = 0

    web = TestClient(criar(jogado, abrir=Processo))
    inicio = web.get("/api/inicio").json()
    assert len(inicio["mapas"]) == 3 and len(inicio["niveis"]) == 3 and len(inicio["atitudes"]) == 4
    assert web.get("/api/aprendido?mapa=duna").json()["papeis"]["ataca"]["calor"]
    assert len(web.get("/api/evolucao").json()["pontos"]) == len(jogado.rodadas())
    numero = web.get("/api/partidas").json()[0]["id"]
    assert web.get(f"/api/partidas/{numero}").json()[0]["trilha"]
    assert web.post("/api/jogar", json=inicio["escolha"] | {"nivel": "elite"}).json()["rodando"]
    assert "partida" in abertos[0] and jogado.ler("escolha")["nivel"] == "elite"
    assert web.post("/api/jogar", json=inicio["escolha"]).status_code == 409
    web.post("/api/parar")
    assert web.get("/api/aprendido?mapa=lua").status_code == 404
    assert web.post("/api/jogar", json={"mapa": "duna", "rodadas": 999}).status_code == 422
    assert web.get("/").headers["cache-control"] == "no-cache"  # página nova aparece logo depois de atualizar


def test_opcoes_do_jogo():
    assert len(ATITUDES) == 4 and len(NIVEIS) == 3
    tipos = [a.tipo for a in arsenal.ARMAS]
    assert (tipos.count("pistola"), tipos.count("forte"), len(arsenal.BOMBAS)) == (3, 3, 3)


def test_cerebro_nao_espia_a_sua_posicao():
    """As coordenadas reais do jogador só existem no juiz (partida.py), nunca no cérebro."""
    import inspect

    from duelo import cerebro

    fonte = inspect.getsource(cerebro)
    assert "e.jx" not in fonte and "e.jy" not in fonte
