"""
configuracoes.py — Configurações gerais do projeto Flor Generativa.

Todos os parâmetros ajustáveis do projeto ficam concentrados aqui:
dimensões da janela, composição da planta, paletas, iluminação, vento,
ciclo dia/noite e quantidade de partículas.
"""

from __future__ import annotations

from typing import Dict, List, Tuple

Cor = Tuple[float, float, float]  # cores normalizadas no intervalo 0..1

# ---------------------------------------------------------------------------
# Janela e renderização
# ---------------------------------------------------------------------------
LARGURA: int = 1280
ALTURA: int = 820
FPS: int = 60
TITULO: str = "Flor Generativa — um lírio feito de matemática"

# Aparência da tela
# FUNDO_LIMPO: só as flores sobre preto puro (sem estrelas, luzes desfocadas,
# brilho de fundo nem pólen flutuando). False devolve o cenário completo.
FUNDO_LIMPO: bool = True
# A interface (textos e indicadores) começa oculta; a tecla H mostra/oculta.
MOSTRAR_INTERFACE: bool = False

# Semente das irregularidades orgânicas. Use None para uma planta diferente
# a cada execução (e a cada reinício com a tecla R).
SEMENTE: int | None = 11

# Distância focal da projeção em perspectiva (pixels).
DISTANCIA_FOCAL: float = 1150.0

# ---------------------------------------------------------------------------
# Composição da planta
# ---------------------------------------------------------------------------
POSICAO_BASE_CAULE: Tuple[float, float] = (0.48, 1.04)   # frações da janela
POSICAO_TOPO_CAULE: Tuple[float, float] = (0.50, 0.17)

COMPRIMENTO_PETALA: float = 176.0

# Cabeças florais presas ao caule:
#   t           posição ao longo do caule (0 = base, 1 = topo)
#   deslocamento posição da flor relativa ao caule, em pixels (pedicelo)
#   eixo        direção para onde a flor olha (x direita, y baixo, z para dentro)
#   escala      tamanho relativo
#   botao       True = botão fechado
#   atraso      atraso relativo na abertura (cada flor abre no seu tempo)
CABECAS: List[Dict] = [
    {"t": 0.80, "deslocamento": (-200, -20), "eixo": (-0.62, -0.22, -0.75), "escala": 0.95,
     "botao": False, "atraso": 0.00},
    {"t": 0.62, "deslocamento": (215, -25), "eixo": (0.66, -0.12, -0.74), "escala": 1.00,
     "botao": False, "atraso": 0.35},
    {"t": 0.40, "deslocamento": (-185, 70), "eixo": (-0.55, 0.38, -0.74), "escala": 0.92,
     "botao": False, "atraso": 0.70},
    {"t": 1.00, "deslocamento": (0, 0), "eixo": (0.10, -0.96, -0.26), "escala": 0.58,
     "botao": True, "atraso": 0.0},
]

# Malha usada para calcular normais suaves de cada pétala
RESOLUCAO_PETALA: Tuple[int, int] = (24, 10)
# Pontos de "tinta" por pétala: (ao longo do comprimento, ao longo da largura)
PONTOS_PETALA: Tuple[int, int] = (56, 26)
PELOS_POR_PETALA: int = 90
QUANTIDADE_FOLHAS: int = 6

