"""
animacao.py — Sistema de animação do projeto Flor Generativa.

Reúne as ferramentas que dão "vida" ao movimento:

* funções de interpolação e suavização;
* `Mola`: oscilador amortecido (física simulada) usado por pétalas, caule,
  folhas e estames;
* `RuidoPerlin1D`: ruído gradiente contínuo, que evita repetições mecânicas;
* `Vento`: campo de vento controlado pelo mouse e pelo teclado;
* `CicloDiaNoite`: transição suave entre noite e dia;
* `SistemaAbertura`: máquina de estados que abre e fecha a flor.
"""

from __future__ import annotations

import math
from typing import Tuple

import numpy as np

import configuracoes as cfg


# ---------------------------------------------------------------------------
# Funções utilitárias de interpolação
# ---------------------------------------------------------------------------
def limitar(x: float, minimo: float, maximo: float) -> float:
    """Restringe `x` ao intervalo [minimo, maximo]."""
    return minimo if x < minimo else maximo if x > maximo else x


def interpolar(a: float, b: float, t: float) -> float:
    """Interpolação linear entre `a` e `b`."""
    return a + (b - a) * t


def suavizar(t: float) -> float:
    """Curva smoothstep (aceleração e desaceleração suaves) em 0..1."""
    t = limitar(t, 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def suavizar_intervalo(borda0: float, borda1: float, x):
    """Smoothstep vetorizado entre duas bordas (aceita escalares ou arrays)."""
    t = np.clip((np.asarray(x, dtype=float) - borda0) / (borda1 - borda0), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def aproximar(atual: float, alvo: float, taxa: float, dt: float) -> float:
    """Aproxima `atual` de `alvo` exponencialmente, independente do FPS."""
    return alvo + (atual - alvo) * math.exp(-taxa * dt)


def misturar_cor(a, b, t):
    """Mistura duas cores (tuplas ou arrays) pelo fator `t`."""
    return tuple(x + (y - x) * t for x, y in zip(a, b))


# ---------------------------------------------------------------------------
# Física: mola amortecida
# ---------------------------------------------------------------------------
class Mola:
    """
    Oscilador harmônico amortecido integrado por Euler semi-implícito.

    O valor segue um alvo com inércia: pequenas diferenças de rigidez e
    amortecimento entre elementos fazem cada parte da planta responder ao
    vento com seu próprio atraso, o que gera movimentos independentes.
    """

    def __init__(self, rigidez: float, amortecimento: float, valor: float = 0.0) -> None:
        self.rigidez = rigidez
        self.amortecimento = amortecimento
        self.valor = valor
        self.velocidade = 0.0

    def atualizar(self, alvo: float, dt: float, forca: float = 0.0) -> float:
        aceleracao = self.rigidez * (alvo - self.valor) - self.amortecimento * self.velocidade + forca
        self.velocidade += aceleracao * dt
        self.valor += self.velocidade * dt
        return self.valor

    def impulso(self, delta_velocidade: float) -> None:
        """Aplica um empurrão instantâneo (por exemplo, um clique)."""
        self.velocidade += delta_velocidade

    @staticmethod
    def critica(frequencia: float, fator: float = 1.0, valor: float = 0.0) -> "Mola":
        """Cria uma mola com amortecimento proporcional ao crítico."""
        k = (2.0 * math.pi * frequencia) ** 2
        return Mola(k, 2.0 * math.sqrt(k) * fator, valor)


# ---------------------------------------------------------------------------
# Ruído gradiente (Perlin 1D)
# ---------------------------------------------------------------------------
class RuidoPerlin1D:
    """
    Ruído de Perlin unidimensional com fractal browniano (fBm).

    Produz valores contínuos aproximadamente em [-1, 1] que nunca se repetem
    de forma perceptível, ideal para turbulência e micro-movimentos.
    """

    TAMANHO = 512

    def __init__(self, semente: int | None = None) -> None:
        gerador = np.random.default_rng(semente)
        self._gradientes = gerador.uniform(-1.0, 1.0, self.TAMANHO)

    def valor(self, x: float) -> float:
        i0 = math.floor(x)
        f = x - i0
        g0 = self._gradientes[i0 % self.TAMANHO]
        g1 = self._gradientes[(i0 + 1) % self.TAMANHO]
        u = f * f * f * (f * (f * 6.0 - 15.0) + 10.0)  # curva quíntica
        return 2.0 * ((g0 * f) + u * ((g1 * (f - 1.0)) - (g0 * f)))

    def fbm(self, x: float, oitavas: int = 3, persistencia: float = 0.5) -> float:
        total, amplitude, frequencia, norma = 0.0, 1.0, 1.0, 0.0
        for _ in range(oitavas):
            total += self.valor(x * frequencia + 17.31 * frequencia) * amplitude
            norma += amplitude
            amplitude *= persistencia
            frequencia *= 2.03
        return total / norma


# ---------------------------------------------------------------------------
# Vento
# ---------------------------------------------------------------------------
class Vento:
    """
    Vento horizontal com rajadas e turbulência.

    * A posição horizontal do mouse define direção e intensidade de base.
    * A velocidade do mouse cria rajadas que decaem com o tempo.
    * As teclas W/S alteram a força geral.
    * O ruído de Perlin adiciona turbulência orgânica.
    """

    def __init__(self, ruido: RuidoPerlin1D) -> None:
        self.ruido = ruido
        self.forca = cfg.VENTO_PADRAO
        self.valor = 0.0          # vento atual (sinal = direção, + para a direita)
        self.rajada = 0.0         # componente de rajada vinda do mouse
        self.direcao_mouse = 0.25
        self.tempo = 0.0

    def aumentar(self) -> None:
        self.forca = limitar(self.forca + cfg.VENTO_PASSO, cfg.VENTO_MINIMO, cfg.VENTO_MAXIMO)

    def diminuir(self) -> None:
        self.forca = limitar(self.forca - cfg.VENTO_PASSO, cfg.VENTO_MINIMO, cfg.VENTO_MAXIMO)

    def soprar(self, intensidade: float) -> None:
        """Rajada pontual (usada em cliques fora da flor)."""
        self.rajada = limitar(self.rajada + intensidade, -2.5, 2.5)

    def atualizar(self, dt: float, mouse: Tuple[float, float], velocidade_mouse: Tuple[float, float],
                  mouse_ativo: bool) -> None:
        self.tempo += dt
        if mouse_ativo:
            # Posição do mouse: -1 (esquerda) .. +1 (direita)
            alvo_direcao = limitar((mouse[0] - cfg.LARGURA * 0.5) / (cfg.LARGURA * 0.5), -1.0, 1.0)
            self.direcao_mouse = aproximar(self.direcao_mouse, alvo_direcao, 1.6, dt)
            # Velocidade do mouse vira rajada (limitada para não exagerar)
            impulso = limitar(velocidade_mouse[0] / 1800.0, -1.0, 1.0)
            self.rajada += impulso * dt * 6.0
        self.rajada = aproximar(self.rajada, 0.0, 1.1, dt)
        self.rajada = limitar(self.rajada, -2.5, 2.5)

        turbulencia = self.ruido.fbm(self.tempo * 0.23, 3) * 0.55
        sopro = max(0.0, self.ruido.fbm(self.tempo * 0.11 + 40.0, 2)) * 0.8  # lufadas lentas
        base = self.direcao_mouse * (0.55 + sopro) + turbulencia
        alvo = self.forca * base + self.rajada * (0.3 + self.forca * 0.6)
        self.valor = aproximar(self.valor, alvo, 2.2, dt)

    def local(self, x: float, y: float) -> float:
        """Vento em um ponto da tela, com variação espacial (o vento "viaja")."""
        atraso = x * 0.0012 + y * 0.0004
        variacao = self.ruido.valor(self.tempo * 0.9 - atraso * 3.0 + 91.0) * 0.35 * (0.3 + self.forca)
        return self.valor + variacao

    @property
    def intensidade(self) -> float:
        return abs(self.valor)


# ---------------------------------------------------------------------------
# Ciclo dia / noite
# ---------------------------------------------------------------------------
class CicloDiaNoite:
    """Controla a luminosidade do cenário (0 = noite, 1 = dia) com transições suaves."""

    def __init__(self) -> None:
        self.progresso = 0.0                     # valor linear 0..1
        self.alvo = 0.0
        self._espera = cfg.ATRASO_AMANHECER_INICIAL  # amanhecer automático na abertura

    def alternar(self) -> None:
        self._espera = 0.0
        self.alvo = 0.0 if self.alvo > 0.5 else 1.0

    def atualizar(self, dt: float) -> None:
        if self._espera > 0.0:
            self._espera -= dt
            if self._espera <= 0.0:
                self.alvo = 1.0
        passo = dt / cfg.DURACAO_TRANSICAO_CICLO
        if self.progresso < self.alvo:
            self.progresso = min(self.alvo, self.progresso + passo)
        elif self.progresso > self.alvo:
            self.progresso = max(self.alvo, self.progresso - passo)

    @property
    def luz(self) -> float:
        """Luminosidade suavizada (ease in/out)."""
        return suavizar(self.progresso)

    @property
    def fase(self) -> str:
        if self.progresso < self.alvo:
            return "Amanhecer"
        if self.progresso > self.alvo:
            return "Anoitecer"
        return "Dia" if self.alvo > 0.5 else "Noite"


# ---------------------------------------------------------------------------
# Abertura da flor
# ---------------------------------------------------------------------------
class SistemaAbertura:
    """
    Máquina de estados da abertura das pétalas.

    Estados:
      * "natural"      — segue a luz: abre de manhã, fecha à noite;
      * "recolhendo"   — fecha rapidamente em botão (início do desabrochar);
      * "desabrochando"— abre lentamente até a florescência completa;
      * "florescida"   — permanece aberta por alguns segundos e volta ao natural.
    """

    def __init__(self) -> None:
        self.mola = Mola.critica(0.16, 0.92, cfg.ABERTURA_INICIAL)
        self.estado = "natural"
        self._tempo_estado = 0.0

    @property
    def valor(self) -> float:
        return self.mola.valor

    def desabrochar(self) -> None:
        """Inicia (ou reinicia) o desabrochar a partir de um botão."""
        if self.mola.valor > 0.12:
            self.estado = "recolhendo"
        else:
            self.estado = "desabrochando"
        self._tempo_estado = 0.0

    def atualizar(self, dt: float, luz: float) -> None:
        self._tempo_estado += dt
        alvo_natural = interpolar(cfg.ABERTURA_NOITE, 1.0, suavizar((luz - 0.15) / 0.85))

        if self.estado == "recolhendo":
            alvo, frequencia = 0.0, 0.42
            if self.mola.valor < 0.06:
                self.estado, self._tempo_estado = "desabrochando", 0.0
        elif self.estado == "desabrochando":
            alvo, frequencia = 1.0, 0.13
            if self.mola.valor > 0.97:
                self.estado, self._tempo_estado = "florescida", 0.0
        elif self.estado == "florescida":
            alvo, frequencia = 1.0, 0.16
            if self._tempo_estado > cfg.TEMPO_FLORESCIDA:
                self.estado = "natural"
        else:
            alvo = alvo_natural
            # Abrir é mais lento que fechar: o lírio desperta devagar.
            frequencia = 0.10 if alvo > self.mola.valor else 0.14

        k = (2.0 * math.pi * frequencia) ** 2
        self.mola.rigidez = k
        self.mola.amortecimento = 2.0 * math.sqrt(k) * 0.92
        self.mola.atualizar(alvo, dt)
        self.mola.valor = limitar(self.mola.valor, -0.02, 1.06)

    @property
    def descricao(self) -> str:
        return {
            "recolhendo": "Recolhendo",
            "desabrochando": "Desabrochando",
            "florescida": "Florescida",
        }.get(self.estado, "")
