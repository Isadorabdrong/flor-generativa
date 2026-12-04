"""
flor.py — Estrutura e composição do lírio.

* `Estame`, `Pistilo`: órgãos reprodutivos com física própria.
* `CabecaFloral`: uma flor completa — seis tépalas (três externas e três
  internas alternadas a 60°), seis estames, pistilo e o referencial 3D que
  gira com o pedicelo, o vento e a atenção ao mouse.
* `Lirio`: a planta inteira — caule, folhas, pedicelos, várias flores e um
  botão — e o comportamento (abertura com a luz do dia, desabrochar,
  reação à proximidade do mouse e ao toque).
"""

from __future__ import annotations

import math
import random
from typing import Dict, List, Optional, Tuple

import numpy as np
import pygame
from pygame import gfxdraw

import configuracoes as cfg
from ambiente import Iluminacao
from animacao import Mola, RuidoPerlin1D, SistemaAbertura, Vento, interpolar, limitar, suavizar
from caule import Caule, Pedicelo, cor_255
from folha import Folha, criar_folhas
from particulas import Pincel
from petala import BaseFloral, Petala, geometria_em_lote


# ---------------------------------------------------------------------------
# Rotações 3D
# ---------------------------------------------------------------------------
def rotacao(guinada: float, arfagem: float, rolagem: float) -> np.ndarray:
    """Matriz de rotação: rolagem (eixo z) · guinada (eixo y) · arfagem (eixo x)."""
    cy, sy = math.cos(guinada), math.sin(guinada)
    cp, sp = math.cos(arfagem), math.sin(arfagem)
    cr, sr = math.cos(rolagem), math.sin(rolagem)
    ry = np.array([[cy, 0, sy], [0, 1, 0], [-sy, 0, cy]])
    rx = np.array([[1, 0, 0], [0, cp, -sp], [0, sp, cp]])
    rz = np.array([[cr, -sr, 0], [sr, cr, 0], [0, 0, 1]])
    return rz @ ry @ rx


def _normalizar(v: np.ndarray) -> np.ndarray:
    return v / (np.linalg.norm(v) or 1.0)


# ---------------------------------------------------------------------------
# Órgãos reprodutivos
# ---------------------------------------------------------------------------
def desenhar_antera(superficie: pygame.Surface, centro: Tuple[float, float], angulo: float,
                    comprimento: float, largura: float, ilum: Iluminacao, cor_base: np.ndarray,
                    graos: np.ndarray) -> None:
    """Antera alongada (forma de grão de arroz) com brilho e grãos de pólen."""
    cx, cy = centro
    ca, sa = math.cos(angulo), math.sin(angulo)
    t = np.linspace(0, math.tau, 14, endpoint=False)
    ex = np.cos(t) * comprimento * 0.5
    ey = np.sin(t) * largura * 0.5 * (1.0 + 0.15 * np.cos(t))

    def para_tela(x: np.ndarray, y: np.ndarray) -> List[Tuple[float, float]]:
        return list(zip((cx + x * ca - y * sa).tolist(), (cy + x * sa + y * ca).tolist()))

    luz = ilum.cor
    base = cor_255(cor_base * luz * (ilum.ambiente + ilum.difusa * 0.6))
    sombra = cor_255(cor_base * 0.55 * luz * (ilum.ambiente + 0.3))
    brilho = cor_255(np.minimum(1.0, cor_base * 1.25 + 0.12) * luz * (ilum.ambiente + ilum.difusa))
    contorno = para_tela(ex, ey)
    pygame.draw.polygon(superficie, base, contorno)
    lx, ly = ilum.direcao_2d
    desloc_y = -(lx * -sa + ly * ca) * largura * 0.18
    pygame.draw.polygon(superficie, brilho, para_tela(ex * 0.75, ey * 0.40 + desloc_y))
    pygame.draw.aalines(superficie, sombra, True, contorno)
    # grãos de pólen salpicados sobre a antera
    gx = graos[:, 0] * comprimento * 0.5
    gy = graos[:, 1] * largura * 0.55
    px = cx + gx * ca - gy * sa
    py = cy + gx * sa + gy * ca
    for x, y, claro in zip(px.tolist(), py.tolist(), (graos[:, 2] > 0.5).tolist()):
        superficie.set_at((int(x), int(y)), brilho if claro else sombra)


