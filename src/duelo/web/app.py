"""A central do Duelo: escolher a partida, ver o que a IA aprendeu e rever rodadas."""

import subprocess
import sys
import threading
from dataclasses import asdict
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .. import analise, mapa
from ..dados import Banco
from ..jogo import NIVEIS
from ..plano import ATITUDES

ESTATICO = Path(__file__).parent / "static"
RESOLUCOES = ("800X600", "1024X768", "1280X720", "1600X900", "1920X1080")


class Botoes(BaseModel):
    agressividade: int = Field(50, ge=0, le=100)
    paciencia: int = Field(50, ge=0, le=100)
    curiosidade: int = Field(35, ge=0, le=100)
    memoria: int = Field(12, ge=2, le=60)


class Pedido(BaseModel):
    mapa: str = "duna"
    nivel: str = "veterano"
    atitude: str = "cauteloso"
    personalidade: Botoes = Botoes()
    papel: int = Field(2, ge=0, le=2)
    rodadas: int = Field(10, ge=2, le=30)
    resolucao: str = "1280X720"
    tela_cheia: bool = False
    sensibilidade: float = Field(1.5, ge=.1, le=8)


class QualMapa(BaseModel):
    mapa: str


def criar(banco: Banco | None = None, abrir=subprocess.Popen) -> FastAPI:
    app, banco, trava = FastAPI(title="Duelo"), banco or Banco(), threading.Lock()
    jogo = {"processo": None, "antes": 0, "log": None}

    def mapa_valido(chave: str) -> str:
        if chave not in mapa.CHAVES:
            raise HTTPException(404, "Mapa desconhecido.")
        return chave

    def situacao() -> dict:
        p = jogo["processo"]
        rodando = p is not None and p.poll() is None
        erro = None
        if p is not None and not rodando and p.returncode not in (0, None):
            texto = Path(jogo["log"]).read_text(errors="replace").strip().splitlines() if jogo["log"] else []
            erro = texto[-1] if texto else "O jogo fechou com erro."
        partidas = banco.partidas()
        atual = partidas[0] if partidas and partidas[0]["id"] > jogo["antes"] else None
        return {"rodando": rodando, "erro": erro, "partida": atual, "rodadas": len(banco.rodadas(partida=atual["id"])) if atual else 0}

    @app.get("/api/inicio")
    def inicio():
        with trava:
            return {
                "mapas": [analise.resumo_do_mapa(mapa.carregar(c)) for c in mapa.CHAVES],
                "niveis": [{"chave": k, "nome": n.nome, "descricao": n.descricao} for k, n in NIVEIS.items()],
                "atitudes": [{"chave": k, "nome": n, "descricao": d, "personalidade": asdict(p)} for k, (n, p, d) in ATITUDES.items()],
                "resolucoes": RESOLUCOES, "escolha": banco.ler("escolha") or Pedido(personalidade=Botoes(**asdict(ATITUDES["cauteloso"][1]))).model_dump(),
                "reliquias": {c: banco.ler(f"reliquias:{c}", 0) for c in mapa.CHAVES}, "situacao": situacao()}

    @app.get("/api/situacao")
    def ver_situacao():
        with trava:
            return situacao()

    @app.post("/api/jogar")
    def jogar(p: Pedido):
        mapa_valido(p.mapa)
        if p.nivel not in NIVEIS or p.atitude not in ATITUDES or p.resolucao not in RESOLUCOES:
            raise HTTPException(422, "Escolha inválida.")
        with trava:
            if jogo["processo"] is not None and jogo["processo"].poll() is None:
                raise HTTPException(409, "Já tem uma partida aberta.")
            banco.gravar("escolha", p.model_dump())
            partidas = banco.partidas()
            jogo["antes"] = partidas[0]["id"] if partidas else 0
            jogo["log"] = str(Path(banco.caminho).with_name("ultima-partida.log"))
            with open(jogo["log"], "w") as log:
                jogo["processo"] = abrir([sys.executable, "-m", "duelo", "partida", "--banco", banco.caminho], stdout=log, stderr=log)
            return situacao()

    @app.post("/api/parar")
    def parar():
        with trava:
            if jogo["processo"] is not None and jogo["processo"].poll() is None:
                jogo["processo"].terminate()
            return {"ok": True}

    @app.get("/api/aprendido")
    def aprendido(mapa: str):
        with trava:
            memoria = (banco.ler("escolha") or {}).get("personalidade", {}).get("memoria", 12)
            return analise.aprendido(banco, mapa_valido(mapa), memoria)

    @app.get("/api/evolucao")
    def evolucao(mapa: str | None = None):
        with trava:
            return analise.evolucao(banco, mapa_valido(mapa) if mapa else None)

    @app.get("/api/partidas")
    def partidas():
        with trava:
            return [p for p in banco.partidas() if banco.rodadas(partida=p["id"])][:60]

    @app.get("/api/partidas/{numero}")
    def partida(numero: int):
        with trava:
            rodadas = analise.partida(banco, numero)
        if not rodadas:
            raise HTTPException(404, "Partida não encontrada.")
        return rodadas

    @app.post("/api/esquecer")
    def esquecer(q: QualMapa):
        with trava:
            banco.esquecer(mapa_valido(q.mapa))
        return {"ok": True}

    @app.post("/api/lembrar")
    def lembrar(q: QualMapa):
        with trava:
            banco.lembrar_tudo(mapa_valido(q.mapa))
        return {"ok": True}

    @app.get("/")
    def pagina():
        return FileResponse(ESTATICO / "index.html")

    @app.middleware("http")
    async def sem_pagina_velha(pedido, seguir):
        """O navegador confere se há versão nova, em vez de usar a página guardada depois de uma atualização."""
        resposta = await seguir(pedido)
        resposta.headers.setdefault("Cache-Control", "no-cache")
        return resposta

    app.mount("/", StaticFiles(directory=ESTATICO), name="static")
    return app


