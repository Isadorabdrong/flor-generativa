"""
ambiente.py — Iluminação e cenários.

Constrói proceduralmente o fundo (gradientes de céu, névoa, vinheta),
as estrelas discretas, as luzes desfocadas (bokeh) que dão profundidade,
o halo suave atrás da flor e o modelo de iluminação usado no sombreamento
das pétalas, folhas e caule.
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass
from typing import List, Tuple

import numpy as np
import pygame

import configuracoes as cfg
from animacao import interpolar, misturar_cor
from particulas import SpritesBrilho


@dataclass
class Iluminacao:
    """Estado da luz em um instante (interpolado entre noite e dia)."""
    direcao: np.ndarray       # vetor unitário que aponta para a fonte de luz
    cor: np.ndarray           # cor da luz (0..1)
    ambiente: float
    difusa: float

    @property
    def direcao_2d(self) -> Tuple[float, float]:
        """Direção da luz projetada na tela (normalizada)."""
        x, y = float(self.direcao[0]), float(self.direcao[1])
        n = math.hypot(x, y) or 1.0
        return x / n, y / n


@dataclass
class Estrela:
    x: float
    y: float
    brilho: float
    frequencia: float
    fase: float
    grande: bool


@dataclass
class Bokeh:
    x: float
    y: float
    raio: float
    profundidade: float
    cor: Tuple[float, float, float]
    intensidade: float
    fase: float


def _normalizar(v) -> np.ndarray:
    v = np.asarray(v, dtype=float)
    return v / (np.linalg.norm(v) or 1.0)


class Ambiente:
    """Cenário procedural com transição dia/noite."""

    def __init__(self, brilhos: SpritesBrilho, semente: int | None) -> None:
        self.brilhos = brilhos
        self.aleatorio = random.Random(semente)
        self.largura, self.altura = cfg.LARGURA, cfg.ALTURA
        self._fundo_noite = self._criar_fundo(cfg.CEU_NOITE, noite=True)
        self._fundo_dia = self._criar_fundo(cfg.CEU_DIA, noite=False)
        self._fundo_misturado = self._fundo_noite.copy()
        self._luz_cache = -1.0
        self.estrelas = self._criar_estrelas()
        self.bokehs = self._criar_bokeh()
        self.tempo = 0.0

    # -- construção procedural ----------------------------------------------
    def _criar_fundo(self, ceu, noite: bool) -> pygame.Surface:
        """Gradiente vertical + brilhos radiais + névoa + vinheta (pré-calculado)."""
        L, A = self.largura, self.altura
        x = np.linspace(0.0, 1.0, L)[:, None]
        y = np.linspace(0.0, 1.0, A)[None, :]
        topo, base = np.array(ceu[0]), np.array(ceu[1])
        t = y ** 1.35
        img = topo[None, None, :] * (1 - t[..., None]) + base[None, None, :] * t[..., None]
        img = np.broadcast_to(img, (L, A, 3)).copy()

        aspecto = L / A
        if noite:
            # brilho lunar frio no alto à direita
            fx, fy, raio, cor, forca = 0.86, 0.10, 0.55, np.array([0.30, 0.38, 0.62]), 0.10
        else:
            # luz quente e difusa no alto à esquerda
            fx, fy, raio, cor, forca = 0.14, 0.06, 0.70, np.array([0.90, 0.85, 0.78]), 0.09
        d2 = ((x - fx) * aspecto) ** 2 + (y - fy) ** 2
        img += cor[None, None, :] * (np.exp(-d2 / (raio * raio)) * forca)[..., None]

        # névoa baixa: sensação de profundidade atmosférica
        nevoa = np.exp(-((1.0 - y) / 0.22) ** 2) * (0.035 if noite else 0.045)
        cor_nevoa = np.array([0.35, 0.45, 0.60]) if noite else np.array([0.85, 0.85, 0.80])
        img += cor_nevoa[None, None, :] * np.broadcast_to(nevoa, (L, A))[..., None]

        # vinheta suave
        dv = ((x - 0.5) * 1.25) ** 2 + ((y - 0.48) * 1.1) ** 2
        vinheta = 1.0 - np.clip(dv * (0.85 if noite else 0.65), 0.0, 0.75) ** 1.4
        img *= vinheta[..., None]

        # leve granulação para evitar faixas no gradiente
        granulacao = np.random.default_rng(3 if noite else 4).normal(0.0, 0.0035, (L, A, 1))
        img = np.clip(img + granulacao, 0.0, 1.0)
        return pygame.surfarray.make_surface((img * 255).astype(np.uint8)).convert()

    def _criar_estrelas(self) -> List[Estrela]:
        a = self.aleatorio
        estrelas = []
        for _ in range(cfg.QUANTIDADE_ESTRELAS):
            y = a.random() ** 1.6 * self.altura * 0.85  # mais densas no alto
            estrelas.append(Estrela(
                x=a.uniform(0, self.largura), y=y,
                brilho=a.uniform(0.15, 0.75) * (1.0 - y / self.altura) ** 0.5,
                frequencia=a.uniform(0.3, 2.2), fase=a.uniform(0, math.tau),
                grande=a.random() < 0.05,
            ))
        return estrelas

    def _criar_bokeh(self) -> List[Bokeh]:
        a = self.aleatorio
        paleta = [(0.55, 0.65, 0.95), (0.95, 0.78, 0.55), (0.70, 0.90, 0.80), (0.90, 0.70, 0.85)]
        bokehs = []
        for _ in range(cfg.QUANTIDADE_BOKEH):
            profundidade = a.uniform(0.1, 0.5)
            bokehs.append(Bokeh(
                x=a.uniform(0, self.largura), y=a.uniform(self.altura * 0.1, self.altura * 0.95),
                raio=a.uniform(26, 85) * (0.6 + profundidade), profundidade=profundidade,
                cor=a.choice(paleta), intensidade=a.uniform(0.05, 0.13), fase=a.uniform(0, math.tau),
            ))
        return bokehs

    # -- iluminação ------------------------------------------------------------
    @staticmethod
    def iluminacao(luz: float) -> Iluminacao:
        n, d = cfg.LUZ_NOITE, cfg.LUZ_DIA
        direcao = _normalizar(np.array(n["direcao"]) * (1 - luz) + np.array(d["direcao"]) * luz)
        cor = np.array(n["cor"]) * (1 - luz) + np.array(d["cor"]) * luz
        return Iluminacao(direcao=direcao, cor=cor,
                          ambiente=interpolar(n["ambiente"], d["ambiente"], luz),
                          difusa=interpolar(n["difusa"], d["difusa"], luz))

    # -- atualização e desenho -------------------------------------------------
    def atualizar(self, dt: float, vento: float) -> None:
        self.tempo += dt
        for b in self.bokehs:
            b.x += (vento * 6.0 + 1.5) * b.profundidade * dt
            if b.x - b.raio > self.largura + 60:
                b.x = -b.raio - 40
            elif b.x + b.raio < -60:
                b.x = self.largura + b.raio + 40

    def desenhar_fundo(self, superficie: pygame.Surface, luz: float, paralaxe: Tuple[float, float]) -> None:
        if cfg.FUNDO_LIMPO:
            superficie.fill((0, 0, 0))   # só preto: as flores são o único elemento
            return
        # Mistura dos fundos só é refeita quando a luz muda de forma perceptível
        if abs(luz - self._luz_cache) > 0.004:
            self._fundo_misturado.blit(self._fundo_noite, (0, 0))
            dia = self._fundo_dia
            dia.set_alpha(int(luz * 255))
            self._fundo_misturado.blit(dia, (0, 0))
            self._luz_cache = luz
        superficie.blit(self._fundo_misturado, (0, 0))

        # estrelas discretas (somem com o dia)
        visibilidade = (1.0 - luz) ** 1.5
        if visibilidade > 0.02:
            for e in self.estrelas:
                cintila = 0.65 + 0.35 * math.sin(self.tempo * e.frequencia + e.fase)
                v = e.brilho * cintila * visibilidade
                px, py = e.x + paralaxe[0] * 0.08, e.y + paralaxe[1] * 0.08
                if e.grande:
                    self.brilhos.desenhar(superficie, px, py, 7, (0.8, 0.85, 1.0), v * 0.8, 3.0)
                c = int(255 * min(1.0, v))
                if c > 8:
                    cor_fundo = superficie.get_at((int(px) % self.largura, int(py) % self.altura))
                    cor = (min(255, cor_fundo[0] + int(c * 0.86)), min(255, cor_fundo[1] + int(c * 0.9)),
                           min(255, cor_fundo[2] + c))
                    superficie.set_at((int(px), int(py)), cor)

        # luzes desfocadas ao fundo (profundidade de campo)
        for b in self.bokehs:
            respiracao = 0.75 + 0.25 * math.sin(self.tempo * 0.3 + b.fase)
            cor = misturar_cor(b.cor, (1.0, 0.95, 0.85), luz * 0.5)
            intensidade = b.intensidade * respiracao * (1.0 - luz * 0.45)
            self.brilhos.desenhar(superficie, b.x + paralaxe[0] * b.profundidade,
                                  b.y + paralaxe[1] * b.profundidade, b.raio, cor, intensidade, 1.25)

    def desenhar_halo(self, superficie: pygame.Surface, centro: Tuple[float, float], luz: float,
                      raio: float) -> None:
        """Brilho suave atrás da flor: destaca o elemento principal da composição."""
        if cfg.FUNDO_LIMPO:
            return
        cor = misturar_cor((0.45, 0.55, 0.85), (0.95, 0.85, 0.85), luz)
        intensidade = interpolar(0.10, 0.07, luz)
        self.brilhos.desenhar(superficie, centro[0], centro[1], raio, cor, intensidade, 1.6)
