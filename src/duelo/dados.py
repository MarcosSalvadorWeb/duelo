"""Guarda as partidas em SQLite. O que a IA sabe é sempre refeito a partir daqui,
então mudar a memória ou recomeçar do zero não estraga nada do histórico."""

import json
import os
import sqlite3
import time
from pathlib import Path

from .habitos import Habitos, Rodada
from .mapa import Mapa
from .plano import Historico

ESQUEMA = """
create table if not exists partidas(
  id integer primary key, quando real, mapa text, nivel text, atitude text, personalidade text, papel integer,
  rodadas integer, placar_jogador integer default 0, placar_rival integer default 0, situacao text default 'jogando');
create table if not exists rodadas(
  id integer primary key, partida integer references partidas(id), n integer, quando real, mapa text, papel text,
  venceu integer, motivo integer, sitio integer, compras integer, plano text, plano_nome text, teste integer,
  trilha text, rival text, diario text, opcoes text, medida text, extra text);
create table if not exists ajustes(chave text primary key, valor text);
create index if not exists rodadas_mapa on rodadas(mapa, id);
"""
JSON = ("trilha", "rival", "diario", "opcoes", "medida", "extra")


def pasta_padrao() -> Path:
    return Path(os.environ.get("DUELO_DADOS") or Path.home() / ".local/share/duelo")


class Banco:
    def __init__(self, caminho: Path | str | None = None):
        if caminho is None:
            pasta = pasta_padrao()
            pasta.mkdir(parents=True, exist_ok=True)
            caminho = pasta / "duelo.db"
        self.caminho = str(caminho)
        self.c = sqlite3.connect(self.caminho, timeout=15, check_same_thread=False)
        self.c.row_factory = sqlite3.Row
        self.c.execute("pragma journal_mode=wal")
        self.c.executescript(ESQUEMA)

    def ler(self, chave: str, padrao=None):
        r = self.c.execute("select valor from ajustes where chave=?", (chave,)).fetchone()
        return json.loads(r[0]) if r else padrao

    def gravar(self, chave: str, valor) -> None:
        with self.c:
            self.c.execute("insert into ajustes values(?,?) on conflict(chave) do update set valor=excluded.valor", (chave, json.dumps(valor)))

    def nova_partida(self, mapa, nivel, atitude, personalidade: dict, papel, rodadas) -> int:
        with self.c:
            return self.c.execute("insert into partidas(quando,mapa,nivel,atitude,personalidade,papel,rodadas) values(?,?,?,?,?,?,?)",
                                  (time.time(), mapa, nivel, atitude, json.dumps(personalidade), papel, rodadas)).lastrowid

    def placar(self, partida, jogador, rival, situacao) -> None:
        with self.c:
            self.c.execute("update partidas set placar_jogador=?, placar_rival=?, situacao=? where id=?", (jogador, rival, situacao, partida))

    def nova_rodada(self, partida: int, n: int, r: Rodada, **campos) -> int:
        linha = dict(partida=partida, n=n, quando=time.time(), mapa=r.mapa, papel=r.papel, venceu=int(r.venceu), motivo=r.motivo,
                     sitio=r.sitio, compras=r.compras, plano=r.estrategia, trilha=r.trilha, rival=r.rival, extra=r.extra, **campos)
        linha = {k: json.dumps(v, ensure_ascii=False, separators=(",", ":")) if k in JSON else v for k, v in linha.items()}
        with self.c:
            return self.c.execute(f"insert into rodadas({','.join(linha)}) values({','.join('?' * len(linha))})", tuple(linha.values())).lastrowid

    def rodadas(self, mapa: str | None = None, desde: int = 0, partida: int | None = None) -> list[dict]:
        onde, valores = ["id>?"], [desde]
        for campo, valor in (("mapa", mapa), ("partida", partida)):
            if valor is not None:
                onde.append(f"{campo}=?")
                valores.append(valor)
        linhas = [dict(l) for l in self.c.execute(f"select * from rodadas where {' and '.join(onde)} order by id", valores)]
        for l in linhas:
            for k in JSON:
                l[k] = json.loads(l[k]) if l[k] else None
        return linhas

    def partidas(self) -> list[dict]:
        return [dict(l) | {"personalidade": json.loads(l["personalidade"])} for l in self.c.execute("select * from partidas order by id desc")]

    # --- memória da IA ---

    def desde(self, mapa: str) -> int:
        """A IA só lembra das rodadas depois desta."""
        return self.ler(f"desde:{mapa}", 0)

    def esquecer(self, mapa: str) -> None:
        ultimo = self.c.execute("select coalesce(max(id),0) from rodadas").fetchone()[0]
        self.gravar(f"desde:{mapa}", ultimo)

    def lembrar_tudo(self, mapa: str) -> None:
        self.gravar(f"desde:{mapa}", 0)

    def reconstruir(self, mapa: Mapa, memoria: float) -> tuple[Habitos, Historico]:
        h, hist = Habitos(mapa, memoria), Historico(memoria)
        for l in self.rodadas(mapa.chave, self.desde(mapa.chave)):
            h.aprender(para_rodada(l))
            hist.anotar(l["papel"], l["plano"], not l["venceu"])
        return h, hist


def para_rodada(l: dict) -> Rodada:
    return Rodada(l["mapa"], l["papel"], l["trilha"], l["rival"], bool(l["venceu"]), l["motivo"], l["plano"], l["sitio"], l["compras"])
