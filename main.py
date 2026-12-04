"""
main.py — Execução principal do projeto Flor Generativa.

Abre a janela, processa os eventos de mouse/teclado, avança a simulação e
desenha a cena a 60 FPS.

Controles:
    Mouse ........ direção e intensidade do vento
    Clique ....... tocar a flor (solta pólen)
    W / S ........ aumentar / diminuir o vento
    Espaço ....... pausar / retomar
    B ............ desabrochar
    N ............ alternar dia e noite
    R ............ reiniciar
    T ............ alternar paleta (rosa / branca)
    H ............ ocultar / mostrar a interface
    Esc .......... sair
"""

from __future__ import annotations

import math
import os
import sys
from typing import Tuple

import pygame

import configuracoes as cfg
from ambiente import Ambiente
from animacao import CicloDiaNoite, Vento
from flor import Lirio
from particulas import RastrosVento, SistemaParticulas, SpritesBrilho


def ativar_dpi_windows() -> None:
    """
    No Windows com escala de exibição (125%, 150%...), o sistema estica a janela e
    a imagem fica borrada. Declarar o programa como "DPI aware" evita isso.
    Em outros sistemas não faz nada.
    """
    if sys.platform != "win32":
        return
    try:
        import ctypes
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(1)   # Windows 8.1+
        except (AttributeError, OSError):
            ctypes.windll.user32.SetProcessDPIAware()        # Windows 7/8
    except (AttributeError, OSError, ImportError):
        pass


def escala_para_caber() -> float:
    """Fator (≤ 1) para a janela caber na tela, deixando espaço para barras do sistema."""
    try:
        largura_tela, altura_tela = pygame.display.get_desktop_sizes()[0]
    except (pygame.error, IndexError, AttributeError):
        return 1.0
    if largura_tela <= 0 or altura_tela <= 0:
        return 1.0
    # margens: barra de tarefas + barra de título no Windows (~80 px);
    # no macOS a barra de menus + título ocupam menos que isso
    escala = min(1.0, (largura_tela - 20) / cfg.LARGURA, (altura_tela - 80) / cfg.ALTURA)
    return round(escala, 3)


