"""
caule.py — Geometria e movimentação do caule.

O caule é uma curva de Bézier cúbica cuja flexão é simulada como uma haste
elástica: um ângulo de flexão (mola amortecida) responde ao vento, e o
deslocamento cresce com o quadrado da altura, como numa viga em balanço.
Aqui também ficam funções geométricas reutilizadas por folhas e estames.
"""

from __future__ import annotations

import math
from typing import Sequence, Tuple

import numpy as np
import pygame

import configuracoes as cfg
from animacao import Mola, RuidoPerlin1D
from ambiente import Iluminacao
from particulas import Pincel


# ---------------------------------------------------------------------------
# Geometria de Bézier
# ---------------------------------------------------------------------------
def bezier_cubica(p0, p1, p2, p3, t: np.ndarray) -> np.ndarray:
    """Pontos de uma Bézier cúbica para os parâmetros `t` (array)."""
    t = np.asarray(t, dtype=float)[:, None]
    u = 1.0 - t
    return (u ** 3) * p0 + 3 * (u ** 2) * t * p1 + 3 * u * (t ** 2) * p2 + (t ** 3) * p3


def bezier_cubica_derivada(p0, p1, p2, p3, t: np.ndarray) -> np.ndarray:
    t = np.asarray(t, dtype=float)[:, None]
    u = 1.0 - t
    return 3 * (u ** 2) * (p1 - p0) + 6 * u * t * (p2 - p1) + 3 * (t ** 2) * (p3 - p2)


def bezier_quadratica(p0, p1, p2, t: np.ndarray) -> np.ndarray:
    t = np.asarray(t, dtype=float)[:, None]
    u = 1.0 - t
    return (u ** 2) * p0 + 2 * u * t * p1 + (t ** 2) * p2


def normais_2d(pontos: np.ndarray) -> np.ndarray:
    """Normais unitárias (perpendiculares à esquerda) de uma polilinha 2D."""
    tangentes = np.gradient(pontos, axis=0)
    comprimento = np.linalg.norm(tangentes, axis=1, keepdims=True)
    tangentes = tangentes / np.maximum(comprimento, 1e-6)
    return np.stack([-tangentes[:, 1], tangentes[:, 0]], axis=1)


def cor_255(cor: Sequence[float]) -> Tuple[int, int, int]:
    """Converte uma cor 0..1 em tupla inteira 0..255."""
    r, g, b = np.clip(np.asarray(cor, dtype=float) * 255.0, 0, 255).astype(int).tolist()
    return r, g, b


def desenhar_tubo(superficie: pygame.Surface, pontos: np.ndarray, larguras: np.ndarray,
                  cor_base: Sequence[float], cor_luz: Sequence[float], iluminacao: Iluminacao,
                  brilho: float = 1.0) -> None:
    """
    Desenha uma haste cilíndrica afunilada (caule, pedicelo, filamento, estilete).

    O sombreamento simula um cilindro: lado escuro, faixa iluminada voltada
    para a luz e um fio de reflexo especular.
    """
    if len(pontos) < 2:
        return
    normais = normais_2d(pontos)
    lx, ly = iluminacao.direcao_2d
    # lado da normal voltado para a luz (+1 ou -1, por ponto)
    lado_luz = np.sign(normais[:, 0] * lx + normais[:, 1] * ly + 1e-6)[:, None]
    meia = (larguras * 0.5)[:, None]
    esquerda = pontos + normais * meia
    direita = pontos - normais * meia
    contorno = np.vstack([esquerda, direita[::-1]])

    luz = iluminacao.cor * brilho
    escuro = cor_255(np.array(cor_base) * luz * (iluminacao.ambiente + 0.15))
    medio = cor_255(np.array(cor_base) * luz * (iluminacao.ambiente + iluminacao.difusa * 0.55))
    claro = cor_255(np.array(cor_luz) * luz * (iluminacao.ambiente + iluminacao.difusa * 0.75))
    reflexo = cor_255(np.minimum(1.0, np.array(cor_luz) * 1.35) * luz)

    pygame.draw.polygon(superficie, escuro, contorno.tolist())
    # faixa principal: deslocada em direção à luz
    centro_luz = pontos + normais * lado_luz * meia * 0.22
    faixa = np.vstack([centro_luz + normais * meia * 0.62, (centro_luz - normais * meia * 0.62)[::-1]])
    pygame.draw.polygon(superficie, medio, faixa.tolist())
    faixa_clara = pontos + normais * lado_luz * meia * 0.38
    largura_clara = meia * 0.26
    faixa2 = np.vstack([faixa_clara + normais * largura_clara, (faixa_clara - normais * largura_clara)[::-1]])
    pygame.draw.polygon(superficie, claro, faixa2.tolist())
    if float(np.max(larguras)) > 3.0:
        pygame.draw.aalines(superficie, reflexo, False, (pontos + normais * lado_luz * meia * 0.45).tolist())
    # contorno antisserrilhado
    pygame.draw.aalines(superficie, escuro, False, esquerda.tolist())
    pygame.draw.aalines(superficie, escuro, False, direita.tolist())