class Estame:
    """Filamento longo e curvo com antera versátil (que balança presa pelo meio)."""

    AMOSTRAS = 12

    def __init__(self, azimute: float, escala: float, aleatorio: random.Random, ruido: RuidoPerlin1D) -> None:
        a = aleatorio
        self.azimute = azimute + math.radians(a.uniform(-6, 6))
        self.escala_cabeca = escala
        self.comprimento = cfg.COMPRIMENTO_PETALA * escala * 0.78 * a.uniform(0.92, 1.06)
        self.desvio = math.radians(a.uniform(-3, 3))
        self.curva = a.uniform(0.08, 0.16)
        self.ruido = ruido
        self.semente = a.uniform(0, 1000)
        self.mola_polar = Mola(rigidez=a.uniform(25, 40), amortecimento=a.uniform(2.0, 3.2))
        self.mola_azimute = Mola(rigidez=a.uniform(25, 40), amortecimento=a.uniform(2.0, 3.2))
        self.mola_antera = Mola(rigidez=a.uniform(30, 50), amortecimento=a.uniform(1.6, 2.6))
        gerador = np.random.default_rng(int(self.semente * 10))
        self.graos = np.column_stack([gerador.uniform(-0.9, 0.9, 8), gerador.uniform(-0.9, 0.9, 8),
                                      gerador.random(8)])
        self.tempo = 0.0
        self.pontos2d = np.zeros((self.AMOSTRAS, 2))
        self.profundidade = 0.0
        self.antera = (0.0, 0.0)
        self.escala = 1.0
        self._angulo_antera = 0.0

    def atualizar(self, dt: float, vento: float, agitacao: float) -> None:
        self.tempo += dt
        t, sm = self.tempo, self.semente
        intensidade = 0.25 + abs(vento) + agitacao * 1.5
        self.mola_polar.atualizar(self.ruido.valor(sm + t * 1.3) * 0.05 * intensidade, dt)
        self.mola_azimute.atualizar(self.ruido.valor(sm + 40 + t * 1.1) * 0.07 * intensidade + vento * 0.05, dt)
        self.mola_antera.atualizar(self.ruido.valor(sm + 90 + t * 1.7) * 0.5 * intensidade + vento * 0.4, dt)

    def tocar(self, aleatorio: random.Random, forca: float = 1.0) -> None:
        self.mola_polar.impulso(aleatorio.uniform(-0.6, 0.6) * forca)
        self.mola_azimute.impulso(aleatorio.uniform(-0.8, 0.8) * forca)
        self.mola_antera.impulso(aleatorio.uniform(-6.0, 6.0) * forca)

    def calcular_geometria(self, base: BaseFloral, abertura: float, cima: np.ndarray) -> None:
        ab = max(0.0, abertura)
        comprimento = self.comprimento * interpolar(0.5, 1.0, suavizar(ab))
        s = np.linspace(0.0, 1.0, self.AMOSTRAS)
        angulo = math.radians(interpolar(3.0, 24.0, ab)) + self.desvio + self.mola_polar.valor + \
            math.radians(interpolar(1.0, 16.0, ab)) * s ** 1.6
        radial, _ = base.radial(self.azimute + self.mola_azimute.valor)
        passo = comprimento / (self.AMOSTRAS - 1)
        r = 2.5 + np.concatenate([[0.0], np.cumsum(np.sin(angulo[1:]) * passo)])
        h = np.concatenate([[0.0], np.cumsum(np.cos(angulo[1:]) * passo)])
        # filamentos de lírio se curvam para cima, perto da ponta
        elevacao = self.curva * ab * comprimento * s ** 2
        pontos3d = r[:, None] * radial + h[:, None] * base.eixo + elevacao[:, None] * cima
        self.pontos2d = base.projetar(pontos3d)
        self.profundidade = float(np.mean(pontos3d[:, 2]))
        self.escala = base.focal / (base.focal + float(pontos3d[-1, 2])) * self.escala_cabeca
        tangente = self.pontos2d[-1] - self.pontos2d[-2]
        self._angulo_antera = math.atan2(tangente[1], tangente[0]) + math.pi / 2 + self.mola_antera.valor * 0.6
        self.antera = (float(self.pontos2d[-1, 0]), float(self.pontos2d[-1, 1]))

    def desenhar(self, superficie: pygame.Surface, ilum: Iluminacao, abertura: float,
                 paleta: Dict[str, Tuple], deslocamento: np.ndarray) -> None:
        if abertura < 0.15:
            return  # escondido dentro do botão
        # filamento fino: traço sombreado + fio de luz antisserrilhado
        cor = np.array(paleta["filamento"])
        escuro = cor_255(cor * 0.72 * ilum.cor * (ilum.ambiente + 0.3))
        claro = cor_255(np.minimum(1.0, cor * 1.2) * ilum.cor * (ilum.ambiente + ilum.difusa))
        pontos = (self.pontos2d + deslocamento).tolist()
        pygame.draw.lines(superficie, escuro, False, pontos, max(2, int(round(3.4 * self.escala))))
        pygame.draw.aalines(superficie, claro, False, pontos)
        centro = (self.antera[0] + float(deslocamento[0]), self.antera[1] + float(deslocamento[1]))
        desenhar_antera(superficie, centro, self._angulo_antera,
                        26.0 * self.escala * interpolar(0.6, 1.0, suavizar(abertura)),
                        7.5 * self.escala, ilum, np.array(paleta["antera"]), self.graos)