class Interface:
    """Instruções e indicadores minimalistas."""

    def __init__(self) -> None:
        familias = "avenirnext,avenir,helveticaneue,helvetica,arial"
        self.fonte_titulo = pygame.font.SysFont(familias, 26)
        self.fonte = pygame.font.SysFont(familias, 14)
        self.fonte_pequena = pygame.font.SysFont(familias, 12)
        self.visivel = cfg.MOSTRAR_INTERFACE

    def _texto(self, superficie: pygame.Surface, fonte: pygame.font.Font, texto: str,
               posicao: Tuple[int, int], cor: Tuple[int, int, int], alfa: int, direita: bool = False) -> int:
        imagem = fonte.render(texto, True, cor)
        imagem.set_alpha(alfa)
        x, y = posicao
        if direita:
            x -= imagem.get_width()
        superficie.blit(imagem, (x, y))
        return imagem.get_height()

    def desenhar(self, superficie: pygame.Surface, luz: float, fase: str, estado_flor: str,
                 vento: Vento, abertura: float, pausado: bool, fps: float) -> None:
        if pausado and self.visivel:
            self._texto(superficie, self.fonte, "pausado", (cfg.LARGURA // 2 - 26, 26), (235, 235, 240), 200)
        if not self.visivel:
            return
        cor = (236, 238, 244)
        suave = (190, 198, 214)
        self._texto(superficie, self.fonte_titulo, "Flor Generativa", (36, 28), cor, 225)
        self._texto(superficie, self.fonte_pequena, "um lírio construído por matemática",
                    (38, 62), suave, 150)

        # indicadores à direita
        x = cfg.LARGURA - 36
        estado = fase + (f"  ·  {estado_flor}" if estado_flor else "")
        self._texto(superficie, self.fonte, estado, (x, 30), cor, 210, direita=True)
        self._texto(superficie, self.fonte_pequena, f"abertura {int(max(0.0, abertura) * 100):3d}%",
                    (x, 52), suave, 160, direita=True)
        # barra de vento: força configurada e vento atual
        rotulo_y = 72
        self._texto(superficie, self.fonte_pequena, "vento", (x - 130, rotulo_y), suave, 160)
        barra_x, barra_y, barra_l = x - 90, rotulo_y + 8, 90
        pygame.draw.line(superficie, (70, 78, 96), (barra_x, barra_y), (barra_x + barra_l, barra_y), 1)
        forca = vento.forca / cfg.VENTO_MAXIMO
        pygame.draw.line(superficie, (150, 160, 182), (barra_x, barra_y),
                         (barra_x + int(barra_l * forca), barra_y), 2)
        atual = max(-1.0, min(1.0, vento.valor / max(0.3, cfg.VENTO_MAXIMO)))
        mx = barra_x + barra_l // 2 + int(atual * barra_l / 2)
        pygame.draw.circle(superficie, (236, 220, 180), (mx, barra_y), 3)

        # instruções
        linhas = [
            "mouse  vento   ·   clique  tocar a flor",
            "W / S  vento   ·   espaço  pausar   ·   B  desabrochar   ·   N  dia / noite   ·   T  paleta   ·   R  reiniciar   ·   H  interface",
        ]
        y = cfg.ALTURA - 52
        for linha in linhas:
            y += self._texto(superficie, self.fonte_pequena, linha, (38, y), suave, 140) + 4
        self._texto(superficie, self.fonte_pequena, f"{fps:4.0f} fps", (x, cfg.ALTURA - 30), suave, 90, direita=True)


class Aplicacao:
    """Laço principal: eventos, simulação e renderização."""

    def __init__(self) -> None:
        ativar_dpi_windows()
        pygame.init()
        pygame.display.set_caption(cfg.TITULO)
        # A cena é sempre desenhada em 1280×820 (cfg.LARGURA × cfg.ALTURA). Em telas
        # menores (comum em notebooks Windows) a janela é reduzida para caber e a
        # imagem é escalada ao apresentar.
        self.escala = escala_para_caber()
        tamanho = (round(cfg.LARGURA * self.escala), round(cfg.ALTURA * self.escala))
        self.janela = pygame.display.set_mode(tamanho)
        if self.escala == 1.0 and self.janela.get_bitsize() == 32:
            self.tela = self.janela          # desenha direto na janela
        else:
            # tela de desenho própria, sempre em 32 bits (o pincel de pontos exige)
            self.tela = pygame.Surface((cfg.LARGURA, cfg.ALTURA), 0, 32)
        self.relogio = pygame.time.Clock()
        self.interface = Interface()
        self.brilhos = SpritesBrilho()
        self.ambiente = Ambiente(self.brilhos, cfg.SEMENTE)
        self._camada = pygame.Surface((cfg.LARGURA, cfg.ALTURA), 0, 32)
        self._camada_suja = True
        self._quadro = 0
        self.executando = True
        self.reiniciar()

    def reiniciar(self) -> None:
        """(Re)cria a cena: a flor volta a ser botão e o dia amanhece de novo."""
        semente = cfg.SEMENTE
        paleta = self.lirio.nome_paleta if hasattr(self, "lirio") else cfg.PALETA_INICIAL
        self.lirio = Lirio(semente, paleta)
        self.vento = Vento(self.lirio.ruido)
        self.ciclo = CicloDiaNoite()
        self.particulas = SistemaParticulas(self.brilhos, self.lirio.ruido, semente)
        self.rastros = RastrosVento(semente)
        self.pausado = False
        self.mouse = (cfg.LARGURA * 0.62, cfg.ALTURA * 0.5)
        self.velocidade_mouse = (0.0, 0.0)
        self.mouse_ativo = False
        self.paralaxe = [0.0, 0.0]
        self._camada_suja = True

    # -- eventos --------------------------------------------------------------------
    def _processar_eventos(self, dt: float) -> None:
        movimento = [0.0, 0.0]
        for evento in pygame.event.get():
            if evento.type == pygame.QUIT:
                self.executando = False
            elif evento.type == pygame.KEYDOWN:
                tecla = evento.key
                if tecla == pygame.K_ESCAPE:
                    self.executando = False
                elif tecla == pygame.K_w:
                    self.vento.aumentar()
                elif tecla == pygame.K_s:
                    self.vento.diminuir()
                elif tecla == pygame.K_SPACE:
                    self.pausado = not self.pausado
                elif tecla == pygame.K_b:
                    self.lirio.desabrochar()
                elif tecla == pygame.K_n:
                    self.ciclo.alternar()
                elif tecla == pygame.K_r:
                    self.reiniciar()
                elif tecla == pygame.K_t:
                    self.lirio.alternar_paleta()
                elif tecla == pygame.K_h:
                    self.interface.visivel = not self.interface.visivel
            elif evento.type == pygame.MOUSEMOTION:
                self.mouse = self._para_cena(evento.pos)
                movimento[0] += evento.rel[0] / self.escala
                movimento[1] += evento.rel[1] / self.escala
                self.mouse_ativo = True
            elif evento.type == pygame.WINDOWLEAVE:
                self.mouse_ativo = False
            elif evento.type == pygame.MOUSEBUTTONDOWN and evento.button == 1 and not self.pausado:
                self._clique(self._para_cena(evento.pos))
        if dt > 0:
            self.velocidade_mouse = (movimento[0] / dt, movimento[1] / dt)

    def _clique(self, posicao: Tuple[int, int]) -> None:
        if self.lirio.contem(posicao):
            pontos = self.lirio.tocar(posicao)
            self.particulas.emitir_polen(pontos, cfg.POLEN_POR_CLIQUE)
        else:
            # clicar no ar provoca uma lufada na direção da flor
            cx, _ = self.lirio.centro_visual
            self.vento.soprar(0.9 if posicao[0] < cx else -0.9)

    # -- simulação ------------------------------------------------------------------
    def _atualizar(self, dt: float) -> None:
        self.ciclo.atualizar(dt)
        luz = self.ciclo.luz
        self.vento.atualizar(dt, self.mouse, self.velocidade_mouse, self.mouse_ativo)
        self.lirio.atualizar(dt, self.vento, luz, self.mouse, self.mouse_ativo)
        self.particulas.atualizar(dt, self.vento.valor, luz)
        self.ambiente.atualizar(dt, self.vento.valor)
        self.rastros.atualizar(dt, self.vento.valor)
        # paralaxe sutil das camadas de fundo, guiada pelo mouse
        alvo_x = -(self.mouse[0] - cfg.LARGURA / 2) * 0.03
        alvo_y = -(self.mouse[1] - cfg.ALTURA / 2) * 0.02
        fator = 1.0 - math.exp(-dt * 2.0)
        self.paralaxe[0] += (alvo_x - self.paralaxe[0]) * fator
        self.paralaxe[1] += (alvo_y - self.paralaxe[1]) * fator

    # -- desenho ----------------------------------------------------------------------
    def _desenhar_camada_fundo(self, destino: pygame.Surface, luz: float, ilum, paralaxe) -> None:
        """Céu, halo, partículas distantes, caule e folhas (tudo atrás das flores)."""
        self.ambiente.desenhar_fundo(destino, luz, paralaxe)
        cx, cy = self.lirio.centro_visual
        self.ambiente.desenhar_halo(destino, (cx, cy), luz, cfg.COMPRIMENTO_PETALA * 3.0)
        self.particulas.desenhar_fundo(destino, luz, paralaxe)
        self.lirio.desenhar_planta(destino, ilum)

    def desenhar(self) -> None:
        luz = self.ciclo.luz
        ilum = self.ambiente.iluminacao(luz)
        paralaxe = (self.paralaxe[0], self.paralaxe[1])
        # A camada de fundo muda devagar: sob carga, é refeita a cada dois quadros
        # e reaproveitada no intermediário (as flores continuam a cada quadro).
        self._quadro += 1
        if self.lirio.intervalo_recalculo <= 2 or self._quadro % 2 == 0 or self._camada_suja:
            self._desenhar_camada_fundo(self._camada, luz, ilum, paralaxe)
            self._camada_suja = False
        self.tela.blit(self._camada, (0, 0))
        self.lirio.desenhar_flor(self.tela, ilum)
        self.rastros.desenhar(self.tela)
        self.particulas.desenhar_frente(self.tela, luz, (paralaxe[0] * 1.6, paralaxe[1] * 1.6))
        self.interface.desenhar(self.tela, luz, self.ciclo.fase, self.lirio.abertura.descricao,
                                self.vento, self.lirio.valor_abertura, self.pausado, self.relogio.get_fps())

    def _para_cena(self, posicao: Tuple[int, int]) -> Tuple[float, float]:
        """Converte coordenadas da janela para as da cena (quando a janela está reduzida)."""
        return posicao[0] / self.escala, posicao[1] / self.escala

    def _apresentar(self) -> None:
        """Copia a cena para a janela, reduzindo-a se a janela for menor."""
        if self.tela is self.janela:
            return
        if self.escala == 1.0:
            self.janela.blit(self.tela, (0, 0))
        else:
            pygame.transform.smoothscale(self.tela, self.janela.get_size(), self.janela)

    def _ajustar_desempenho(self) -> None:
        """
        Qualidade adaptativa: se o trabalho de cada quadro passa do orçamento de
        60 FPS, as flores recalculam a tinta com menos frequência (sem deixar de
        ser repintadas a cada quadro); com folga, voltam ao normal.
        """
        trabalho = self.relogio.get_rawtime()  # ms gastos no último quadro, sem a espera
        self._trabalho_medio += (trabalho - self._trabalho_medio) * 0.05
        if self._trabalho_medio > 1000.0 / cfg.FPS - 1.5:
            self.lirio.intervalo_recalculo = 3
        elif self._trabalho_medio < 1000.0 / cfg.FPS - 6.0:
            self.lirio.intervalo_recalculo = 2

    def executar(self) -> None:
        self._trabalho_medio = 0.0
        while self.executando:
            dt = min(self.relogio.tick(cfg.FPS) / 1000.0, 1.0 / 20.0)
            self._ajustar_desempenho()
            self._processar_eventos(dt)
            if not self.pausado:
                self._atualizar(dt)
            self.desenhar()
            self._apresentar()
            pygame.display.flip()
        pygame.quit()


def main() -> int:
    # garante que os módulos do projeto sejam encontrados ao executar de outra pasta
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    Aplicacao().executar()
    return 0


if __name__ == "__main__":
    sys.exit(main())
