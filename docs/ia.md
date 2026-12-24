# Como a IA do Duelo funciona, e o quanto

## As contas

**Zonas.** Cada mapa tem de 9 a 16 zonas com nome. O seu caminho, gravado a cada 0,25 s, vira uma sequência de zonas vizinhas.

**Próxima zona** (`habitos.py`). Cadeia de Markov de ordem 2 com recuo para a ordem 1 e para o acaso, por suavização de Dirichlet em cascata, com `a = 1,5`:

```text
p1(z | atual)           = (n1 + a·p0) / (N1 + a)        p0 = uniforme nas vizinhas
p2(z | anterior, atual) = (n2 + a·p1) / (N2 + a)
```

O tempo em cada zona é exponencial com priori Gama (uma saída a cada 3 s). A escolha entre A e B é Beta-Binomial. Todas as contagens perdem metade do peso a cada `memória` rodadas.

**Onde você está agora.** Filtro de Bayes sobre pares (zona anterior, zona atual). A cada passo, a crença anda pela cadeia. Ver você a concentra; olhar e não ver tira peso do que está à vista; ouvir um tiro ou uma corrida puxa para aquela zona. A chance de ir para A ou B sai das probabilidades de absorção dessa cadeia.

**Escolha do plano** (`plano.py`). Cada plano tem uma nota de 0 a 1 que sai dos hábitos e vale como algumas rodadas imaginárias. Somada às vitórias e derrotas dele, forma uma Beta. Amostragem de Thompson: sorteia uma força para cada plano e fica com a maior. A curiosidade alarga as Betas, e com isso ele testa mais.

**Reação.** O tempo até atirar e o erro da mira crescem com a surpresa, `-log2 p(zona em que você apareceu)`, no espírito da lei de Hick-Hyman.

## O que foi medido

`experimentos/medir_aprendizado.py` põe a IA contra um boneco com hábito conhecido: em 85% das rodadas ele escolhe o mesmo local, e em 85% o caminho principal. A mesma IA joga com memória e sem memória, em 12 séries de 6 partidas cada, no mapa Duna. A mira dela foi enfraquecida até a disputa ficar mais equilibrada, porque com a mira normal ela vence quase sempre, com ou sem memória, e não sobra espaço para a diferença aparecer.

| | Com memória | Sem memória |
| --- | --- | --- |
| Rodadas | 582 | 610 |
| Acerta o próximo passo do boneco | 86% | 35% (acaso: 36%) |
| Sabe em que zona ele está, sem ver | 51% | 37% |
| Vence a rodada | 72,3% ± 3,6 | 65,1% ± 3,8 |

Aprender deu cerca de 7 pontos a mais de vitória (z ≈ 2,7, tratando as rodadas como independentes; dentro da mesma partida elas não são de todo, porque o dinheiro passa de uma para a outra, então a certeza real é um pouco menor).

## O que isso não prova

- O boneco repete muito. Uma pessoa varia mais, e o ganho deve ser menor.
- Nas medições anteriores, com a mira mais forte, a diferença ficou entre -7 e +3 pontos, dentro do erro. Prever bem só virou vitória depois de duas mudanças: ele passou a correr para chegar antes ao lugar da tocaia e a reagir mais rápido onde esperava você. A tabela acima é da versão final, numa configuração escolhida para dar espaço à diferença.
- Os níveis foram regulados contra o boneco, não contra pessoas. Com a atitude Cauteloso, no Duna, o Recruta venceu 69% das rodadas contra ele, o Veterano 92% e o Elite 99% (de 73 a 101 rodadas cada).
