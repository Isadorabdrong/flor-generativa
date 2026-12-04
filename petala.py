"""
petala.py — Criação e animação das pétalas (tépalas) do lírio.

Cada pétala é uma superfície paramétrica 3D, s ∈ [0,1] ao longo do
comprimento e w ∈ [-1,1] ao longo da largura:

* a linha central é integrada a partir de um ângulo que cresce com s
  (a pétala se abre a partir da base e se recurva na ponta, como no lírio
  oriental);
* a largura segue um perfil lanceolado com margens levemente irregulares;
* a seção transversal tem calha central, bordas onduladas e torção.

Renderização "pintada": cada pétala guarda milhares de pontos de tinta fixos
(s, w) com cor própria (gradientes, faixa central, margem clara, pintas e
estrias). A cada quadro a malha 3D das seis pétalas de uma flor é calculada
em lote (`geometria_em_lote`), e a `CabecaFloral` interpola, ilumina e pinta
esses pontos do fundo para a frente, acrescentando pelos finos nas margens.
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass
from typing import Dict, List, Tuple

import numpy as np

import configuracoes as cfg
from animacao import Mola, RuidoPerlin1D, limitar, suavizar, suavizar_intervalo


# ---------------------------------------------------------------------------
# Referencial da flor
# ---------------------------------------------------------------------------
@dataclass
class BaseFloral:
    """Referencial 3D da cabeça floral e projeção em perspectiva para a tela."""
    origem: np.ndarray   # posição na tela (2D) do receptáculo
    eixo: np.ndarray     # A: direção para onde a flor olha
    u: np.ndarray        # U, V: base ortonormal perpendicular ao eixo
    v: np.ndarray
    focal: float = cfg.DISTANCIA_FOCAL

    def projetar(self, pontos: np.ndarray) -> np.ndarray:
        """Projeta pontos 3D (..., 3) em coordenadas de tela (..., 2)."""
        fator = self.focal / (self.focal + pontos[..., 2])
        return self.origem + pontos[..., :2] * fator[..., None]

    def radial(self, azimute: float) -> Tuple[np.ndarray, np.ndarray]:
        """Direção radial R(φ) e tangencial S(φ) no plano perpendicular ao eixo."""
        c, s = math.cos(azimute), math.sin(azimute)
        return c * self.u + s * self.v, -s * self.u + c * self.v


def _forma_bruta(s: np.ndarray) -> np.ndarray:
    """Perfil lanceolado: base estreita (unha), largura máxima ~40%, ponta aguda."""
    s = np.clip(s, 0.0, 1.0)
    return 0.10 * (1.0 - s) ** 2 + np.sin(math.pi * s ** 0.72) ** 0.85


_NORMA_FORMA = float(np.max(_forma_bruta(np.linspace(0.0, 1.0, 400))))


# ---------------------------------------------------------------------------
# Pétala
# ---------------------------------------------------------------------------
class Petala:
    """Uma tépala do lírio: proporções, cores dos pontos de tinta e movimento."""

    def __init__(self, interna: bool, azimute: float, escala: float,
                 aleatorio: random.Random, ruido: RuidoPerlin1D, paleta: Dict[str, Tuple]) -> None:
        a = aleatorio
        self.interna = interna
        self.azimute_base = azimute + math.radians(a.uniform(-5.0, 5.0))
        self.ruido = ruido
        self.semente = a.uniform(0, 1000)
        self.escala = escala

        # proporções botânicas com pequenas irregularidades
        self.comprimento = cfg.COMPRIMENTO_PETALA * escala * (0.95 if interna else 1.0) * a.uniform(0.94, 1.06)
        self.meia_largura = self.comprimento * (0.245 if interna else 0.185) * a.uniform(0.92, 1.08)
        self.raio_base = (4.0 if interna else 6.5) * escala
        self.desvio_abertura = math.radians(a.uniform(-4.0, 4.0) + (0.0 if interna else 4.0))
        self.desvio_recurva = math.radians(a.uniform(-10.0, 10.0) + (0.0 if interna else 10.0))
        self.torcao_base = a.uniform(-0.25, 0.25)
        self.ondulacao = (0.050 if interna else 0.030) * a.uniform(0.7, 1.3)
        self.fase_ondas = a.uniform(0, math.tau)
        self.fase_margem = a.uniform(0, math.tau)

        # estado animado (cada pétala com sua própria inércia)
        self.mola_abertura = Mola(rigidez=a.uniform(14.0, 24.0), amortecimento=a.uniform(2.2, 3.4))
        self.mola_torcao = Mola(rigidez=a.uniform(10.0, 18.0), amortecimento=a.uniform(1.8, 2.8))
        self.mola_azimute = Mola(rigidez=a.uniform(12.0, 20.0), amortecimento=2.5)
        self.abertura = cfg.ABERTURA_INICIAL
        self.torcao = self.torcao_base
        self.azimute = self.azimute_base
        self.tempo = 0.0

        ns, nw = cfg.RESOLUCAO_PETALA
        self.ns, self.nw = ns, nw

        # pontos de tinta: grade com jitter (cobertura uniforme, aspecto orgânico);
        # flores menores (o botão) recebem menos pontos
        gerador = np.random.default_rng(int(self.semente * 1000))
        ps = max(12, int(round(cfg.PONTOS_PETALA[0] * min(1.0, escala * 1.05))))
        pw = max(8, int(round(cfg.PONTOS_PETALA[1] * min(1.0, escala * 1.05))))
        gs, gw = np.meshgrid((np.arange(ps) + 0.5) / ps, (np.arange(pw) + 0.5) / pw, indexing="ij")
        self.ps = np.clip(gs.ravel() + gerador.uniform(-0.3, 0.3, gs.size) / ps, 0.0, 0.995)
        self.pw = np.clip((gw.ravel() + gerador.uniform(-0.3, 0.3, gw.size) / pw) * 2.0 - 1.0, -1.0, 1.0)
        self._ruido_ponto = gerador.uniform(-1.0, 1.0, self.ps.size)

        # matriz de pesos (pontos × vértices da malha): interpolação bilinear
        fs = self.ps * ns
        fw = (self.pw + 1.0) * 0.5 * nw
        i0 = np.minimum(fs.astype(int), ns - 1)
        j0 = np.minimum(fw.astype(int), nw - 1)
        a_s, a_w = fs - i0, fw - j0
        self.pesos = np.zeros((fs.size, (ns + 1) * (nw + 1)), dtype=np.float32)
        linhas = np.arange(fs.size)
        for di, dj, peso in ((0, 0, (1 - a_s) * (1 - a_w)), (1, 0, a_s * (1 - a_w)),
                             (0, 1, (1 - a_s) * a_w), (1, 1, a_s * a_w)):
            np.add.at(self.pesos, (linhas, (i0 + di) * (nw + 1) + (j0 + dj)), peso)

        # pelos finos nas margens
        quantidade = cfg.PELOS_POR_PETALA if escala > 0.7 else cfg.PELOS_POR_PETALA // 3
        self._pelo_i = (gerador.uniform(0.08, 0.99, quantidade) ** 0.8) * ns
        self._pelo_lado = gerador.random(quantidade) < 0.5
        self._pelo_comp = gerador.uniform(3.0, 10.0, quantidade) * escala
        self._pelo_desvio = gerador.normal(0.0, 0.45, quantidade)

        self.aplicar_paleta(paleta)

        # resultados do último cálculo de geometria (preenchidos por geometria_em_lote)
        self.pontos3d = np.zeros((ns + 1, nw + 1, 3))
        self.normal_central = np.zeros((ns + 1, 3))

    # -- cores --------------------------------------------------------------------
    def aplicar_paleta(self, paleta: Dict[str, Tuple]) -> None:
        """Calcula a cor-base de cada ponto de tinta (frente e verso)."""
        s, w, r = self.ps, self.pw, self._ruido_ponto
        aw = np.abs(w)

        def cor(nome: str) -> np.ndarray:
            return np.array(paleta[nome], dtype=float)[None, :]

        def misturar(base: np.ndarray, alvo: np.ndarray, fator: np.ndarray) -> np.ndarray:
            return base + (alvo - base) * np.clip(fator, 0.0, 1.0)[:, None]

        # tom profundo perto do centro e da nervura, base viva no restante
        frente = misturar(cor("base"), cor("profunda"),
                          np.exp(-(w / 0.45) ** 2) * suavizar_intervalo(0.85, 0.25, s) * 0.55)
        # margem clara e irregular (franja)
        margem = suavizar_intervalo(0.62, 1.0, aw + 0.10 * r + 0.04 * np.sin(s * 40.0 + self.fase_margem))
        margem = np.maximum(margem, suavizar_intervalo(0.90, 1.0, s) * 0.6)
        frente = misturar(frente, cor("borda"), margem * 0.85)
        # faixa central amarelo-esverdeada que nasce na garganta
        faixa = np.exp(-(w / (0.17 + 0.12 * s + 0.05 * r)) ** 2) * suavizar_intervalo(0.78, 0.05, s)
        frente = misturar(frente, cor("faixa"), faixa)
        frente = misturar(frente, cor("garganta"), suavizar_intervalo(0.16, 0.0, s) * 0.8)
        # textura de pinceladas: estrias longitudinais + variação por ponto
        estrias = 0.93 + 0.07 * np.sin(w * 26.0 + np.sin(s * 5.0) * 2.0 + self.fase_ondas)
        frente *= (estrias * (1.0 + 0.06 * r))[:, None]

        verso = misturar(frente, cor("verso"), np.full(s.shape, 0.6))
        verso = misturar(verso, cor("garganta"), np.exp(-(w / 0.14) ** 2) * (1.0 - s) * 0.5)

        # pintas escuras (papilas), mais densas no meio da pétala
        gerador = np.random.default_rng(int(self.semente * 777))
        prob = 0.075 * paleta["densidade_pintas"][0] * np.exp(-((s - 0.40) / 0.22) ** 2) * (1.0 - margem) * (1.0 - faixa * 0.7)
        self.pinta = gerador.random(s.size) < prob
        frente[self.pinta] = misturar(frente[self.pinta], cor("pinta"), np.full(int(self.pinta.sum()), 0.85))

        oclusao = 0.50 + 0.50 * suavizar_intervalo(0.0, 0.40, s)   # garganta mais sombreada
        self.oclusao_frente = oclusao.astype(np.float32)
        self.oclusao_verso = (0.78 + 0.22 * oclusao).astype(np.float32)
        self.cor_frente = np.clip(frente, 0.0, 1.0).astype(np.float32)
        self.cor_verso = np.clip(verso, 0.0, 1.0).astype(np.float32)
        self.cor_botao = np.array(paleta["botao"], dtype=np.float32)
        self.cor_pelos = np.array(paleta["pelos"], dtype=np.float32)

    # -- animação -------------------------------------------------------------------
    def atualizar(self, dt: float, abertura_global: float, vento: float, base: BaseFloral,
                  agitacao: float) -> None:
        self.tempo += dt
        t, sm = self.tempo, self.semente
        radial, _ = base.radial(self.azimute)
        # o vento fecha as pétalas do lado de onde sopra e abre as do lado oposto
        efeito_vento = 0.10 * vento * radial[0]
        respiracao = self.ruido.fbm(sm + t * 0.21, 2) * 0.035
        tremula = self.ruido.valor(sm * 1.3 + t * (2.4 + abs(vento) * 2.0)) * 0.02 * (abs(vento) + agitacao)
        alvo = (efeito_vento + respiracao + tremula) * suavizar(abertura_global * 1.5)
        self.mola_abertura.atualizar(alvo, dt)
        self.abertura = limitar(abertura_global + self.mola_abertura.valor, -0.03, 1.08)

        alvo_torcao = self.torcao_base + self.ruido.valor(sm + 33.0 + t * 0.5) * 0.12 + vento * 0.06
        self.torcao = self.mola_torcao.atualizar(alvo_torcao, dt)
        alvo_az = self.ruido.valor(sm + 71.0 + t * 0.4) * 0.025 + vento * 0.03 * radial[1]
        self.azimute = self.azimute_base + self.mola_azimute.atualizar(alvo_az, dt)

    def tocar(self, aleatorio: random.Random, forca: float = 1.0) -> None:
        """Reação delicada a um toque: cada pétala recebe um impulso próprio."""
        self.mola_abertura.impulso(aleatorio.uniform(-0.35, 0.55) * forca)
        self.mola_torcao.impulso(aleatorio.uniform(-0.8, 0.8) * forca)
        self.mola_azimute.impulso(aleatorio.uniform(-0.25, 0.25) * forca)

    @property
    def verdor(self) -> float:
        """Quanto a pétala tende ao verde do botão (pétalas fechadas)."""
        return (1.0 - suavizar(self.abertura / 0.55)) * 0.75

    # -- pelos ----------------------------------------------------------------------------
    def pelos(self, base: BaseFloral) -> Tuple[np.ndarray, np.ndarray] | None:
        """Coordenadas 2D (x, y) dos pelos finos que saem das margens, ou None se fechada."""
        if self.abertura < 0.12:
            return None
        G = self.pontos3d
        i = np.minimum(self._pelo_i.astype(int), self.ns - 1)
        f = (self._pelo_i - i)[:, None]

        def ao_longo(linha: np.ndarray) -> np.ndarray:
            return linha[i] * (1 - f) + linha[i + 1] * f

        borda_neg, borda_pos = G[:, 0], G[:, -1]
        lado = self._pelo_lado[:, None]
        raiz3 = np.where(lado, ao_longo(borda_pos), ao_longo(borda_neg))
        fora3 = np.where(lado, ao_longo(2 * borda_pos - G[:, -2]), ao_longo(2 * borda_neg - G[:, 1]))
        raiz = base.projetar(raiz3)
        direcao = base.projetar(fora3) - raiz
        direcao /= np.maximum(np.linalg.norm(direcao, axis=1, keepdims=True), 1e-6)
        c, sn = np.cos(self._pelo_desvio), np.sin(self._pelo_desvio)
        dx = direcao[:, 0] * c - direcao[:, 1] * sn
        dy = direcao[:, 0] * sn + direcao[:, 1] * c
        passos = np.linspace(0.0, 1.0, 4)[None, :]
        comp = self._pelo_comp[:, None] * suavizar((self.abertura - 0.12) / 0.4) * passos
        return raiz[:, 0:1] + dx[:, None] * comp, raiz[:, 1:2] + dy[:, None] * comp


# ---------------------------------------------------------------------------
# Geometria de todas as pétalas de uma flor, em lote
# ---------------------------------------------------------------------------
def geometria_em_lote(petalas: List[Petala], base: BaseFloral) -> np.ndarray:
    """
    Calcula a malha 3D (n, ns+1, nw+1, 3) de todas as pétalas de uma flor de uma
    só vez (operações vetorizadas sobre o eixo das pétalas) e guarda em cada
    pétala sua malha e a normal da linha central.
    """
    ns, nw = cfg.RESOLUCAO_PETALA
    s = np.linspace(0.0, 1.0, ns + 1)
    w = np.linspace(-1.0, 1.0, nw + 1)

    def coluna(nome: str) -> np.ndarray:
        return np.array([getattr(p, nome) for p in petalas], dtype=float)[:, None]

    ab = np.clip(coluna("abertura"), -0.03, 1.08)
    ab_pos = np.maximum(ab, 0.0)
    comp = coluna("comprimento")
    suave = ab_pos * ab_pos * (3.0 - 2.0 * np.minimum(ab_pos, 1.0))

    # direções radial (R) e tangencial (S) de cada pétala
    az = coluna("azimute")[:, 0]
    R = np.cos(az)[:, None] * base.u + np.sin(az)[:, None] * base.v           # (n, 3)
    S = -np.sin(az)[:, None] * base.u + np.cos(az)[:, None] * base.v
    A = base.eixo

    # linha central: ângulo de abertura na base + recurvatura crescente
    abertura_ang = np.radians(6.0 + 46.0 * suave) + coluna("desvio_abertura") * ab
    recurva = np.radians(-14.0 + 102.0 * ab_pos ** 1.35) + coluna("desvio_recurva") * ab
    angulo = abertura_ang + recurva * s[None, :] ** 2.2                       # (n, ns+1)
    meio = (angulo[:, :-1] + angulo[:, 1:]) * 0.5
    passo = comp / ns
    zeros = np.zeros((len(petalas), 1))
    r = coluna("raio_base") + np.concatenate([zeros, np.cumsum(np.sin(meio) * passo, axis=1)], axis=1)
    h = np.concatenate([zeros, np.cumsum(np.cos(meio) * passo, axis=1)], axis=1)

    normal = -np.cos(angulo)[..., None] * R[:, None, :] + np.sin(angulo)[..., None] * A   # face interna
    tw = (coluna("torcao") * s[None, :])[..., None]
    lado = np.cos(tw) * S[:, None, :] + np.sin(tw) * normal
    normal_t = -np.sin(tw) * S[:, None, :] + np.cos(tw) * normal

    forma = _forma_bruta(s)[None, :] / _NORMA_FORMA * \
        (1.0 + 0.04 * np.sin(s[None, :] * 13.0 + coluna("fase_margem")) * s[None, :])
    meia = coluna("meia_largura") * forma * (0.70 + 0.30 * suave)              # (n, ns+1)
    calha = (0.42 * (1.0 - s) - 0.16 * s)[:, None] * w[None, :] ** 2 - 0.12 * np.exp(-(w / 0.2) ** 2)[None, :]
    ondas = (comp * coluna("ondulacao") * (0.3 + 0.7 * ab_pos))[..., None] * np.abs(w)[None, None, :] ** 3 * \
        (np.sin(s[None, :] * 9.5 * math.pi + coluna("fase_ondas")) *
         suavizar_intervalo(0.15, 0.6, s)[None, :])[..., None]
    deslocamento = meia[..., None] * calha[None, :, :] + ondas                 # (n, ns+1, nw+1)

    centro = r[..., None] * R[:, None, :] + h[..., None] * A                  # (n, ns+1, 3)
    pontos = centro[:, :, None, :] + (w[None, None, :] * meia[..., None])[..., None] * lado[:, :, None, :] + \
        deslocamento[..., None] * normal_t[:, :, None, :]
    for k, p in enumerate(petalas):
        p.pontos3d = pontos[k]
        p.normal_central = normal[k]
    return pontos