class Pistilo:
    """Estilete longo e verde, com estigma trilobado e úmido."""

    AMOSTRAS = 14

    def __init__(self, escala: float, aleatorio: random.Random, ruido: RuidoPerlin1D) -> None:
        self.escala_cabeca = escala
        self.comprimento = cfg.COMPRIMENTO_PETALA * escala * 0.88
        self.azimute = aleatorio.uniform(0, math.tau)
        self.ruido = ruido
        self.semente = aleatorio.uniform(0, 1000)
        self.mola = Mola(rigidez=22.0, amortecimento=2.6)
        self.tempo = 0.0
        self.pontos2d = np.zeros((self.AMOSTRAS, 2))
        self.profundidade = 0.0
        self.escala = 1.0

    def atualizar(self, dt: float, vento: float, agitacao: float) -> None:
        self.tempo += dt
        alvo = self.ruido.valor(self.semente + self.tempo * 0.9) * 0.03 * (0.4 + abs(vento) + agitacao)
        self.mola.atualizar(alvo, dt)

    def tocar(self, aleatorio: random.Random, forca: float = 1.0) -> None:
        self.mola.impulso(aleatorio.uniform(-0.4, 0.4) * forca)

    def calcular_geometria(self, base: BaseFloral, abertura: float, cima: np.ndarray) -> None:
        ab = max(0.0, abertura)
        comprimento = self.comprimento * interpolar(0.55, 1.0, suavizar(ab))
        s = np.linspace(0.0, 1.0, self.AMOSTRAS)
        radial, _ = base.radial(self.azimute)
        r = (math.radians(4.0) + self.mola.valor) * comprimento * s
        h = comprimento * s
        elevacao = 0.17 * comprimento * s ** 2 * interpolar(0.3, 1.0, ab)
        pontos3d = r[:, None] * radial + h[:, None] * base.eixo + elevacao[:, None] * cima
        self.pontos2d = base.projetar(pontos3d)
        self.profundidade = float(np.mean(pontos3d[:, 2]))
        self.escala = base.focal / (base.focal + float(pontos3d[-1, 2])) * self.escala_cabeca

    def desenhar(self, superficie: pygame.Surface, ilum: Iluminacao, abertura: float,
                 paleta: Dict[str, Tuple], deslocamento: np.ndarray) -> None:
        if abertura < 0.15:
            return
        cor_base = np.array(paleta["pistilo"])
        pontos2d = self.pontos2d + deslocamento
        escuro = cor_255(cor_base * 0.7 * ilum.cor * (ilum.ambiente + 0.3))
        claro = cor_255(np.minimum(1.0, cor_base * 1.25) * ilum.cor * (ilum.ambiente + ilum.difusa))
        pygame.draw.lines(superficie, escuro, False, pontos2d.tolist(), max(2, int(round(4.4 * self.escala))))
        pygame.draw.aalines(superficie, claro, False, (pontos2d - np.array(ilum.direcao_2d) * -0.8).tolist())
        # estigma: três lóbulos ao redor da ponta
        ponta = pontos2d[-1]
        direcao = ponta - pontos2d[-3]
        angulo = math.atan2(direcao[1], direcao[0])
        r = 4.0 * self.escala
        cor = cor_255(cor_base * 0.85 * ilum.cor * (ilum.ambiente + ilum.difusa * 0.7))
        escuro = cor_255(cor_base * 0.5 * ilum.cor * ilum.ambiente)
        for k in range(3):
            a = angulo + (k - 1) * 2.1
            x = ponta[0] + math.cos(a) * r * 0.75
            y = ponta[1] + math.sin(a) * r * 0.75
            gfxdraw.filled_circle(superficie, int(x), int(y), max(1, int(r)), cor)
            gfxdraw.aacircle(superficie, int(x), int(y), max(1, int(r)), escuro)
        # gotícula brilhante (estigma pegajoso)
        lx, ly = ilum.direcao_2d
        gfxdraw.filled_circle(superficie, int(ponta[0] + lx * r * 0.6), int(ponta[1] + ly * r * 0.6),
                              max(1, int(r * 0.35)), cor_255(np.minimum(1.0, ilum.cor * 1.05)))