# ---------------------------------------------------------------------------
# Textura pontilhada (mesmo traço "pintado" das pétalas)
# ---------------------------------------------------------------------------
def texturizar_tubo(superficie: pygame.Surface, pontos: np.ndarray, larguras: np.ndarray,
                    cor_luz: Sequence[float], iluminacao: Iluminacao, gerador: np.random.Generator,
                    densidade: float = 0.8) -> None:
    """Salpica pontos claros e escuros ao longo da haste e fiapos nas bordas."""
    comprimento = float(np.sum(np.linalg.norm(np.diff(pontos, axis=0), axis=1)))
    quantidade = int(comprimento * densidade * max(1.0, float(np.mean(larguras)) / 4.0))
    if quantidade < 4:
        return
    t = gerador.random(quantidade) * (len(pontos) - 1)
    k = np.minimum(t.astype(int), len(pontos) - 2)
    f = (t - k)[:, None]
    centro = pontos[k] * (1 - f) + pontos[k + 1] * f
    normais = normais_2d(pontos)
    n = normais[k] * (1 - f) + normais[k + 1] * f
    meia = (larguras[k] * (1 - f[:, 0]) + larguras[k + 1] * f[:, 0]) * 0.5
    desvio = gerador.uniform(-1.0, 1.0, quantidade)
    p = centro + n * (desvio * meia)[:, None]
    lx, ly = iluminacao.direcao_2d
    lado_luz = np.clip(0.5 + 0.5 * desvio * np.sign(n[:, 0] * lx + n[:, 1] * ly), 0, 1)
    cor = np.array(cor_luz) * iluminacao.cor * 255.0
    claro = gerador.random(quantidade) < 0.6
    cores = np.where(claro[:, None], cor[None, :] * (0.7 + 0.6 * lado_luz[:, None]),
                     cor[None, :] * 0.25)
    with Pincel(superficie) as pincel:
        pincel.mesclar(p[:, 0], p[:, 1], cores, 0.45)
        # fiapos finos saindo das bordas
        fiapos = quantidade // 6
        idx = gerador.integers(0, len(pontos), fiapos)
        lado = np.where(gerador.random(fiapos) < 0.5, -1.0, 1.0)
        raiz = pontos[idx] + normais[idx] * (larguras[idx] * 0.5 * lado)[:, None]
        passos = np.linspace(0, 1, 4)[None, :]
        comp = gerador.uniform(2.0, 5.0, fiapos)[:, None]
        x = raiz[:, 0:1] + normais[idx, 0:1] * lado[:, None] * comp * passos
        y = raiz[:, 1:2] + normais[idx, 1:2] * lado[:, None] * comp * passos
        alfa = np.broadcast_to(0.5 * (1 - passos), x.shape)
        pincel.mesclar(x.ravel(), y.ravel(), cor, alfa.ravel())


