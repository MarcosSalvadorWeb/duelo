"""Desenha toda a arte do jogo: armas, soldados, texturas, céus, letras e sons.

Nada vem de outros jogos. As armas e os soldados são modelos simples de caixas,
desenhados por um pequeno renderizador escrito aqui mesmo. Saída: {caminho: bytes},
que `construir.py` empacota no mod.
"""

import io
import math
import struct
import wave
import zlib

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

LUZ = np.array([-0.55, 0.45, 0.70]) / np.linalg.norm([-0.55, 0.45, 0.70])
FONTE = "DejaVuSans-Bold.ttf"
rng = np.random.default_rng(7)


# --- renderizador ---

def caixa(centro, tamanho, cor, giro=(0, 0, 0), afina=1.0):
    """Caixa centrada, com giro em graus (x, y, z). `afina` encolhe a face da frente (+x)."""
    a, b, c = (t / 2 for t in tamanho)
    v = np.array([[x * a, y * b * (afina if x > 0 else 1), z * c * (afina if x > 0 else 1)]
                  for x in (-1, 1) for y in (-1, 1) for z in (-1, 1)])
    v = v @ rotacao(giro).T + np.array(centro)
    faces = [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)]
    return [(v[list(f)], np.array(cor, float)) for f in faces]


def rotacao(g):
    x, y, z = (math.radians(a) for a in g)
    rx = np.array([[1, 0, 0], [0, math.cos(x), -math.sin(x)], [0, math.sin(x), math.cos(x)]])
    ry = np.array([[math.cos(y), 0, math.sin(y)], [0, 1, 0], [-math.sin(y), 0, math.cos(y)]])
    rz = np.array([[math.cos(z), -math.sin(z), 0], [math.sin(z), math.cos(z), 0], [0, 0, 1]])
    return rz @ ry @ rx


def mover(faces, giro=(0, 0, 0), desloca=(0, 0, 0), escala=1.0):
    r = rotacao(giro)
    return [(v * escala @ r.T + np.array(desloca), c) for v, c in faces]


def desenhar(faces, largura, altura, projetar, brilho=(), perspectiva=False):
    """Z-buffer com antisserrilhado de 3x. `projetar` leva pontos 3D a (x, y, profundidade)."""
    k = 3
    cor = np.zeros((altura * k, largura * k, 3))
    fundo = np.full((altura * k, largura * k), np.inf)
    for v, c in faces:
        n = np.cross(v[1] - v[0], v[2] - v[0])
        n = n / (np.linalg.norm(n) + 1e-9)
        p = projetar(v)
        if (p[:, 2] <= 0.1).any():
            continue
        # A normal precisa apontar para a câmera para a luz ficar do lado certo.
        if n @ (v[0] if perspectiva else np.array([1.0, 0, 0])) > 0:
            n = -n
        luz = 0.52 + 0.55 * max(0.0, float(n @ LUZ))
        for tri in ((0, 1, 2), (0, 2, 3)):
            a, b, d = p[list(tri)] * [k, k, 1]
            x0, x1 = max(0, int(min(a[0], b[0], d[0]))), min(largura * k, int(max(a[0], b[0], d[0])) + 2)
            y0, y1 = max(0, int(min(a[1], b[1], d[1]))), min(altura * k, int(max(a[1], b[1], d[1])) + 2)
            if x0 >= x1 or y0 >= y1:
                continue
            gx, gy = np.meshgrid(np.arange(x0, x1) + 0.5, np.arange(y0, y1) + 0.5)
            area = (b[0] - a[0]) * (d[1] - a[1]) - (b[1] - a[1]) * (d[0] - a[0])
            if abs(area) < 1e-6:
                continue
            u = ((b[0] - gx) * (d[1] - gy) - (b[1] - gy) * (d[0] - gx)) / area
            w = ((d[0] - gx) * (a[1] - gy) - (d[1] - gy) * (a[0] - gx)) / area
            z = u * a[2] + w * b[2] + (1 - u - w) * d[2]
            dentro = (u >= 0) & (w >= 0) & (u + w <= 1) & (z < fundo[y0:y1, x0:x1])
            fundo[y0:y1, x0:x1][dentro] = z[dentro]
            cor[y0:y1, x0:x1][dentro] = np.clip(c * luz, 0, 255)
    cheio = np.isfinite(fundo)
    img = Image.fromarray(np.dstack([cor, cheio * 255]).astype(np.uint8), "RGBA")
    if brilho:
        d = ImageDraw.Draw(img)
        for ponto, raio, tinta in brilho:
            x, y, _ = projetar(np.array([ponto]))[0] * k
            pts = [(x + raio * k * (1 if i % 2 else 0.42) * math.cos(i * math.pi / 8 + 0.2),
                    y + raio * k * (1 if i % 2 else 0.42) * math.sin(i * math.pi / 8 + 0.2)) for i in range(16)]
            d.polygon(pts, fill=tinta)
    # Contorno escuro: separa o objeto do cenário na paleta curta do DOOM.
    alfa = img.getchannel("A")
    borda = Image.new("RGBA", img.size, (22, 16, 10, 255))
    borda.putalpha(alfa.filter(ImageFilter.MaxFilter(5)))
    borda.alpha_composite(img)
    pequena = borda.resize((largura, altura), Image.BOX)
    a = np.array(pequena)
    a[..., 3] = np.where(a[..., 3] > 127, 255, 0)
    return Image.fromarray(a, "RGBA")