# ---------------------------------------------------------------------------
# Uma flor
# ---------------------------------------------------------------------------
class CabecaFloral:
    """Uma flor (ou botão) presa ao caule por um pedicelo."""

    def __init__(self, definicao: Dict, aleatorio: random.Random, ruido: RuidoPerlin1D,
                 paleta: Dict[str, Tuple]) -> None:
        self.botao = bool(definicao["botao"])
        self.escala = float(definicao["escala"])
        self.atraso = float(definicao["atraso"])
        self.ruido = ruido
        self.aleatorio = aleatorio
        self.semente = aleatorio.uniform(0, 1000)
        self.pedicelo = Pedicelo(definicao["t"], definicao["deslocamento"], definicao["eixo"], aleatorio)

        eixo0 = _normalizar(np.array(definicao["eixo"], dtype=float))
        referencia = np.array([0.0, -1.0, 0.0]) if abs(eixo0[1]) < 0.9 else np.array([1.0, 0.0, 0.0])
        u0 = _normalizar(np.cross(eixo0, referencia))
        v0 = np.cross(eixo0, u0)
        self._base0 = (eixo0, u0, v0)
        azimute_topo = math.atan2(-v0[1], -u0[1])  # pétala externa apontando para cima

        self.petalas: List[Petala] = []
        for k in range(3):
            self.petalas.append(Petala(False, azimute_topo + k * math.tau / 3, self.escala,
                                       aleatorio, ruido, paleta))
            self.petalas.append(Petala(True, azimute_topo + math.pi / 3 + k * math.tau / 3, self.escala,
                                       aleatorio, ruido, paleta))
        self.estames = [Estame(azimute_topo + math.pi / 6 + k * math.pi / 3, self.escala, aleatorio, ruido)
                        for k in range(6)]
        self.pistilo = Pistilo(self.escala, aleatorio, ruido)

        self.mola_guinada = Mola(rigidez=16.0, amortecimento=3.0)
        self.mola_arfagem = Mola(rigidez=16.0, amortecimento=3.0)
        self.mola_rolagem = Mola(rigidez=18.0, amortecimento=3.2)
        # cada flor segue a abertura geral com seu próprio ritmo
        self.mola_abertura = Mola.critica(0.22 / (1.0 + self.atraso * 1.5), 0.95, cfg.ABERTURA_INICIAL)
        self.abertura = cfg.ABERTURA_INICIAL
        self.proximidade = 0.0
        self.agitacao = 0.0
        self.tempo = 0.0
        self.base = self._calcular_base(np.zeros(2), 0.0)
        self._preparar_pintura()
        self._xy: Optional[np.ndarray] = None
        self._desatualizada = True

    def aplicar_paleta(self, paleta: Dict[str, Tuple]) -> None:
        for p in self.petalas:
            p.aplicar_paleta(paleta)
        self._preparar_pintura()

    def _preparar_pintura(self) -> None:
        """Junta os dados fixos de tinta das seis pétalas para pintá-las em lote."""
        ps = self.petalas
        self._pesos = np.stack([p.pesos for p in ps])                       # (6, N, G)
        self._quantidade = ps[0].pesos.shape[0]
        self._s = np.concatenate([p.ps for p in ps]).astype(np.float32)
        self._cor_frente = np.concatenate([p.cor_frente for p in ps])
        self._cor_verso = np.concatenate([p.cor_verso for p in ps])
        self._pinta = np.concatenate([p.pinta for p in ps]).astype(np.float32)
        self._oclusao_frente = np.concatenate([p.oclusao_frente for p in ps])
        self._oclusao_verso = np.concatenate([p.oclusao_verso for p in ps])
        self._cor_botao = ps[0].cor_botao
        self._cor_pelos = ps[0].cor_pelos

    def _calcular_base(self, origem: np.ndarray, inclinacao: float) -> BaseFloral:
        m = rotacao(self.mola_guinada.valor, self.mola_arfagem.valor, self.mola_rolagem.valor + inclinacao)
        eixo0, u0, v0 = self._base0
        return BaseFloral(origem=origem.copy(), eixo=m @ eixo0, u=m @ u0, v=m @ v0)

    @property
    def centro_visual(self) -> Tuple[float, float]:
        p = self.base.projetar(self.base.eixo * cfg.COMPRIMENTO_PETALA * self.escala * 0.32)
        return float(p[0]), float(p[1])

    @property
    def raio(self) -> float:
        return cfg.COMPRIMENTO_PETALA * self.escala * (0.95 if not self.botao else 0.6)

    def contem(self, ponto: Tuple[float, float]) -> bool:
        cx, cy = self.centro_visual
        return math.hypot(ponto[0] - cx, ponto[1] - cy) < self.raio

    def pontos_anteras(self) -> List[Tuple[float, float]]:
        if self.botao or self.abertura < 0.3:
            return [self.centro_visual]
        return [e.antera for e in self.estames]

    def tocar(self, forca: float = 1.0) -> None:
        a = self.aleatorio
        self.mola_guinada.impulso(a.uniform(-0.5, 0.5) * forca)
        self.mola_arfagem.impulso(a.uniform(-0.4, 0.4) * forca)
        self.mola_rolagem.impulso(a.uniform(-0.45, 0.45) * forca)
        self.pedicelo.mola.impulso(a.uniform(-0.15, 0.15) * forca)
        for p in self.petalas:
            p.tocar(a, forca)
        for e in self.estames:
            e.tocar(a, forca)
        self.pistilo.tocar(a, forca)
        self.agitacao = max(self.agitacao, forca)

    def atualizar(self, dt: float, caule: Caule, vento: Vento, abertura_global: float,
                  mouse: Tuple[float, float], mouse_ativo: bool) -> None:
        self.tempo += dt
        t = self.tempo + self.semente
        self.agitacao = max(0.0, self.agitacao - dt * 0.6)

        cx, cy = self.centro_visual
        vento_local = vento.local(cx, cy)
        self.pedicelo.atualizar(dt, caule, vento_local, self.ruido, self.tempo)

        distancia = math.hypot(mouse[0] - cx, mouse[1] - cy)
        alvo = limitar(1.0 - (distancia - self.raio * 0.4) / (self.raio * 1.8), 0.0, 1.0)
        alvo = suavizar(alvo) if mouse_ativo else 0.0
        self.proximidade += (alvo - self.proximidade) * min(1.0, dt * 2.0)

        # a cabeça acompanha o vento, oscila sozinha e se volta discretamente ao mouse
        dx = limitar((mouse[0] - cx) / cfg.LARGURA, -0.5, 0.5)
        dy = limitar((mouse[1] - cy) / cfg.ALTURA, -0.5, 0.5)
        atencao = self.proximidade * 0.9
        self.mola_guinada.atualizar(-dx * atencao * 0.45 - vento_local * 0.10 +
                                    self.ruido.fbm(t * 0.17 + 500, 2) * 0.05, dt)
        self.mola_arfagem.atualizar(dy * atencao * 0.35 + self.ruido.fbm(t * 0.15 + 700, 2) * 0.035, dt)
        self.mola_rolagem.atualizar(self.ruido.fbm(t * 0.2 + 900, 2) * 0.03, dt)

        # abertura: segue o ritmo geral com atraso próprio; o botão permanece fechado
        if self.botao:
            alvo_abertura = 0.0 + self.proximidade * 0.03
        else:
            alvo_abertura = abertura_global
        self.mola_abertura.atualizar(alvo_abertura, dt)
        respiracao = self.ruido.fbm(t * 0.12 + 1200, 2) * 0.02
        self.abertura = self.mola_abertura.valor * (1.0 + respiracao) + \
            self.proximidade * 0.06 * suavizar(self.mola_abertura.valor * 2.0)

        inclinacao = self.pedicelo.angulo + (caule.inclinacao if self.pedicelo.tamanho < 1.0 else 0.0)
        self.base = self._calcular_base(self.pedicelo.origem, inclinacao)
        agitacao = self.agitacao + self.proximidade * 0.25
        for p in self.petalas:
            p.atualizar(dt, self.abertura, vento_local, self.base, agitacao)
        for e in self.estames:
            e.atualizar(dt, vento_local, agitacao)
        self.pistilo.atualizar(dt, vento_local, agitacao)
        self._desatualizada = True

    def _calcular_geometria(self) -> None:
        cima = np.array([0.0, -1.0, 0.0])
        cima = _normalizar(cima - self.base.eixo * float(np.dot(cima, self.base.eixo)))
        self._malhas = geometria_em_lote(self.petalas, self.base)
        for e in self.estames:
            e.calcular_geometria(self.base, self.abertura, cima)
        self.pistilo.calcular_geometria(self.base, self.abertura, cima)

    def _tinta_petalas(self, ilum: Iluminacao) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
        """
        Calcula, em lote para as seis pétalas, a posição na tela, a profundidade
        e a cor iluminada de cada ponto de tinta.

        A iluminação é avaliada nos vértices da malha (normais suaves) e
        interpolada junto com a posição numa única multiplicação de matrizes.
        """
        petalas = self.petalas
        G = self._malhas                                                      # (6, a, b, 3)
        normais = np.cross(np.gradient(G, axis=1), np.gradient(G, axis=2))
        referencia = np.stack([p.normal_central for p in petalas])
        sinal = np.sign(np.sum(normais * referencia[:, :, None, :], axis=-1))
        normais *= np.where(sinal == 0, 1.0, sinal)[..., None]
        normais /= np.maximum(np.linalg.norm(normais, axis=-1, keepdims=True), 1e-9)

        # face visível: interna (voltada à câmera, z < 0) ou o verso
        frente = normais[..., 2] < 0.0
        n = np.where(frente[..., None], normais, -normais)
        L = ilum.direcao
        meio = L + np.array([0.0, 0.0, -1.0])
        meio /= np.linalg.norm(meio)
        ndl = n @ L
        # difusa + translucidez (luz atravessando a pétala quando vem de trás)
        luz = np.where(ndl > 0.0, ilum.difusa * ndl, -0.30 * ndl)
        especular = np.maximum(n @ meio, 0.0) ** 22 * 0.20

        grades = np.concatenate([G, frente[..., None], luz[..., None], especular[..., None]], axis=-1)
        dados = np.matmul(self._pesos, grades.reshape(len(petalas), -1, 6).astype(np.float32)).reshape(-1, 6)
        P = dados[:, :3]
        visivel_frente = dados[:, 3] > 0.5

        cores = np.where(visivel_frente[:, None], self._cor_frente, self._cor_verso)
        verdor_extra = 0.35 if self.botao else 0.0
        verdores = np.array([min(1.0, p.verdor + verdor_extra) for p in petalas], np.float32)
        if verdores.max() > 0.0:
            fator = np.repeat(verdores, self._quantidade) * (0.5 + 0.5 * (1.0 - self._s))
            cores = cores + (self._cor_botao - cores) * fator[:, None]
        oclusao = np.where(visivel_frente, self._oclusao_frente, self._oclusao_verso)
        cor_luz = (ilum.cor * 255.0).astype(np.float32)
        rgb = (cores * ((ilum.ambiente + dados[:, 4]) * oclusao)[:, None] + dados[:, 5:6]) * cor_luz
        return self.base.projetar(P), P[:, 2] - self._pinta * 1.5, rgb

    def preparar(self, ilum: Iluminacao) -> None:
        """
        Recalcula a geometria e a tinta (posição, profundidade e cor de cada ponto),
        já ordenadas do fundo para a frente. O resultado fica guardado relativo à
        origem da flor, de modo que pode ser repintado nos quadros seguintes
        acompanhando o pedicelo sem recalcular tudo.
        """
        self._calcular_geometria()
        xy, z, rgb = self._tinta_petalas(ilum)
        # profundidade quantizada em inteiros de 16 bits: ordenação radix, muito rápida
        z_quant = np.clip(np.rint(-z * 4.0), -32000, 32000).astype(np.int16)
        ordem = np.argsort(z_quant, kind="stable")
        origem = self.base.origem
        self._xy = xy[ordem] - origem
        self._rgb = rgb[ordem]
        self._origem_cache = origem.copy()

        self._orgaos: List[object] = []
        self._corte = len(ordem)
        if not self.botao and self.abertura >= 0.15:
            orgaos = [(e.profundidade, e) for e in self.estames]
            orgaos.append((self.pistilo.profundidade, self.pistilo))
            orgaos.sort(key=lambda item: -item[0])
            self._orgaos = [o for _, o in orgaos]
            limite = -float(np.mean([o[0] for o in orgaos])) * 4.0
            self._corte = int(np.searchsorted(z_quant[ordem], limite))

        # base de tinta: silhueta de cada pétala com sua cor média, do fundo para a frente,
        # para que pequenas frestas entre os pontos não revelem o fundo escuro
        n = self._quantidade
        silhuetas = []
        for k, malha in enumerate(self._malhas):
            contorno = self.base.projetar(np.concatenate([malha[:, 0], malha[::-1, -1]])) - origem
            cor = np.clip(rgb[k * n:(k + 1) * n].mean(axis=0) * 0.9, 0, 255).astype(int)
            silhuetas.append((float(malha[..., 2].mean()), contorno, tuple(cor.tolist())))
        silhuetas.sort(key=lambda item: -item[0])
        self._silhuetas = [(c, cor) for _, c, cor in silhuetas]

        pelos = [p.pelos(self.base) for p in self.petalas]
        pelos = [d for d in pelos if d is not None]
        if pelos:
            self._pelos_x = np.concatenate([d[0] for d in pelos]) - origem[0]
            self._pelos_y = np.concatenate([d[1] for d in pelos]) - origem[1]
            self._pelos_alfa = np.broadcast_to(
                0.75 * (1.0 - np.linspace(0.0, 1.0, self._pelos_x.shape[1])) ** 1.3, self._pelos_x.shape).ravel()
        else:
            self._pelos_x = None
        self._desatualizada = False

    def desenhar(self, superficie: pygame.Surface, ilum: Iluminacao, paleta: Dict[str, Tuple],
                 recalcular: bool = True) -> None:
        """
        Pinta as pétalas ponto a ponto, do fundo para a frente. Estames e
        pistilo entram no meio da ordem, na profundidade em que estão.
        """
        if recalcular or self._xy is None:
            self.preparar(ilum)
        origem = self.base.origem
        deslocamento = origem - self._origem_cache    # o pedicelo pode ter se movido
        x = self._xy[:, 0] + origem[0]
        y = self._xy[:, 1] + origem[1]
        tamanho = 3 if self.escala > 0.7 else 2
        corte = self._corte
        for contorno, cor in self._silhuetas:
            pygame.draw.polygon(superficie, cor, (contorno + origem).tolist())
        pincel = Pincel(superficie)
        with pincel:
            pincel.pintar(x[:corte], y[:corte], self._rgb[:corte], tamanho)
        for orgao in self._orgaos:
            orgao.desenhar(superficie, ilum, self.abertura, paleta, deslocamento)  # type: ignore[attr-defined]
        with pincel:
            pincel.pintar(x[corte:], y[corte:], self._rgb[corte:], tamanho)
            # pelos translúcidos nas margens (aspecto aveludado)
            if self._pelos_x is not None:
                cor = np.clip(self._cor_pelos * ilum.cor * (ilum.ambiente + ilum.difusa) * 255.0, 0, 255)
                pincel.mesclar(self._pelos_x.ravel() + origem[0], self._pelos_y.ravel() + origem[1],
                               cor, self._pelos_alfa)