# ---------------------------------------------------------------------------
# Caule
# ---------------------------------------------------------------------------
class Caule:
    """Caule principal do lírio, com flexão física ao vento."""

    AMOSTRAS = 32

    def __init__(self, ruido: RuidoPerlin1D) -> None:
        self.ruido = ruido
        self.base = np.array([cfg.POSICAO_BASE_CAULE[0] * cfg.LARGURA, cfg.POSICAO_BASE_CAULE[1] * cfg.ALTURA])
        self.topo_repouso = np.array([cfg.POSICAO_TOPO_CAULE[0] * cfg.LARGURA,
                                      cfg.POSICAO_TOPO_CAULE[1] * cfg.ALTURA])
        self.comprimento = float(np.linalg.norm(self.topo_repouso - self.base))
        # flexão lateral (rad) e um segundo modo mais rápido (tremor do topo)
        self.flexao = Mola(rigidez=5.0, amortecimento=1.5)
        self.tremor = Mola(rigidez=45.0, amortecimento=4.0)
        self.tempo = 0.0
        self._controle = self._pontos_controle(0.0, 0.0)
        self.pontos = bezier_cubica(*self._controle, np.linspace(0, 1, self.AMOSTRAS))

    def _pontos_controle(self, flexao: float, tremor: float) -> Tuple[np.ndarray, ...]:
        b, topo, L = self.base, self.topo_repouso, self.comprimento

        def deslocar(p: np.ndarray, t: float) -> np.ndarray:
            # viga em balanço: deslocamento ~ t², com encurtamento vertical
            ang = flexao * t + tremor * t ** 3
            dx = math.sin(ang) * L * t * 0.55
            dy = (1.0 - math.cos(ang)) * L * t * 0.55
            return p + np.array([dx, dy])

        p1 = b + np.array([-0.07 * L, -0.38 * L])
        p2 = topo + np.array([0.06 * L, 0.32 * L])
        return b, deslocar(p1, 0.38), deslocar(p2, 0.75), deslocar(topo, 1.0)

    def atualizar(self, dt: float, vento: float, empurrao: float = 0.0) -> None:
        self.tempo += dt
        ruido = self.ruido.fbm(self.tempo * 0.35 + 300.0, 2) * 0.012
        alvo = vento * 0.06 + ruido
        self.flexao.atualizar(alvo, dt, forca=empurrao)
        tremor_alvo = self.ruido.valor(self.tempo * 2.1 + 77.0) * 0.010 * (0.2 + abs(vento))
        self.tremor.atualizar(tremor_alvo, dt)
        self._controle = self._pontos_controle(self.flexao.valor, self.tremor.valor)
        self.pontos = bezier_cubica(*self._controle, np.linspace(0, 1, self.AMOSTRAS))

    # -- consultas --------------------------------------------------------------
    @property
    def topo(self) -> np.ndarray:
        return self.pontos[-1]

    @property
    def inclinacao(self) -> float:
        """Rotação aplicada ao que está no topo (acompanha a flexão do caule)."""
        return self.flexao.valor * 1.15 + self.tremor.valor * 1.6

    def ponto(self, t: float) -> Tuple[np.ndarray, np.ndarray]:
        """Ponto e tangente unitária no parâmetro t (0 = base, 1 = topo)."""
        p = bezier_cubica(*self._controle, np.array([t]))[0]
        d = bezier_cubica_derivada(*self._controle, np.array([t]))[0]
        return p, d / (np.linalg.norm(d) or 1.0)

    def largura(self, t: np.ndarray) -> np.ndarray:
        return 13.0 * (1.0 - t) + 6.0 * t

    def desenhar(self, superficie: pygame.Surface, iluminacao: Iluminacao) -> None:
        t = np.linspace(0, 1, self.AMOSTRAS)
        larguras = self.largura(t)
        desenhar_tubo(superficie, self.pontos, larguras, cfg.COR_CAULE, cfg.COR_CAULE_LUZ, iluminacao)
        gerador = np.random.default_rng(5)  # mesma textura a cada quadro: sem cintilação
        texturizar_tubo(superficie, self.pontos, larguras, cfg.COR_CAULE_LUZ, iluminacao, gerador)


class Pedicelo:
    """Haste curta que liga uma flor ao caule, com sua própria mola ao vento."""

    AMOSTRAS = 14

    def __init__(self, t: float, deslocamento: Tuple[float, float], eixo: Tuple[float, float, float],
                 aleatorio) -> None:
        self.t = t
        self.deslocamento = np.array(deslocamento, dtype=float)
        e = np.array(eixo[:2], dtype=float)
        self.eixo2d = e / (np.linalg.norm(e) or 1.0)
        self.tamanho = float(np.linalg.norm(self.deslocamento))
        self.mola = Mola(rigidez=aleatorio.uniform(8.0, 13.0), amortecimento=aleatorio.uniform(1.6, 2.4))
        self.semente = aleatorio.uniform(0, 1000)
        self.origem = np.zeros(2)
        self.pontos = np.zeros((self.AMOSTRAS, 2))
        self.angulo = 0.0

    def atualizar(self, dt: float, caule: Caule, vento: float, ruido: RuidoPerlin1D, tempo: float,
                  carga: float = 0.0) -> None:
        alvo = vento * 0.07 + ruido.valor(self.semente + tempo * 0.5) * 0.03
        self.mola.atualizar(alvo, dt, forca=carga)
        self.angulo = self.mola.valor + caule.flexao.valor * 0.5
        base, _ = caule.ponto(self.t)
        if self.tamanho < 1.0:
            self.origem = base
            self.pontos = np.repeat(base[None, :], 2, axis=0)
            return
        c, s = math.cos(self.angulo), math.sin(self.angulo)
        rot = np.array([[c, -s], [s, c]])
        d = rot @ self.deslocamento
        self.origem = base + d
        T = self.tamanho
        p1 = base + rot @ (self.deslocamento * 0.45 + np.array([0.0, -0.40 * T]))
        p2 = self.origem - (rot @ self.eixo2d) * 0.30 * T + np.array([0.0, 0.10 * T])
        self.pontos = bezier_cubica(base, p1, p2, self.origem, np.linspace(0, 1, self.AMOSTRAS))

    def desenhar(self, superficie: pygame.Surface, iluminacao: Iluminacao) -> None:
        if self.tamanho < 1.0:
            return
        larguras = np.linspace(7.0, 4.5, self.AMOSTRAS)
        desenhar_tubo(superficie, self.pontos, larguras, cfg.COR_CAULE, cfg.COR_CAULE_LUZ, iluminacao)
        gerador = np.random.default_rng(int(self.semente))
        texturizar_tubo(superficie, self.pontos, larguras, cfg.COR_CAULE_LUZ, iluminacao, gerador)