def png(img: Image.Image, dx: int | None = None, dy: int = 0) -> bytes:
    """PNG com a marca `grAb`, que diz ao motor onde fica o ponto de apoio."""
    b = io.BytesIO()
    img.save(b, "PNG")
    dados = b.getvalue()
    if dx is None:
        return dados
    corpo = b"grAb" + struct.pack(">ii", dx, dy)
    return dados[:33] + struct.pack(">I", 8) + corpo + struct.pack(">I", zlib.crc32(corpo)) + dados[33:]


# --- armas (x para a frente, y para a esquerda, z para cima; em centímetros) ---

ACO, PRETO, CINZA = (92, 92, 96), (48, 48, 52), (128, 128, 130)
MADEIRA, AREIA, VERDE, LARANJA = (128, 78, 38), (176, 148, 100), (84, 92, 58), (196, 110, 40)


def modelo(nome):
    c = caixa
    if nome == "faca":
        return c((9, 0, 0), (16, .8, 3), (190, 190, 192), afina=.3) + c((-3, 0, 0), (9, 2, 2.6), PRETO) + c((1.4, 0, 0), (1, 2.6, 4), ACO)
    if nome == "p9":
        return c((5, 0, 3), (19, 2.6, 3), ACO) + c((4, 0, 1), (16, 2.4, 1.6), PRETO) + c((-2, 0, -3.5), (4.4, 2.6, 9), PRETO, (0, 14, 0)) + c((14.6, 0, 3), (1, 1.4, 1.4), (20, 20, 20)) + c((13, 0, 4.8), (1, .6, .8), LARANJA)
    if nome == "vespa":
        return c((6, 0, 3), (22, 3.6, 4), (150, 126, 60)) + c((5, 0, 1), (16, 3, 1.6), PRETO) + c((-2, 0, -3), (4.4, 3, 8), PRETO, (0, 12, 0)) + c((6, 0, -5), (3.4, 2.2, 12), ACO) + c((18.5, 0, 3), (4, 2, 2), PRETO)
    if nome == "falcao":
        return c((7, 0, 3.4), (26, 3.4, 4.4), CINZA) + c((6, 0, .8), (20, 3, 1.8), ACO) + c((-3, 0, -4), (5, 3.2, 10), MADEIRA, (0, 14, 0)) + c((20.4, 0, 3.4), (1, 1.8, 1.8), (20, 20, 20)) + c((18, 0, 6), (2, .8, 1), PRETO)
    if nome == "escorpiao":
        return c((6, 0, 2), (30, 4, 6), PRETO) + c((24, 0, 2.6), (10, 2, 2), ACO) + c((-3, 0, -5), (4.6, 3, 10), PRETO, (0, 12, 0)) + c((8, 0, -8), (4, 2.6, 16), ACO, (0, -8, 0)) + c((-14, 0, 1), (14, 1.6, 4), ACO) + c((8, 0, 6), (10, 1.6, 1.4), CINZA)
    if nome == "escopeta":
        return c((22, 0, 3.4), (46, 2.6, 2.6), ACO) + c((22, 0, .6), (40, 2.6, 2.4), PRETO) + c((20, 0, .4), (14, 4.6, 4.2), MADEIRA) + c((-4, 0, 1.6), (16, 4, 6), ACO) + c((-20, 0, -2), (22, 3.6, 7), MADEIRA, (0, 10, 0))
    if nome == "sertao":
        return c((6, 0, 2), (30, 4, 6), ACO) + c((28, 0, 2.6), (24, 4.6, 4.6), MADEIRA) + c((47, 0, 3), (18, 1.8, 1.8), PRETO) + c((55, 0, 5), (1.6, 1, 4), PRETO) + c((-4, 0, -5), (4.6, 3, 10), MADEIRA, (0, 14, 0)) + c((13, 0, -7), (6, 2.6, 15), LARANJA, (0, -20, 0)) + c((-18, 0, 0), (22, 3.6, 7), MADEIRA, (0, 6, 0)) + c((8, 0, 6), (18, 2, 1.8), PRETO)
    if nome == "mare":
        return c((6, 0, 2), (32, 4.2, 6.4), VERDE) + c((30, 0, 2.6), (22, 5, 5.4), PRETO) + c((48, 0, 3), (18, 2.4, 2.4), ACO) + c((-4, 0, -5), (4.6, 3, 10), PRETO, (0, 14, 0)) + c((12, 0, -7), (6.4, 2.8, 14), ACO, (0, -8, 0)) + c((-20, 0, 1), (20, 3.6, 7), VERDE) + c((6, 0, 8), (14, 1.8, 3.4), PRETO) + c((13, 0, 8), (1, 2.6, 3), (120, 40, 30))
    if nome == "coral":
        return c((2, 0, 2), (36, 4.2, 6), (118, 112, 84)) + c((40, 0, 3), (50, 2.2, 2.2), PRETO) + c((66, 0, 3), (7, 3.4, 3.4), ACO) + c((-5, 0, -5), (4.6, 3, 10), (118, 112, 84), (0, 16, 0)) + c((8, 0, -4), (8, 3, 7), PRETO) + c((-24, 0, 0), (26, 4, 9), (118, 112, 84)) + c((6, 0, 9), (28, 3.4, 3.4), PRETO) + c((21, 0, 9), (4, 4.8, 4.8), PRETO) + c((-8.6, 0, 9), (4, 4.4, 4.4), PRETO) + c((4, -3.6, 4), (2, 4, 1.4), CINZA)
    if nome == "he":
        return c((0, 0, 0), (7, 7, 9), VERDE) + c((0, 0, 5.6), (3.6, 3.6, 3), CINZA) + c((2.4, 0, 3.6), (1, 1.8, 8), CINZA, (0, 12, 0))
    if nome == "fumaca":
        return c((0, 0, 0), (6.4, 6.4, 13), CINZA) + c((0, 0, 1), (6.8, 6.8, 3), (210, 210, 206)) + c((0, 0, 7.6), (3.4, 3.4, 3), ACO) + c((2.4, 0, 5), (1, 1.8, 8), ACO, (0, 12, 0))
    if nome == "clarao":
        return c((0, 0, 0), (6, 6, 12), (70, 78, 96)) + c((0, 0, 1), (6.4, 6.4, 3), (226, 208, 110)) + c((0, 0, 7), (3.4, 3.4, 3), ACO) + c((2.4, 0, 5), (1, 1.8, 8), ACO, (0, 12, 0))
    if nome == "bomba":
        return c((0, 0, 0), (22, 14, 7), (120, 96, 60)) + c((0, 0, 4.4), (12, 9, 2.4), PRETO) + c((3, 0, 6), (4, 6, 1), (90, 160, 70)) + sum((c((-6 + 6 * i, y, 0), (5, 1.2, 7.6), (150, 40, 30)) for i in range(3) for y in (-7, 7)), [])
    raise KeyError(nome)