# ---------------------------------------------------------------------------
# A planta completa
# ---------------------------------------------------------------------------
class Lirio:
    """Composição e comportamento da planta de lírio."""

    def __init__(self, semente: int | None, nome_paleta: str = cfg.PALETA_INICIAL) -> None:
        self.aleatorio = random.Random(semente)
        self.ruido = RuidoPerlin1D(None if semente is None else semente + 1)
        self.nome_paleta = nome_paleta
        self.paleta = cfg.PALETAS[nome_paleta]
        self.caule = Caule(self.ruido)
        self.folhas: List[Folha] = criar_folhas(self.ruido, self.aleatorio)
        self.abertura = SistemaAbertura()
        self.cabecas = [CabecaFloral(d, self.aleatorio, self.ruido, self.paleta) for d in cfg.CABECAS]
        # desenha de trás para frente: botão, depois flores de cima para baixo
        self._ordem = sorted(range(len(self.cabecas)), key=lambda i: (not self.cabecas[i].botao, i))
        self.tempo = 0.0
        self._quadro = 0
        self.intervalo_recalculo = 2   # ajustado pela aplicação conforme o desempenho
        self.atualizar_geometria_inicial()

    def atualizar_geometria_inicial(self) -> None:
        for c in self.cabecas:
            c.pedicelo.atualizar(0.0, self.caule, 0.0, self.ruido, 0.0)
            c.base = c._calcular_base(c.pedicelo.origem, 0.0)
            c._calcular_geometria()

    # -- consultas ----------------------------------------------------------------
    @property
    def valor_abertura(self) -> float:
        flores = [c.abertura for c in self.cabecas if not c.botao]
        return sum(flores) / max(1, len(flores))

    @property
    def centro_visual(self) -> Tuple[float, float]:
        pontos = [c.centro_visual for c in self.cabecas if not c.botao]
        return (sum(p[0] for p in pontos) / len(pontos), sum(p[1] for p in pontos) / len(pontos))

    def cabeca_em(self, ponto: Tuple[float, float]) -> Optional[CabecaFloral]:
        candidatas = [c for c in self.cabecas if c.contem(ponto)]
        if not candidatas:
            return None
        return min(candidatas, key=lambda c: math.hypot(ponto[0] - c.centro_visual[0],
                                                         ponto[1] - c.centro_visual[1]))

    def contem(self, ponto: Tuple[float, float]) -> bool:
        return self.cabeca_em(ponto) is not None

    # -- comportamento --------------------------------------------------------------
    def alternar_paleta(self) -> str:
        nomes = list(cfg.PALETAS)
        self.nome_paleta = nomes[(nomes.index(self.nome_paleta) + 1) % len(nomes)]
        self.paleta = cfg.PALETAS[self.nome_paleta]
        for c in self.cabecas:
            c.aplicar_paleta(self.paleta)
            c._desatualizada = True
            c._xy = None
        return self.nome_paleta

    def desabrochar(self) -> None:
        self.abertura.desabrochar()

    def tocar(self, ponto: Tuple[float, float]) -> List[Tuple[float, float]]:
        """Toque numa flor: ela reage e as vizinhas estremecem de leve."""
        alvo = self.cabeca_em(ponto)
        if alvo is None:
            return []
        for c in self.cabecas:
            c.tocar(1.0 if c is alvo else 0.25)
        self.caule.flexao.impulso(self.aleatorio.uniform(-0.04, 0.04))
        return alvo.pontos_anteras()

    def atualizar(self, dt: float, vento: Vento, luz: float, mouse: Tuple[float, float],
                  mouse_ativo: bool) -> None:
        self.tempo += dt
        cx, cy = self.centro_visual
        self.caule.atualizar(dt, vento.local(cx, cy))
        for f in self.folhas:
            base_folha, _ = self.caule.ponto(f.t_anexo)
            f.atualizar(dt, self.caule, vento.local(float(base_folha[0]), float(base_folha[1])))
        self.abertura.atualizar(dt, luz)
        for c in self.cabecas:
            c.atualizar(dt, self.caule, vento, self.abertura.valor, mouse, mouse_ativo)

    # -- desenho ---------------------------------------------------------------------
    def desenhar_planta(self, superficie: pygame.Surface, ilum: Iluminacao) -> None:
        """Folhas de trás, caule, pedicelos e folhas da frente."""
        for f in self.folhas:
            if f.atras:
                f.desenhar(superficie, ilum)
        self.caule.desenhar(superficie, ilum)
        for c in self.cabecas:
            c.pedicelo.desenhar(superficie, ilum)
        for f in self.folhas:
            if not f.atras:
                f.desenhar(superficie, ilum)

    def desenhar_flor(self, superficie: pygame.Surface, ilum: Iluminacao) -> None:
        """
        Desenha as flores. Para manter 60 FPS, cada flor recalcula sua tinta a cada
        `intervalo_recalculo` quadros (as flores se revezam); nos demais quadros ela
        é repintada com os dados já calculados, presa ao pedicelo atual.
        """
        self._quadro += 1
        for posicao, i in enumerate(self._ordem):
            cabeca = self.cabecas[i]
            recalcular = cabeca._desatualizada and (self._quadro + posicao) % self.intervalo_recalculo == 0
            cabeca.desenhar(superficie, ilum, self.paleta, recalcular)
