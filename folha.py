"""
folha.py — Criação e movimentação das folhas.

As folhas do lírio são lanceoladas, sésseis (presas direto ao caule) e têm
nervuras paralelas, típicas das monocotiledôneas. Cada folha:

* segue uma Bézier quadrática que arqueia e pende pela gravidade;
* dobra-se ao longo da nervura central (duas metades com luz diferente);
* torce em torno do próprio eixo, mostrando às vezes o verso;
* responde ao vento com sua própria mola (rigidez, atraso e tremulação).
"""

from __future__ import annotations

import math
import random
from typing import List

import numpy as np
import pygame

import configuracoes as cfg
from animacao import Mola, RuidoPerlin1D
from ambiente import Iluminacao
from caule import Caule, bezier_quadratica, normais_2d
from particulas import Pincel


def _rotacionar(v: np.ndarray, angulo: float) -> np.ndarray:
    c, s = math.cos(angulo), math.sin(angulo)
    return np.array([v[0] * c - v[1] * s, v[0] * s + v[1] * c])


class Folha:
    """Uma folha lanceolada presa ao caule."""

    SEGMENTOS = 11

    def __init__(self, t_anexo: float, lado: int, comprimento: float, largura: float,
                 angulo: float, atras: bool, ruido: RuidoPerlin1D, aleatorio: random.Random) -> None:
        self.t_anexo = t_anexo
        self.lado = lado
        self.comprimento = comprimento
        self.largura = largura
        self.angulo = angulo
        self.atras = atras
        self.ruido = ruido
        self.semente = aleatorio.uniform(0, 1000)
        self.queda = aleatorio.uniform(0.18, 0.38)          # quanto a ponta pende
        self.torcao_base = aleatorio.uniform(-0.35, 0.55)
        self.fase_margem = aleatorio.uniform(0, math.tau)
        self.mola = Mola(rigidez=aleatorio.uniform(7.0, 14.0), amortecimento=aleatorio.uniform(1.4, 2.4))
        self.mola_torcao = Mola(rigidez=aleatorio.uniform(10.0, 18.0), amortecimento=2.2)
        self.tempo = 0.0
        # textura pontilhada fixa (coordenadas no espaço da folha)
        gerador = np.random.default_rng(int(self.semente * 100))
        quantidade = int(comprimento * largura * 0.4)
        self._tex_s = gerador.uniform(0.02, 0.98, quantidade)
        self._tex_w = gerador.uniform(-1.0, 1.0, quantidade)
        self._tex_claro = gerador.random(quantidade) < 0.55

        s = np.linspace(0.0, 1.0, self.SEGMENTOS + 1)
        perfil = (s ** 0.42) * (1.0 - s) ** 0.95
        self._perfil = perfil / perfil.max()
        self._s = s
        # pontos calculados a cada quadro
        self.centro = np.zeros((self.SEGMENTOS + 1, 2))
        self.normais = np.zeros_like(self.centro)
        self.meia_largura = np.zeros(self.SEGMENTOS + 1)

    # -- física -------------------------------------------------------------------
    def atualizar(self, dt: float, caule: Caule, vento_local: float) -> None:
        self.tempo += dt
        base, tangente = caule.ponto(self.t_anexo)
        direcao = _rotacionar(tangente, self.lado * self.angulo)
        # torque do vento horizontal: proporcional à componente vertical da folha
        torque = vento_local * (0.18 + 0.30 * abs(direcao[1]))
        tremula = self.ruido.valor(self.semente + self.tempo * (2.2 + abs(vento_local) * 2.5))
        tremula *= 0.05 * (0.25 + abs(vento_local))
        lenta = self.ruido.fbm(self.semente * 0.3 + self.tempo * 0.3, 2) * 0.06
        dobra = self.mola.atualizar(torque + tremula + lenta, dt)

        alvo_torcao = self.torcao_base + vento_local * 0.35 * self.lado + \
            self.ruido.valor(self.semente + 50 + self.tempo * 0.9) * 0.28
        torcao = self.mola_torcao.atualizar(alvo_torcao, dt)

        L = self.comprimento
        p0 = base
        d1 = _rotacionar(direcao, dobra * 0.45)
        d2 = _rotacionar(direcao, dobra * 1.25)
        p1 = p0 + d1 * L * 0.55
        # a ponta pende pela gravidade (e um pouco mais quando o vento a dobra)
        p2 = p0 + d2 * L * 0.88 + np.array([0.0, L * (self.queda + abs(dobra) * 0.15)])
        self.centro = bezier_quadratica(p0, p1, p2, self._s)
        self.normais = normais_2d(self.centro)
        ondulacao = 1.0 + 0.05 * np.sin(self._s * 11.0 + self.fase_margem)
        self.fator_torcao = math.cos(torcao)
        self.meia_largura = self.largura * self._perfil * ondulacao

    # -- desenho ------------------------------------------------------------------
    def desenhar(self, superficie: pygame.Surface, iluminacao: Iluminacao) -> None:
        c, n = self.centro, self.normais
        fator = self.fator_torcao
        verso = fator < 0.0
        largura_vista = self.meia_largura * max(0.12, abs(fator))
        borda_a = c + n * largura_vista[:, None]
        borda_b = c - n * largura_vista[:, None]
        # a nervura central fica ligeiramente elevada (vinco da dobra)
        vinco = c + n * (largura_vista * 0.08 * np.sign(fator))[:, None]

        lx, ly = iluminacao.direcao_2d
        luz = iluminacao.cor
        s = self._s
        base_cor = np.array(cfg.COR_FOLHA_VERSO if verso else cfg.COR_FOLHA)
        cor_luz = np.array(cfg.COR_FOLHA_LUZ)
        # base mais sombreada; folhas de trás um pouco mais escuras (profundidade)
        profundidade = 0.80 if self.atras else 1.0
        sombra = (0.55 + 0.45 * np.clip(s / 0.35, 0, 1)) * profundidade
        s_seg = (s[:-1] + s[1:]) * 0.5
        n_seg = (n[:-1] + n[1:]) * 0.5

        cor_media = np.zeros(3)
        for metade, borda in ((1.0, borda_a), (-1.0, borda_b)):
            # metade voltada para a luz recebe mais luz difusa (dobra na nervura central)
            orient = (n_seg[:, 0] * lx + n_seg[:, 1] * ly) * metade * (1.0 if fator >= 0 else -1.0)
            difusa = np.clip(0.5 + 0.5 * orient, 0.0, 1.0)
            k = (iluminacao.ambiente + iluminacao.difusa * difusa) * (sombra[:-1] + sombra[1:]) * 0.5
            mistura = (0.18 + 0.50 * difusa) * (0.75 + 0.25 * np.sin(s_seg * math.pi))
            cores = (base_cor[None, :] * (1 - mistura[:, None]) + cor_luz[None, :] * mistura[:, None])
            cores = np.clip(cores * luz[None, :] * k[:, None] * 0.95 * 255.0, 0, 255)
            cor_media += cores.mean(axis=0) * 0.5
            quads = np.stack([vinco[:-1], vinco[1:], borda[1:], borda[:-1]], axis=1).tolist()
            for quad, cor in zip(quads, cores.astype(np.int32).tolist()):
                pygame.draw.polygon(superficie, cor, quad)

        # nervuras paralelas (monocotiledônea), discretas
        cor_nervura = tuple(int(min(255, c * 1.10 + 6)) for c in cor_media)
        cor_central = tuple(int(min(255, c * 1.25 + 10)) for c in cor_media)
        inicio, fim = 2, self.SEGMENTOS - 1
        for fracao in (0.52,):
            for metade in (1.0, -1.0):
                pts = vinco + n * (largura_vista * fracao * metade)[:, None]
                pygame.draw.aalines(superficie, cor_nervura, False, pts[inicio:fim].tolist())
        pygame.draw.aalines(superficie, cor_central, False, vinco[1:self.SEGMENTOS].tolist())

        # textura de pinceladas: pontos claros e escuros
        t = self._tex_s * self.SEGMENTOS
        k = np.minimum(t.astype(int), self.SEGMENTOS - 1)
        f = (t - k)[:, None]
        centro = vinco[k] * (1 - f) + vinco[k + 1] * f
        normal = n[k] * (1 - f) + n[k + 1] * f
        meia = largura_vista[k] * (1 - f[:, 0]) + largura_vista[k + 1] * f[:, 0]
        p = centro + normal * (self._tex_w * meia * 0.95)[:, None]
        cor_m = np.array(cor_media)
        cores = np.where(self._tex_claro[:, None], np.minimum(255, cor_m * 1.6 + 14), cor_m * 0.35)
        with Pincel(superficie) as pincel:
            pincel.mesclar(p[:, 0], p[:, 1], cores, 0.5)

        # contorno suave, apenas um pouco mais escuro que o limbo
        contorno = np.vstack([borda_a, borda_b[::-1]])
        cor_contorno = tuple(int(c * 0.72) for c in cor_media)
        pygame.draw.aalines(superficie, cor_contorno, True, contorno.tolist())


def criar_folhas(ruido: RuidoPerlin1D, aleatorio: random.Random) -> List[Folha]:
    """Distribui as folhas alternadamente ao longo do caule, menores no alto."""
    folhas: List[Folha] = []
    n = cfg.QUANTIDADE_FOLHAS
    for i in range(n):
        fracao = i / max(1, n - 1)
        t = 0.05 + fracao * 0.36 + aleatorio.uniform(-0.02, 0.02)
        lado = 1 if i % 2 == 0 else -1
        comprimento = (215 - 80 * fracao) * aleatorio.uniform(0.88, 1.1)
        largura = (15.5 - 4.5 * fracao) * aleatorio.uniform(0.9, 1.1)
        angulo = math.radians(aleatorio.uniform(28, 52) + 10 * fracao)
        atras = (i % 3 == 1)
        folhas.append(Folha(t, lado, comprimento, largura, angulo, atras, ruido, aleatorio))
    return folhas