BOCA = {"p9": (16, 0, 3), "vespa": (22, 0, 3), "falcao": (22, 0, 3.4), "escorpiao": (30, 0, 2.6), "escopeta": (46, 0, 3.4),
        "sertao": (57, 0, 3), "mare": (58, 0, 3), "coral": (71, 0, 3)}
PELE, LUVA = (188, 138, 98), (74, 62, 46)


def mao(x, y, z, manga, giro=(0, 0, 0)):
    return mover(caixa((0, 0, 0), (7, 6, 7), LUVA) + caixa((-14, 0, -4), (24, 7.4, 7.4), manga, (0, -16, 0)), giro, (x, y, z))


def vista(nome, quadro):
    """A arma na mão, em 640x400. Quadros: A parada, B tiro, C e D recarga."""
    grande = nome in ("escopeta", "sertao", "mare", "coral", "escorpiao")
    manga = (120, 104, 72)
    m = modelo(nome)
    if quadro == "D" and nome in BOCA:  # sem o carregador
        m = [f for f in m if not (nome in ("sertao", "mare", "escorpiao") and f[0][:, 2].mean() < -5 and 6 < f[0][:, 0].mean() < 18)]
    if grande:
        m = m + mao(-5, -1, -7, manga) + (mao(26, 2, -3, manga, (0, 0, -24)) if quadro != "D" else mao(14, 6, -20, manga, (0, 10, -24)))
        base, giro, escala = (30, -12, -15), (0, 0, 3), .8
    elif nome in ("he", "fumaca", "clarao"):
        m = mover(m, (0, 0, 0), (0, 0, 4)) + mao(-1, 0, -4, manga, (0, -20, 0))
        base, giro, escala = (34, -11, -13), (0, 0, 8), 1.0
        if quadro == "B":
            base, giro = (44, -4, -4), (0, -30, 10)
    elif nome == "faca":
        m = m + mao(-4, 0, -1, manga, (0, -10, 0))
        base, giro, escala = ((32, -11, -12), (30, -28, 22), 1.0) if quadro == "A" else ((40, -2, -10), (60, -6, 40), 1.0)
    else:
        m = m + mao(-3, -.6, -5, manga) + mao(-1, 3, -7, manga, (0, 0, -30))
        base, giro, escala = (34, -9.5, -13), (0, 0, 3), 1.0
    base, giro = np.array(base, float), list(giro)
    if quadro == "B" and nome in BOCA:
        base += [-3, 0, 1.2]
        giro[1] -= 4
    if quadro in "CD" and nome in BOCA:
        base += [-2, 2, -4]
        giro = [-24, -14, giro[2] + 10]
    m = mover(m, giro, base, escala)
    f = 640 / 2 / math.tan(math.radians(74 / 2))

    def proj(v):
        x = np.maximum(v[:, 0], 0.05)
        return np.stack([320 - v[:, 1] / x * f, 200 - v[:, 2] / x * f, v[:, 0]], 1)

    brilho = []
    if quadro == "B" and nome in BOCA:
        b = np.array(BOCA[nome], float) * escala @ rotacao(giro).T + base
        r = 46 if grande else 38
        brilho = [(b, r, (255, 170, 40, 255)), (b, r * .55, (255, 244, 180, 255))]
    return desenhar(m, 640, 400, proj, brilho, perspectiva=True)


def objeto(nome, escala=2.0, giro=(0, 0, 0)):
    """A arma no chão, vista de lado, com 2 pontos por unidade."""
    m = mover(modelo(nome), giro)
    pts = np.concatenate([v for v, _ in m])
    x0, x1, z0, z1 = pts[:, 0].min(), pts[:, 0].max(), pts[:, 2].min(), pts[:, 2].max()
    w, h = int((x1 - x0) * escala) + 6, int((z1 - z0) * escala) + 6
    return desenhar(m, w, h, lambda v: np.stack([(v[:, 0] - x0) * escala + 3, (z1 - v[:, 2]) * escala + 3, 100 + v[:, 1]], 1))


