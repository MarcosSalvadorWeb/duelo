"""python -m duelo           abre a central no navegador
python -m duelo partida   joga direto, com a última escolha feita na central"""

import argparse
import threading
import webbrowser


def main() -> None:
    p = argparse.ArgumentParser(prog="duelo", description="Um contra um com bomba, no motor do DOOM, contra uma IA que aprende o seu jeito.")
    p.add_argument("modo", nargs="?", choices=["central", "partida"], default="central")
    p.add_argument("--porta", type=int, default=8100)
    p.add_argument("--banco", help="arquivo de dados (padrão: ~/.local/share/duelo/duelo.db)")
    p.add_argument("--sem-navegador", action="store_true")
    a = p.parse_args()

    from .dados import Banco
    from .plano import Personalidade

    banco = Banco(a.banco)
    if a.modo == "partida":
        from .partida import jogar

        e = banco.ler("escolha") or {}
        extra = {k: e[k] for k in ("resolucao", "tela_cheia", "sensibilidade") if k in e}
        jogar(banco, e.get("mapa", "duna"), e.get("nivel", "veterano"), e.get("atitude", "cauteloso"),
              Personalidade(**e["personalidade"]) if "personalidade" in e else None, e.get("papel", 2), e.get("rodadas", 10), **extra)
        return

    import uvicorn

    from .web.app import criar

    endereco = f"http://127.0.0.1:{a.porta}"
    print(f"Central do Duelo em {endereco}  (Ctrl+C para sair)")
    if not a.sem_navegador:
        threading.Timer(1.2, webbrowser.open, (endereco,)).start()
    uvicorn.run(criar(banco), host="127.0.0.1", port=a.porta, log_level="warning")


if __name__ == "__main__":
    main()
