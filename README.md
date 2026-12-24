# Duelo

Um contra um com bomba, no motor do DOOM, contra uma IA que aprende os seus caminhos. Você ataca ou defende, compra armas, planta ou desarma, e entre as rodadas ela estuda o que você fez e muda o plano.

Feito em Python sobre o [ViZDoom](https://vizdoom.farama.org). Mapas, armas, soldados, texturas e sons são originais, desenhados por código neste repositório. Não precisa do jogo original.

## Como rodar

Você precisa do Python 3.10 ou mais novo. No Linux, dentro da pasta do projeto:

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -e ".[dev]"
.venv/bin/python -m duelo
```

Abre a central em `http://127.0.0.1:8100`. Escolha o mapa, o nível e a atitude e aperte **Entrar no jogo**: a partida abre em outra janela. No Windows (PowerShell), troque `python3` por `py` e `.venv/bin/python` por `.venv\Scripts\python`.

## Teclas

| Tecla | Faz |
| --- | --- |
| W A S D | Andar |
| Shift | Correr (faz barulho, e ele ouve) |
| R | Recarregar |
| E, segurando | Plantar (3 s) ou desarmar (5 s) |
| B | Abrir e fechar a loja; os números compram |
| 1 a 6 | Faca, pistola, arma forte, explosiva, fumaça, clarão |
| Botão direito | Luneta da Coral |
| Espaço, Ctrl | Pular, agachar |

## O jogo

Cada rodada tem 9 segundos de compra e 100 de jogo; a bomba explode em 40. Na metade da partida os lados trocam e todos recomeçam com $800. Quem morre perde as armas.

- **Loja:** 3 pistolas (P9, Vespa, Falcão), 3 armas fortes (Sertão, Maré, Coral), 3 bombas (explosiva, fumaça, clarão) e colete.
- **No mapa:** escopeta Cano Curto, submetralhadora Escorpião, kits, moedas e 5 relíquias escondidas por mapa, que ficam guardadas para sempre.
- **Mapas:** Duna (deserto, três caminhos e dois locais de bomba), Porto (contêineres e um armazém) e Telhados (curto, para X1).

## Como ele aprende

1. **Caminho.** Depois de cada rodada, o seu trajeto vira uma sequência de zonas. Uma cadeia de Markov de ordem 2 aprende para onde você vai a partir de cada uma, e quanto tempo fica.
2. **Palpite.** Durante a rodada, um filtro de Bayes calcula onde você deve estar. Ele só usa o que viu e ouviu: a sua posição real não chega ao cérebro dele.
3. **Plano.** Cada plano (segurar A, esperar você no túnel, fingir um lado e ir ao outro) tem uma nota que vem desses hábitos e um histórico. Ele escolhe por amostragem de Thompson, que às vezes testa um plano pouco usado.
4. **Reação.** Onde esperava você, ele reage mais rápido e com a mira mais firme. Num caminho novo, demora mais. Surpreender funciona.
5. **Esquecimento.** Hábitos antigos perdem peso. Se você muda, ele muda.

A central mostra tudo isso: o mapa dos seus hábitos, os planos tentados, a curva de acerto contra o acaso, e cada rodada para rever com o que ele achava a cada momento.

**Nível** muda reação, mira e quanto ele usa do que aprendeu. **Atitude** é um ponto de partida para quatro botões que você pode mexer: agressividade, paciência, curiosidade e memória.

As contas e as medições estão em [docs/ia.md](docs/ia.md).

## Faça um mapa

Os mapas são textos em `src/duelo/mapas/`. Copie um, mude o desenho e as zonas, e ponha o nome em `CHAVES`, no `mapa.py`. A legenda dos símbolos está no começo desse arquivo. Se algo estiver errado, a mensagem diz o quê.

## Pastas

```text
src/duelo/
  mapa.py        lê o desenho, gera o mapa do DOOM e acha caminhos
  arsenal.py     armas, preços e dinheiro
  jogo.py        liga o motor, manda ordens e lê o estado
  mod/           regras do jogo (duelo.acs) e o pacote pronto (duelo.pk3)
  habitos.py     o que ele sabe de você e onde acha que você está
  plano.py       planos, atitudes e a escolha com teste
  cerebro.py     o que ele faz a cada instante
  partida.py     uma partida do começo ao fim
  dados.py       banco SQLite, em ~/.local/share/duelo
  analise.py     frases, mapas de calor e curvas
  web/           a central
ferramentas/     desenha a arte e monta o duelo.pk3 (só para quem mudar o jogo)
experimentos/    mede se ele melhora com o que aprende
tests/           testes automáticos
```