# ---------------------------------------------------------------------------
# Paletas das pétalas (tecla T alterna)
# ---------------------------------------------------------------------------
# "densidade_pintas" usa só o primeiro valor (multiplicador da quantidade de pintas)
PALETAS: Dict[str, Dict[str, Cor]] = {
    # lírio oriental rosa (tipo "Stargazer")
    "rosa": {
        "base": (0.86, 0.10, 0.36),
        "profunda": (0.62, 0.04, 0.24),
        "borda": (0.99, 0.84, 0.90),
        "faixa": (0.90, 0.88, 0.32),
        "garganta": (0.62, 0.78, 0.30),
        "pinta": (0.40, 0.02, 0.13),
        "verso": (0.93, 0.55, 0.68),
        "pelos": (1.00, 0.90, 0.95),
        "botao": (0.70, 0.78, 0.30),
        "filamento": (0.78, 0.86, 0.36),
        "antera": (0.86, 0.42, 0.10),
        "pistilo": (0.62, 0.78, 0.28),
        "densidade_pintas": (1.0, 0.0, 0.0),
    },
    # lírio branco com nuances creme e rosa
    "branca": {
        "base": (0.97, 0.95, 0.93),
        "profunda": (0.95, 0.80, 0.84),
        "borda": (1.00, 1.00, 1.00),
        "faixa": (0.86, 0.90, 0.58),
        "garganta": (0.74, 0.84, 0.50),
        "pinta": (0.80, 0.36, 0.50),
        "verso": (0.90, 0.92, 0.82),
        "pelos": (1.00, 1.00, 1.00),
        "botao": (0.78, 0.86, 0.60),
        "filamento": (0.86, 0.90, 0.70),
        "antera": (0.82, 0.52, 0.16),
        "pistilo": (0.74, 0.84, 0.56),
        "densidade_pintas": (0.4, 0.0, 0.0),
    },
}
PALETA_INICIAL: str = "rosa"

COR_CAULE: Cor = (0.150, 0.360, 0.160)
COR_CAULE_LUZ: Cor = (0.440, 0.700, 0.320)
COR_FOLHA: Cor = (0.110, 0.300, 0.130)
COR_FOLHA_LUZ: Cor = (0.380, 0.620, 0.280)
COR_FOLHA_VERSO: Cor = (0.280, 0.460, 0.260)

COR_POLEN: Cor = (1.000, 0.700, 0.300)
COR_VAGALUME: Cor = (0.780, 1.000, 0.620)

# Céu: (topo, base). Fundo escuro em ambos; o dia é um grafite mais claro.
CEU_NOITE: Tuple[Cor, Cor] = ((0.002, 0.003, 0.010), (0.012, 0.016, 0.034))
CEU_DIA: Tuple[Cor, Cor] = ((0.018, 0.020, 0.026), (0.070, 0.074, 0.084))

# ---------------------------------------------------------------------------
# Iluminação: direção (aponta para a fonte de luz), cor, ambiente, difusa
# ---------------------------------------------------------------------------
LUZ_NOITE = {
    "direcao": (0.55, -0.60, -0.58),
    "cor": (0.70, 0.76, 1.00),
    "ambiente": 0.40,
    "difusa": 0.50,
}
LUZ_DIA = {
    "direcao": (-0.55, -0.62, -0.56),
    "cor": (1.00, 0.97, 0.93),
    "ambiente": 0.55,
    "difusa": 0.60,
}

# ---------------------------------------------------------------------------
# Vento
# ---------------------------------------------------------------------------
VENTO_PADRAO: float = 0.40
VENTO_MINIMO: float = 0.0
VENTO_MAXIMO: float = 1.5
VENTO_PASSO: float = 0.1

# ---------------------------------------------------------------------------
# Ciclo dia / noite e abertura
# ---------------------------------------------------------------------------
DURACAO_TRANSICAO_CICLO: float = 7.0   # segundos entre noite e dia
ATRASO_AMANHECER_INICIAL: float = 1.2  # segundos até o primeiro amanhecer
ABERTURA_INICIAL: float = 0.04         # as flores começam como botões
ABERTURA_NOITE: float = 0.26           # quanto as flores ficam abertas à noite
TEMPO_FLORESCIDA: float = 6.0          # segundos abertas após a tecla B

# ---------------------------------------------------------------------------
# Partículas
# ---------------------------------------------------------------------------
QUANTIDADE_POLEN_AMBIENTE: int = 60
QUANTIDADE_ESTRELAS: int = 200
QUANTIDADE_BOKEH: int = 10
POLEN_POR_CLIQUE: int = 55
RASTROS_VENTO_MAXIMO: int = 70         # linhas de vento visíveis com vento forte