# --- soldados (altura 56, como o jogo espera) ---

TIMES = {
    "ATAC": dict(roupa=(150, 112, 66), colete=(92, 66, 38), calca=(98, 80, 54), cabeca=(176, 44, 34), bota=(56, 42, 28)),
    "DEFE": dict(roupa=(84, 90, 100), colete=(52, 58, 70), calca=(70, 74, 82), cabeca=(60, 72, 108), bota=(36, 36, 40)),
}


def soldado(time, passo=0.0, mira=True, dor=0.0, cair=0.0):
    t = TIMES[time]
    b = math.sin(passo * 2 * math.pi)
    corpo = []
    for lado, s in ((1, b), (-1, -b)):
        coxa = 26 * s
        corpo += caixa((math.sin(math.radians(coxa)) * 6, 4.2 * lado, 20 - abs(s) * .6), (7, 6.4, 13), t["calca"], (0, -coxa, 0))
        joelho = math.sin(math.radians(coxa)) * 13
        dobra = max(0, -s) * 30
        corpo += caixa((joelho - dobra * .12, 4.2 * lado, 8.6), (6, 5.6, 12), t["calca"], (0, -coxa * .3 + dobra, 0))
        corpo += caixa((joelho + 1.6 - dobra * .22, 4.2 * lado, 2.4 + dobra * .06), (10, 6, 4.8), t["bota"])
    tronco = caixa((0, 0, 34), (10, 16, 17), t["roupa"]) + caixa((.4, 0, 35), (12, 14.4, 13), t["colete"]) + caixa((6.8, 0, 32), (2, 11, 5), t["bota"])
    tronco += caixa((-6.8, 0, 36), (4, 11, 12), t["bota"])
    cabeca = caixa((.6, 0, 47), (8, 8, 8.4), PELE)
    if time == "ATAC":
        cabeca += caixa((.4, 0, 49.6), (8.8, 8.8, 3), t["cabeca"]) + caixa((-5, 1.4, 47), (2, 2, 7), t["cabeca"]) + caixa((4.6, 0, 47.2), (.8, 6, 1.6), PRETO)
    else:
        cabeca += caixa((0, 0, 50), (11, 10.6, 6.4), t["cabeca"]) + caixa((4.6, 0, 47.4), (1.6, 7.4, 2.8), PRETO) + caixa((3, 0, 43.6), (4, 8.6, 1.4), PRETO)
    arma = mover(modelo("sertao" if time == "ATAC" else "mare"), (0, 0 if mira else 24, 0), (11, -3.4, 38 if mira else 33), .42)
    bracos = caixa((6, -7.4, 38), (13, 4.4, 4.8), t["roupa"], (0, 12, 14)) + caixa((9, 5.4, 37.4), (17, 4.4, 4.8), t["roupa"], (0, 6, -26)) + caixa((12, -4.6, 36.6), (4, 4, 4), LUVA) + caixa((19, 0, 37.4), (4, 4, 4), LUVA)
    alto = mover(tronco + cabeca + arma + bracos, (0, -dor * 16, dor * 10))
    tudo = corpo + alto
    if cair:
        tudo = mover(tudo, (0, -88 * cair, 0), (0, 0, 4 * cair))
    return tudo


def quadro_soldado(faces, angulo, tiro=False, time="ATAC"):
    r = rotacao((0, 0, angulo))
    m = [(v @ r.T, c) for v, c in faces]
    L, A, e = 150, 124, 2.0
    brilho = [(np.array([36.0, -3.4, 39.2]) @ r.T, 11, (255, 200, 70, 255)), (np.array([36.0, -3.4, 39.2]) @ r.T, 5, (255, 250, 210, 255))] if tiro else []
    img = desenhar(m, L, A, lambda v: np.stack([L / 2 - v[:, 1] * e, A - 4 - v[:, 2] * e, 200 + v[:, 0]], 1), brilho)
    x0, y0, x1, y1 = img.getbbox()
    return img.crop((x0, y0, x1, y1)), L // 2 - x0, A - 4 - y0


# --- texturas ---

