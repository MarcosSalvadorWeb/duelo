# Duelo

Um 1x1 no estilo DOOM, com mapas desenhados em texto, arma sorteada a cada rodada e uma IA que vai aprender a jogar contra você. Usa o [ViZDoom](https://vizdoom.farama.org) e os gráficos livres do [Freedoom](https://freedoom.github.io), então não precisa do jogo original.

Estado: base jogável com um adversário escrito à mão, o Caçador. A IA treinada ainda não existe.

## Como rodar

No Windows (PowerShell), dentro da pasta do projeto:

```powershell
py -m venv .venv
.venv\Scripts\python -m pip install -e ".[dev]"
.venv\Scripts\python -m duelo jogar
```

`python -m duelo medir` põe o Caçador contra outra IA, sem janela. Com `--mapa` e `--arma` você escolhe em vez de sortear.

## Faça um mapa

Crie um arquivo `.txt` na pasta `mapas/`. `#` é parede, `.` é chão, `1` e `2` são onde cada um nasce. A borda precisa ser toda de parede.

```text
#######
#1..#.#
#.#...#
#.#..2#
#######
```

## Armas

Escopeta, escopeta dupla, metralhadora, lança-foguetes e plasma. Os dois jogadores nascem em cima da mesma arma, e ela continua ali quando alguém renasce.
