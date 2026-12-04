"""
particulas.py — Partículas de pólen, pontos luminosos e brilhos.

* `SpritesBrilho`: gera (e guarda em cache) halos radiais gaussianos usados
  com mistura aditiva, criando brilho suave sem imagens externas.
* `SistemaParticulas`: pólen ambiente flutuante (vaga-lumes à noite) e
  explosões delicadas de pólen quando a flor é tocada.
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass
from typing import Dict, List, Sequence, Tuple

import numpy as np
import pygame

import configuracoes as cfg
from animacao import RuidoPerlin1D, interpolar, misturar_cor


# ---------------------------------------------------------------------------
# Sprites de brilho
# ---------------------------------------------------------------------------
class SpritesBrilho:
    """Cache de halos radiais (superfícies RGB para mistura aditiva)."""

    NIVEIS = 24  # quantização da intensidade para reaproveitar superfícies

    def __init__(self) -> None:
        self._cache: Dict[Tuple[int, Tuple[int, int, int], int, float], pygame.Surface] = {}

    def obter(self, raio: float, cor: Sequence[float], intensidade: float,
              dureza: float = 2.4) -> pygame.Surface:
        """
        Retorna um halo de `raio` pixels. `cor` em 0..1, `intensidade` em 0..1.
        `dureza` controla o decaimento gaussiano (maior = núcleo mais concentrado).
        """
        r = max(1, int(round(raio)))
        nivel = int(round(max(0.0, min(1.0, intensidade)) * self.NIVEIS))
        cor_q = tuple(int(round(c * 15)) for c in cor)
        chave = (r, cor_q, nivel, round(dureza, 1))
        sprite = self._cache.get(chave)
        if sprite is None:
            sprite = self._criar(r, [c / 15.0 for c in cor_q], nivel / self.NIVEIS, dureza)
            if len(self._cache) > 1500:
                self._cache.clear()
            self._cache[chave] = sprite
        return sprite

    @staticmethod
    def _criar(raio: int, cor: Sequence[float], intensidade: float, dureza: float) -> pygame.Surface:
        tamanho = raio * 2 + 1
        eixo = np.linspace(-1.0, 1.0, tamanho)
        dx, dy = np.meshgrid(eixo, eixo, indexing="ij")
        d2 = dx * dx + dy * dy
        queda = np.exp(-d2 * dureza * dureza) * np.clip(1.0 - d2, 0.0, 1.0)
        rgb = np.empty((tamanho, tamanho, 3), dtype=np.uint8)
        for canal in range(3):
            rgb[..., canal] = np.clip(queda * cor[canal] * intensidade * 255.0, 0, 255).astype(np.uint8)
        return pygame.surfarray.make_surface(rgb)

    def desenhar(self, superficie: pygame.Surface, x: float, y: float, raio: float,
                 cor: Sequence[float], intensidade: float, dureza: float = 2.4) -> None:
        if intensidade <= 0.01 or raio < 0.5:
            return
        sprite = self.obter(raio, cor, intensidade, dureza)
        metade = sprite.get_width() // 2
        superficie.blit(sprite, (int(x) - metade, int(y) - metade), special_flags=pygame.BLEND_RGB_ADD)


# ---------------------------------------------------------------------------
# Partículas
# ---------------------------------------------------------------------------
@dataclass
class Particula:
    x: float
    y: float
    vx: float
    vy: float
    tamanho: float
    profundidade: float      # 0.3 (longe) .. 1.0 (perto): parallax e escala
    fase: float
    frequencia: float
    vida: float = -1.0       # < 0 significa partícula permanente (ambiente)
    vida_maxima: float = 1.0
    semente: float = 0.0


class SistemaParticulas:
    """Pólen ambiente, vaga-lumes noturnos e explosões de pólen."""

    def __init__(self, brilhos: SpritesBrilho, ruido: RuidoPerlin1D, semente: int | None) -> None:
        self.brilhos = brilhos
        self.ruido = ruido
        self.aleatorio = random.Random(semente)
        self.ambiente: List[Particula] = [self._nova_ambiente(inicial=True)
                                          for _ in range(cfg.QUANTIDADE_POLEN_AMBIENTE)]
        self.explosoes: List[Particula] = []
        self.tempo = 0.0

    # -- criação -------------------------------------------------------------
    def _nova_ambiente(self, inicial: bool = False) -> Particula:
        a = self.aleatorio
        profundidade = a.uniform(0.25, 1.0)
        y = a.uniform(0, cfg.ALTURA) if inicial else cfg.ALTURA + 10
        return Particula(
            x=a.uniform(-20, cfg.LARGURA + 20), y=y,
            vx=0.0, vy=-a.uniform(4.0, 14.0) * profundidade,
            tamanho=a.uniform(0.6, 1.8) * (0.5 + profundidade),
            profundidade=profundidade,
            fase=a.uniform(0, math.tau), frequencia=a.uniform(0.4, 1.6),
            semente=a.uniform(0, 500),
        )

    def emitir_polen(self, pontos: Sequence[Tuple[float, float]], quantidade: int) -> None:
        """Explosão delicada de pólen a partir dos pontos dados (anteras)."""
        if not pontos:
            return
        a = self.aleatorio
        for i in range(quantidade):
            ox, oy = pontos[i % len(pontos)]
            angulo = a.uniform(0, math.tau)
            velocidade = a.uniform(15.0, 95.0)
            vida = a.uniform(1.8, 4.2)
            self.explosoes.append(Particula(
                x=ox + a.uniform(-3, 3), y=oy + a.uniform(-3, 3),
                vx=math.cos(angulo) * velocidade, vy=math.sin(angulo) * velocidade - 25.0,
                tamanho=a.uniform(0.7, 2.0), profundidade=1.0,
                fase=a.uniform(0, math.tau), frequencia=a.uniform(1.5, 4.0),
                vida=vida, vida_maxima=vida, semente=a.uniform(0, 500),
            ))

    def limpar(self) -> None:
        self.explosoes.clear()

    # -- atualização ---------------------------------------------------------
    def atualizar(self, dt: float, vento: float, luz: float,
                  flor: Tuple[float, float] | None = None) -> None:
        self.tempo += dt
        t = self.tempo
        for p in self.ambiente:
            deriva = self.ruido.valor(p.semente + t * 0.15) * 14.0
            alvo_vx = (vento * 55.0 + deriva) * p.profundidade
            p.vx += (alvo_vx - p.vx) * min(1.0, dt * 1.5)
            # à noite os vaga-lumes vagueiam mais
            vagar = self.ruido.valor(p.semente * 1.7 + t * 0.35) * (6.0 + 14.0 * (1.0 - luz))
            p.x += p.vx * dt
            p.y += (p.vy + vagar) * dt
            if p.y < -15 or p.x < -40 or p.x > cfg.LARGURA + 40:
                nova = self._nova_ambiente()
                if p.x < -40:
                    nova.x, nova.y = cfg.LARGURA + 30, self.aleatorio.uniform(0, cfg.ALTURA)
                elif p.x > cfg.LARGURA + 40:
                    nova.x, nova.y = -30, self.aleatorio.uniform(0, cfg.ALTURA)
                p.__dict__.update(nova.__dict__)

        vivas: List[Particula] = []
        for p in self.explosoes:
            p.vida -= dt
            if p.vida <= 0:
                continue
            arrasto = math.exp(-1.6 * dt)
            p.vx = p.vx * arrasto + vento * 60.0 * dt
            p.vy = p.vy * arrasto + 9.0 * dt  # gravidade leve: o pólen quase flutua
            p.vx += self.ruido.valor(p.semente + t * 0.8) * 20.0 * dt
            p.x += p.vx * dt
            p.y += p.vy * dt
            vivas.append(p)
        self.explosoes = vivas

    # -- desenho -------------------------------------------------------------
    def _cor_ambiente(self, luz: float) -> Tuple[float, float, float]:
        return misturar_cor(cfg.COR_VAGALUME, cfg.COR_POLEN, luz)

    def desenhar_fundo(self, superficie: pygame.Surface, luz: float, paralaxe: Tuple[float, float]) -> None:
        if cfg.FUNDO_LIMPO:
            return
        self._desenhar_ambiente(superficie, luz, paralaxe, distantes=True)

    def desenhar_frente(self, superficie: pygame.Surface, luz: float, paralaxe: Tuple[float, float]) -> None:
        if not cfg.FUNDO_LIMPO:   # pólen flutuante só no cenário completo
            self._desenhar_ambiente(superficie, luz, paralaxe, distantes=False)
        cor = cfg.COR_POLEN
        for p in self.explosoes:
            fracao = p.vida / p.vida_maxima
            # aparece rápido, some devagar
            alfa = min(1.0, (1.0 - fracao) * 8.0) * fracao ** 0.7
            cintila = 0.75 + 0.25 * math.sin(self.tempo * p.frequencia * 3.0 + p.fase)
            intensidade = alfa * cintila
            self.brilhos.desenhar(superficie, p.x, p.y, 5.0 + p.tamanho * 3.0, cor, intensidade * 0.55)
            nucleo = tuple(int(min(255, c * 255 * (0.55 + 0.45 * intensidade))) for c in cor)
            if intensidade > 0.15:
                pygame.draw.circle(superficie, nucleo, (int(p.x), int(p.y)), max(1, int(p.tamanho)))

    def _desenhar_ambiente(self, superficie: pygame.Surface, luz: float,
                           paralaxe: Tuple[float, float], distantes: bool) -> None:
        cor = self._cor_ambiente(luz)
        noite = 1.0 - luz
        for p in self.ambiente:
            if (p.profundidade < 0.62) != distantes:
                continue
            px = p.x + paralaxe[0] * p.profundidade
            py = p.y + paralaxe[1] * p.profundidade
            pulso = 0.5 + 0.5 * math.sin(self.tempo * p.frequencia + p.fase)
            # de dia: grãos de pólen discretos; à noite: pontos luminosos pulsantes
            intensidade = interpolar(0.22, 0.30 + 0.70 * pulso ** 2.5, noite) * (0.35 + 0.65 * p.profundidade)
            raio = (3.5 + p.tamanho * 2.5) * (1.0 + noite * 0.9)
            self.brilhos.desenhar(superficie, px, py, raio, cor, intensidade * 0.6)
            if intensidade > 0.2:
                brilho = int(150 + 105 * min(1.0, intensidade))
                nucleo = tuple(int(c * brilho) for c in cor)
                superficie.set_at((int(px), int(py)), nucleo)


# ---------------------------------------------------------------------------
# Pincel: pintura por pontos direto no buffer de pixels
# ---------------------------------------------------------------------------
_DESLOCAMENTOS = {
    1: (np.array([0]), np.array([0])),
    2: (np.array([0, 1, 0, 1]), np.array([0, 0, 1, 1])),
    3: (np.array([-1, 0, 1, -1, 0, 1, -1, 0, 1]), np.array([-1, -1, -1, 0, 0, 0, 1, 1, 1])),
}


class Pincel:
    """
    Pinta pontos de tinta diretamente nos pixels de uma superfície.

    Usa a visão 2D de inteiros (um pixel = um inteiro de 32 bits), o que torna
    a escrita de dezenas de milhares de pontos por quadro rápida em NumPy.
    Uso:  with Pincel(superficie) as pincel: pincel.pintar(...)
    """

    def __init__(self, superficie: pygame.Surface) -> None:
        self.superficie = superficie
        r, g, b, _ = superficie.get_shifts()
        self._deslocamentos = (np.uint32(r), np.uint32(g), np.uint32(b))
        self._alfa = np.uint32(superficie.get_masks()[3])
        self.pixels: np.ndarray | None = None

    def __enter__(self) -> "Pincel":
        self.pixels = pygame.surfarray.pixels2d(self.superficie)
        return self

    def __exit__(self, *_: object) -> None:
        self.pixels = None  # libera a trava da superfície

    def _empacotar(self, cores: np.ndarray) -> np.ndarray:
        c = np.clip(cores, 0, 255).astype(np.uint32)
        r, g, b = self._deslocamentos
        return (c[..., 0] << r) | (c[..., 1] << g) | (c[..., 2] << b) | self._alfa

    def _desempacotar(self, valores: np.ndarray) -> np.ndarray:
        r, g, b = self._deslocamentos
        mascara = np.uint32(255)
        return np.stack([(valores >> r) & mascara, (valores >> g) & mascara, (valores >> b) & mascara],
                        axis=-1).astype(np.float32)

    def pintar(self, x: np.ndarray, y: np.ndarray, cores: np.ndarray, tamanho: int = 3) -> None:
        """
        Pinta pontos quadrados (`tamanho` 1..3 px). Os pontos devem vir do fundo
        para a frente: pontos posteriores sobrescrevem os anteriores.
        """
        pixels = self.pixels
        if pixels is None or len(x) == 0:
            return
        dx, dy = _DESLOCAMENTOS[tamanho]
        xs = (np.rint(x).astype(np.int32)[:, None] + dx[None, :]).ravel()
        ys = (np.rint(y).astype(np.int32)[:, None] + dy[None, :]).ravel()
        valores = np.repeat(self._empacotar(cores), len(dx))
        dentro = (xs >= 0) & (xs < pixels.shape[0]) & (ys >= 0) & (ys < pixels.shape[1])
        pixels[xs[dentro], ys[dentro]] = valores[dentro]

    def mesclar(self, x: np.ndarray, y: np.ndarray, cores: np.ndarray, alfa) -> None:
        """Mistura pixels isolados com transparência (pelos, fiapos, texturas)."""
        pixels = self.pixels
        if pixels is None or len(x) == 0:
            return
        xs = np.rint(x).astype(np.int32)
        ys = np.rint(y).astype(np.int32)
        dentro = (xs >= 0) & (xs < pixels.shape[0]) & (ys >= 0) & (ys < pixels.shape[1])
        xs, ys = xs[dentro], ys[dentro]
        a = np.asarray(alfa, dtype=np.float32)
        a = (a[dentro] if a.ndim else np.full(len(xs), float(a), dtype=np.float32))[:, None]
        c = np.asarray(cores, dtype=np.float32)
        c = c[dentro] if c.ndim == 2 else c[None, :]
        atual = self._desempacotar(pixels[xs, ys])
        pixels[xs, ys] = self._empacotar(atual * (1.0 - a) + c * a)


# ---------------------------------------------------------------------------
# Rastros de vento
# ---------------------------------------------------------------------------
class RastrosVento:
    """
    Linhas finas e translúcidas que atravessam a cena quando o vento sopra,
    como fios de ar em movimento. Desenhadas com mistura aditiva.
    """

    def __init__(self, semente: int | None) -> None:
        self.aleatorio = random.Random(semente)
        self.rastros: List[List[float]] = []   # [x, y, comprimento, velocidade, vida, vida_max, brilho]
        self._camada = pygame.Surface((cfg.LARGURA, cfg.ALTURA))
        self._acumulador = 0.0

    def atualizar(self, dt: float, vento: float) -> None:
        a = self.aleatorio
        intensidade = max(0.0, abs(vento) - 0.15)
        # quanto mais vento, mais rastros nascem
        self._acumulador += intensidade * 55.0 * dt
        direcao = 1.0 if vento >= 0 else -1.0
        while self._acumulador >= 1.0 and len(self.rastros) < cfg.RASTROS_VENTO_MAXIMO:
            self._acumulador -= 1.0
            # surgem em faixas, concentrados na altura das flores
            y = a.gauss(cfg.ALTURA * 0.42, cfg.ALTURA * 0.2)
            comprimento = a.uniform(60, 320) * (0.6 + intensidade)
            x = a.uniform(-comprimento, cfg.LARGURA)
            vida = a.uniform(0.5, 1.4)
            self.rastros.append([x, y, comprimento, direcao * a.uniform(250, 600) * (0.4 + intensidade),
                                 vida, vida, a.uniform(0.25, 1.0)])
        self._acumulador = min(self._acumulador, 3.0)
        vivos = []
        for r in self.rastros:
            r[0] += r[3] * dt
            r[4] -= dt
            if r[4] > 0:
                vivos.append(r)
        self.rastros = vivos

    def limpar(self) -> None:
        self.rastros.clear()

    def desenhar(self, superficie: pygame.Surface) -> None:
        if not self.rastros:
            return
        camada = self._camada
        camada.fill((0, 0, 0))
        for x, y, comprimento, _, vida, vida_max, brilho in self.rastros:
            fracao = vida / vida_max
            alfa = math.sin(math.pi * fracao) * brilho      # surge e some suavemente
            v = int(70 * alfa)
            if v < 3:
                continue
            pygame.draw.line(camada, (v, v, int(v * 1.05)), (int(x), int(y)), (int(x + comprimento), int(y)))
            # fio paralelo mais fraco: sensação de feixe de ar
            v2 = v // 3
            if v2 > 2:
                pygame.draw.line(camada, (v2, v2, v2), (int(x + comprimento * 0.1), int(y + 2)),
                                 (int(x + comprimento * 0.8), int(y + 2)))
        superficie.blit(camada, (0, 0), special_flags=pygame.BLEND_RGB_ADD)