def ruido(w, h, escala, forca):
    """Ruído suave que se repete nas bordas."""
    g = rng.normal(size=(max(1, h // escala), max(1, w // escala)))
    g = np.pad(g, 1, mode="wrap")
    im = Image.fromarray(((g - g.min()) / (np.ptp(g) + 1e-9) * 255).astype(np.uint8)).resize((w + 2 * escala, h + 2 * escala), Image.BICUBIC)
    return (np.array(im, float)[escala:escala + h, escala:escala + w] / 255 - .5) * 2 * forca


def base(cor, w=128, h=128, grao=6):
    a = np.ones((h, w, 3)) * np.array(cor, float)
    return a + (ruido(w, h, 32, 10) + ruido(w, h, 8, 6) + rng.normal(size=(h, w)) * grao)[..., None]


def imagem(a):
    return Image.fromarray(np.clip(a, 0, 255).astype(np.uint8), "RGB")


def blocos(cor, altura=32, largura=64, junta=2, w=128, h=128):
    a = base(cor, w, h)
    for l in range(h // altura):
        desvio = (l % 2) * largura // 2
        for c in range(w // largura + 1):
            x0, y0 = c * largura - desvio, l * altura
            tom = rng.normal() * 9
            xs = np.arange(x0, x0 + largura) % w
            a[y0:y0 + altura, xs] += tom
            a[y0:y0 + 2, xs] += 16
            a[y0 + altura - junta - 2:y0 + altura - junta, xs] -= 16
            a[y0 + altura - junta:y0 + altura, xs] -= 46
            a[y0:y0 + altura, np.arange(x0, x0 + junta) % w] -= 46
    return imagem(a)


def tabuas(cor, w=128, h=128, n=8):
    a = base(cor, w, h, 4)
    p = h // n
    for i in range(n):
        a[i * p:(i + 1) * p] += rng.normal() * 9 + ruido(w, p, 16, 9)[..., None] * [1, .8, .6]
        a[(i + 1) * p - 2:(i + 1) * p] -= 45
    return a


def caixote(letra=None):
    a = tabuas((150, 104, 56))
    for f in (slice(0, 14), slice(-14, None)):
        a[f] = a[f] * .8 + 6
        a[:, f] = a[:, f] * .8 + 6
    img = imagem(a)
    d = ImageDraw.Draw(img)
    d.line((14, 14, 114, 114), fill=(104, 70, 36), width=12)
    for x in (7, 120):
        for y in (7, 120):
            d.ellipse((x - 3, y - 3, x + 3, y + 3), fill=(70, 66, 60))
    if letra:
        d.rectangle((26, 22, 102, 106), fill=(206, 176, 118), outline=(70, 46, 24), width=3)
        d.text((64, 64), letra, font=ImageFont.truetype(FONTE, 76), fill=(176, 44, 30), anchor="mm")
    return img


def container(cor):
    a = base(cor, grao=4)
    onda = np.sin(np.arange(128) / 128 * 2 * np.pi * 8)
    a += onda[None, :, None] * 26
    a[:8] *= .7
    a[-8:] *= .6
    return imagem(a + ruido(128, 128, 16, 9)[..., None])


def chao_sitio():
    a = base((178, 148, 104))
    img = imagem(a)
    d = ImageDraw.Draw(img)
    d.rectangle((2, 2, 125, 125), outline=(190, 70, 40), width=5)
    return img


def ceu(topo, baixo, silhueta, sol=None, w=1024, h=256):
    y = np.linspace(0, 1, h)[:, None, None]
    a = np.array(topo, float) * (1 - y) + np.array(baixo, float) * y
    a = np.repeat(a, w, 1)
    n = ruido(w, h, 64, 14) + ruido(w, h, 32, 8)
    a += np.clip(n, 0, None)[..., None] * (1 - np.abs(y - .5))
    img = imagem(a)
    d = ImageDraw.Draw(img)
    if sol:
        for r, t in ((46, 14), (34, 30), (24, 255)):
            camada = Image.new("RGBA", img.size)
            ImageDraw.Draw(camada).ellipse((300 - r, 90 - r, 300 + r, 90 + r), fill=(*sol, t if t < 255 else 255))
            img = Image.alpha_composite(img.convert("RGBA"), camada).convert("RGB")
        d = ImageDraw.Draw(img)
    x = 0
    while x < w:
        largura, altura = int(rng.integers(24, 90)), int(rng.integers(14, 52))
        d.rectangle((x, h - 46 - altura, min(w - 1, x + largura), h), fill=silhueta)
        if rng.random() < .3:
            d.rectangle((x + largura // 2 - 4, h - 80 - altura, x + largura // 2 + 4, h - 46 - altura), fill=silhueta)
            d.ellipse((x + largura // 2 - 9, h - 94 - altura, x + largura // 2 + 9, h - 74 - altura), fill=silhueta)
        x += largura
    return img


# --- letras e painéis ---

def fonte(tamanho, prefixo):
    """Um PNG por letra, com acentos, em branco (o jogo tinge). Codificação Latin-1."""
    f = ImageFont.truetype(FONTE, tamanho)
    asc, desc = f.getmetrics()
    saida = {}
    for n in [*range(33, 127), *range(192, 256)]:
        letra = bytes([n]).decode("latin-1")
        w = max(1, round(f.getlength(letra)))
        img = Image.new("RGBA", (w + 2, asc + desc + 2))
        d = ImageDraw.Draw(img)
        d.text((2, 2), letra, font=f, fill=(20, 20, 20, 255))
        d.text((1, 0), letra, font=f, fill=(255, 255, 255, 255))
        a = np.array(img)
        a[..., 3] = np.where(a[..., 3] > 110, 255, 0)
        saida[f"graphics/{prefixo}{n:03d}.png"] = png(Image.fromarray(a, "RGBA"))
    return saida


def menu_compra(itens):
    """O cartaz da loja. `itens`: (tecla, título, descrição, preço, desenho)."""
    img = Image.new("RGBA", (760, 440), (28, 22, 16, 255))
    d = ImageDraw.Draw(img)
    d.rectangle((0, 0, 759, 439), outline=(206, 160, 84), width=3)
    d.rectangle((0, 0, 759, 44), fill=(206, 160, 84))
    f = lambda t: ImageFont.truetype(FONTE, t)
    d.text((18, 22), "LOJA", font=f(24), fill=(28, 22, 16), anchor="lm")
    d.text((742, 22), "Aperte o número. B fecha.", font=f(15), fill=(28, 22, 16), anchor="rm")
    colunas = ("PISTOLAS", "ARMAS FORTES", "BOMBAS")
    for c, titulo in enumerate(colunas):
        x = 18 + c * 246
        d.text((x + 4, 62), titulo, font=f(15), fill=(206, 160, 84), anchor="lm")
        for l, (tecla, nome, texto, preco, desenho) in enumerate(itens[c * 3:c * 3 + 3]):
            y = 78 + l * 96
            d.rectangle((x, y, x + 232, y + 88), fill=(52, 42, 30), outline=(92, 74, 48))
            ic = objeto(desenho, 1.7 if c == 1 else 2.6)
            ic.thumbnail((128, 44))
            img.alpha_composite(ic, (x + 222 - ic.width, y + 6))
            d.text((x + 10, y + 18), str(tecla), font=f(24), fill=(236, 200, 120), anchor="lm")
            d.text((x + 10, y + 52), nome, font=f(15), fill=(240, 232, 216), anchor="lm")
            d.text((x + 10, y + 73), texto, font=f(11), fill=(190, 176, 150), anchor="lm")
            d.text((x + 222, y + 52), f"${preco}" if preco else "grátis", font=f(14), fill=(130, 190, 90), anchor="rm")
    tecla, nome, texto, preco, _ = itens[9]
    d.rectangle((18, 372, 742, 424), fill=(52, 42, 30), outline=(92, 74, 48))
    d.text((30, 398), str(tecla), font=f(24), fill=(236, 200, 120), anchor="lm")
    d.text((62, 398), f"{nome}: {texto}", font=f(15), fill=(240, 232, 216), anchor="lm")
    d.text((730, 398), f"${preco}", font=f(15), fill=(130, 190, 90), anchor="rm")
    return img


# --- sons ---

TAXA = 22050


def som(onda, volume=.9):
    onda = np.asarray(onda, float)
    onda = onda / (np.abs(onda).max() + 1e-9) * volume
    b = io.BytesIO()
    with wave.open(b, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(TAXA)
        w.writeframes((onda * 32767).astype("<i2").tobytes())
    return b.getvalue()


def grave(x, n):
    """Filtro passa-baixa por média móvel."""
    return np.convolve(x, np.ones(n) / n, "same")


def tempo(s):
    return np.arange(int(s * TAXA)) / TAXA


def tiro(duracao, corpo, queda, filtro):
    t = tempo(duracao)
    estalo = rng.normal(size=t.size) * np.exp(-t * 90)
    cauda = grave(rng.normal(size=t.size), filtro) * np.exp(-t * queda) * 2
    soco = np.sin(2 * np.pi * corpo * t * np.exp(-t * 8)) * np.exp(-t * 26)
    return estalo + cauda + soco * 1.1


def cliques(*instantes, dur=.9):
    t = tempo(dur)
    x = np.zeros(t.size)
    for i in instantes:
        s = np.clip(t - i, 0, None)
        x += (t >= i) * (rng.normal(size=t.size) * np.exp(-s * 160) + np.sin(2 * np.pi * 1900 * s) * np.exp(-s * 90) * .4)
    return x


def sons():
    t1, t2 = tempo(.12), tempo(1.8)
    bip = np.sin(2 * np.pi * 1250 * t1) * np.minimum(1, (t1.size - np.arange(t1.size)) / 400)
    nota = lambda f, s: np.sin(2 * np.pi * f * tempo(s)) * np.exp(-tempo(s) * 5)
    chiado = rng.normal(size=tempo(1.6).size)
    return {
        "tirop9": tiro(.35, 150, 18, 5), "tirovesp": tiro(.25, 210, 24, 4), "tirofalc": tiro(.6, 95, 10, 8),
        "tiroesco": tiro(.24, 190, 24, 4), "tirocano": tiro(.8, 70, 8, 12), "tirosert": tiro(.45, 110, 13, 7),
        "tiromare": tiro(.4, 135, 15, 6), "tirocora": tiro(1.2, 60, 5, 12),
        "faca": grave(rng.normal(size=tempo(.2).size), 3) * np.sin(np.pi * tempo(.2) / .2) ** 2,
        "recarga": cliques(.05, .42, .62), "vazio": cliques(.01, dur=.12), "pino": cliques(.02, .1, dur=.3),
        "passo": grave(rng.normal(size=tempo(.13).size), 14) * np.exp(-tempo(.13) * 32),
        "explosao": grave(rng.normal(size=t2.size), 22) * np.exp(-t2 * 2.6) + np.sin(2 * np.pi * 46 * t2) * np.exp(-t2 * 4) * .3,
        "fumaca": grave(chiado, 2) * np.exp(-tempo(1.6) * 1.6), "clarao": tiro(.9, 300, 6, 2) + .5 * np.sin(2 * np.pi * 3100 * tempo(.9)) * np.exp(-tempo(.9) * 3),
        "bip": bip, "plantou": np.concatenate([nota(520, .12), nota(700, .12), nota(930, .3)]),
        "desarmou": np.concatenate([nota(930, .12), nota(700, .12), nota(1240, .4)]),
        "moeda": np.concatenate([nota(1100, .07), nota(1650, .25)]), "pegar": cliques(.01, .08, dur=.25), "compra": np.concatenate([nota(760, .07), nota(1010, .14)]),
        "nega": np.concatenate([nota(240, .12), nota(190, .2)]), "vitoria": np.concatenate([nota(f, .16) for f in (523, 659, 784)] + [nota(1046, .6)]),
        "derrota": np.concatenate([nota(f, .2) for f in (392, 330)] + [nota(262, .7)]), "dor": grave(rng.normal(size=tempo(.2).size), 9) * np.exp(-tempo(.2) * 16),
    }


# --- tudo junto ---

ARMAS_VISTA = {"faca": "FACA", "p9": "PNOV", "vespa": "VESP", "falcao": "FALC", "escorpiao": "ESCO", "escopeta": "CANO",
               "sertao": "SERT", "mare": "MARE", "coral": "CORA", "he": "GRHE", "fumaca": "GRFU", "clarao": "GRCL"}


def paleta(arquivos: dict[str, bytes], original: bytes) -> dict[str, bytes]:
    """Troca as cores do DOOM pelas que esta arte usa (o jogo só mostra 256 por vez).

    Mantém os cinzas e os vermelhos originais, que o sangue e os menus usam.
    """
    antiga = np.frombuffer(original[:768], np.uint8).reshape(256, 3).astype(float)
    fixas = [*range(0, 16), *range(80, 112), *range(176, 192)]
    soltas = [i for i in range(256) if i not in fixas]
    amostra = []
    for nome, dados in arquivos.items():
        if not nome.endswith(".png") or nome.startswith("graphics/F"):
            continue
        a = np.array(Image.open(io.BytesIO(dados)).convert("RGBA")).reshape(-1, 4)
        a = a[a[:, 3] > 0][:, :3].astype(float)
        n = 9000 if "CEU" in nome else 900 if nome.startswith("textures") else 60
        a = a[rng.integers(0, len(a), n)]
        amostra += [a, a[: n // 3] * .7, a[: n // 4] * .45]
    x = np.concatenate(amostra)
    peso = np.array([.55, .77, .33])  # o olho vê melhor diferenças de verde
    centros = x[rng.choice(len(x), len(soltas), replace=False)]
    for _ in range(14):
        d = ((x * peso) ** 2).sum(1)[:, None] - 2 * (x * peso) @ (centros * peso).T + ((centros * peso) ** 2).sum(1)
        dono = d.argmin(1)
        for k in range(len(soltas)):
            grupo = x[dono == k]
            centros[k] = grupo.mean(0) if len(grupo) else x[rng.integers(len(x))]
    nova = antiga.copy()
    # Cores vivas para os textos da tela, no lugar das mais parecidas entre si.
    vivas = [(40, 120, 40), (70, 190, 70), (130, 240, 120), (200, 170, 20), (250, 220, 60), (255, 245, 150), (230, 110, 20), (255, 160, 60), (90, 200, 230), (255, 255, 255)]
    centros[:len(vivas)] = vivas
    nova[soltas] = centros[np.argsort(centros @ [.3, .59, .11])]
    nova = np.clip(np.round(nova), 0, 255)

    def perto(cores):
        return (((cores[:, None] - nova[None]) * peso) ** 2).sum(2).argmin(1).astype(np.uint8)

    def tingir(cor, quanto):
        return (nova * (1 - quanto) + np.array(cor) * quanto).astype(np.uint8).tobytes()

    pal = nova.astype(np.uint8).tobytes() + b"".join(tingir((200, 0, 0), i / 9) for i in range(1, 9)) + b"".join(
        tingir((215, 186, 69), i / 8) for i in range(1, 5)) + tingir((0, 256, 0), .125)
    mapas = [perto(nova * (32 - i) / 32) for i in range(32)] + [perto(np.repeat(255 - nova @ [[.3], [.59], [.11]], 3, 1)), np.zeros(256, np.uint8)]
    return {"PLAYPAL.lmp": pal, "COLORMAP.lmp": b"".join(m.tobytes() for m in mapas)}


def gerar(itens_da_loja) -> dict[str, bytes]:
    arq, texturas = {}, []
    # Armas na mão, com o dobro da resolução do DOOM.
    for nome, cod in ARMAS_VISTA.items():
        for q in ("ABCD" if nome in BOCA else "AB"):
            img = vista(nome, q)
            x0, y0, x1, y1 = img.getbbox()
            y1 = 400
            arq[f"patches/{cod}{q}.png"] = png(img.crop((x0, y0, x1, y1)))
            texturas.append(f'Sprite {cod}{q}0, {x1 - x0}, {y1 - y0} {{ XScale 2.0 YScale 2.0 Offset {-x0}, {64 - y0} Patch "patches/{cod}{q}.png", 0, 0 {{}} }}')
    for nome, cod in {**ARMAS_VISTA, "bomba": "BOMB"}.items():
        img = objeto(nome, 1.5 if nome in ("escopeta", "sertao", "mare", "coral") else 2.0)
        arq[f"sprites/{cod[:3]}XA0.png"] = png(img, img.width // 2, img.height)
    # Soldados.
    quadros = {"A": dict(passo=0), "B": dict(passo=.25), "C": dict(passo=.5), "D": dict(passo=.75), "F": dict(passo=0), "G": dict(dor=1.0)}
    for time in TIMES:
        for q, k in quadros.items():
            faces = soldado(time, **k)
            for r in range(1, 9):
                img, dx, dy = quadro_soldado(faces, 180 - 45 * (r - 1), q == "F", time)
                arq[f"sprites/{time}{q}{r}.png"] = png(img, dx, dy)
        for i, q in enumerate("HIJK"):
            img, dx, dy = quadro_soldado(soldado(time, dor=.6, cair=(i + 1) / 4), 180 - 90, False, time)
            arq[f"sprites/{time}{q}0.png"] = png(img, dx, dy)
    # Itens do mapa.
    def item(nome, faces, e=2.0):
        img = desenhar(faces, 60, 60, lambda v: np.stack([30 - v[:, 1] * e, 54 - v[:, 2] * e, 100 + v[:, 0]], 1))
        x0, y0, x1, y1 = img.getbbox()
        arq[f"sprites/{nome}.png"] = png(img.crop((x0, y0, x1, y1)), 30 - x0, 54 - y0)
    for i, g in enumerate((0, 45, 90, 135)):
        item(f"MOED{'ABCD'[i]}0", mover(caixa((0, 0, 9), (2, 12, 12), (222, 176, 60)) + caixa((0, 0, 9), (2.6, 6, 6), (250, 220, 120)), (0, 0, g)))
        item(f"RELI{'ABCD'[i]}0", mover(caixa((0, 0, 3), (11, 11, 5), (110, 74, 40)) + caixa((0, 0, 11), (7, 7, 11), (226, 176, 50), (0, 0, 45)) + caixa((0, 0, 20), (5, 5, 6), (250, 224, 130), (0, 0, 45)) + caixa((0, 4, 25), (2, 2, 6), (226, 176, 50)) + caixa((0, -4, 25), (2, 2, 6), (226, 176, 50)), (0, 0, g)))
    item("KITSA0", caixa((0, 0, 6), (12, 20, 12), (224, 220, 210)) + caixa((-6.4, 0, 6), (1, 10, 3.4), (190, 40, 30)) + caixa((-6.4, 0, 6), (1, 3.4, 10), (190, 40, 30)))
    item("COLEA0", caixa((0, 0, 10), (8, 18, 18), (70, 78, 92)) + caixa((-4.4, 0, 9), (1.4, 12, 9), (110, 120, 134)))
    for i in range(3):  # nuvem de fumaça
        a = np.zeros((96, 96, 4), np.uint8)
        yy, xx = np.mgrid[:96, :96]
        for _ in range(9):
            cx, cy, r = rng.integers(30, 66), rng.integers(30, 66), rng.integers(16, 30)
            m = (xx - cx) ** 2 + (yy - cy) ** 2 < r * r
            tom = 150 + int(rng.integers(0, 50))
            a[m] = (tom, tom, tom - 4, 255)
        arq[f"sprites/NUVE{'ABC'[i]}0.png"] = png(Image.fromarray(a, "RGBA"), 48, 80)
    for i, (r, c) in enumerate(((20, (255, 240, 170)), (34, (255, 180, 60)), (42, (190, 90, 30)), (40, (90, 80, 70)))):
        img = Image.new("RGBA", (96, 96))
        d = ImageDraw.Draw(img)
        pts = [(48 + r * (1 if j % 2 else .68) * math.cos(j * math.pi / 9), 48 + r * (1 if j % 2 else .68) * math.sin(j * math.pi / 9)) for j in range(18)]
        d.polygon(pts, fill=(*c, 255))
        d.ellipse((48 - r * .45, 48 - r * .45, 48 + r * .45, 48 + r * .45), fill=(255, 250, 220, 255) if i < 2 else (120, 100, 84, 255))
        arq[f"sprites/EXPL{'ABCD'[i]}0.png"] = png(img, 48, 60)
    # Cenário.
    for nome, img in {
        "PEDRA": blocos((196, 162, 112)), "REBOCO": imagem(base((206, 180, 138))),
        "TIJOLO": blocos((158, 98, 66), 16, 32), "CONCRETO": blocos((132, 130, 124), 64, 128), "METALAZ": container((66, 82, 120)),
        "METALVE": container((156, 62, 44)), "CAIXA": caixote(), "CAIXAA": caixote("A"), "CAIXAB": caixote("B"),
        "AREIA": imagem(base((196, 164, 112), grao=8)), "PISO": blocos((170, 146, 108), 32, 32), "ASFALTO": imagem(base((92, 90, 86), grao=8)),
        "MADEIRA": imagem(tabuas((116, 82, 48))), "SITIO": chao_sitio(),
        "CEUDIA": ceu((96, 136, 190), (226, 206, 160), (164, 128, 84), (255, 244, 200)),
        "CEUTARDE": ceu((84, 66, 110), (232, 140, 72), (74, 46, 40), (255, 200, 110)),
        "CEUNOITE": ceu((14, 18, 40), (54, 60, 88), (10, 12, 20), (226, 226, 210)),
    }.items():
        arq[f"textures/{nome}.png"] = png(img)
    arq |= fonte(17, "FMD") | fonte(30, "FGR")
    arq["graphics/LOJA.png"] = png(menu_compra(itens_da_loja).convert("RGB").convert("RGBA"))
    titulo = Image.new("RGBA", (260, 64))
    ImageDraw.Draw(titulo).text((130, 32), "DUELO", font=ImageFont.truetype(FONTE, 58), fill=(236, 200, 120, 255), stroke_width=4, stroke_fill=(43, 32, 22, 255), anchor="mm")
    arq["graphics/M_DOOM.png"] = png(titulo)
    mira = Image.new("RGBA", (31, 31))
    d = ImageDraw.Draw(mira)
    for a, b in (((15, 1), (15, 10)), ((15, 20), (15, 29)), ((1, 15), (10, 15)), ((20, 15), (29, 15))):
        d.line((*a, *b), fill=(20, 20, 20, 255), width=3)
        d.line((*a, *b), fill=(150, 255, 150, 255), width=2)
    arq["graphics/MIRA.png"] = png(mira)
    for nome, onda in sons().items():
        arq[f"sounds/{nome}.wav"] = som(onda)
    arq["TEXTURES.txt"] = "\n".join(texturas).encode()
    return arq
