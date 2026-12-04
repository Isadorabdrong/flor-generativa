# Flor Generativa — um lírio feito de matemática

![Flor Generativa](captura.png)

Uma planta de lírio interativa, desenhada e animada inteiramente por código
em Python. Não há imagens, SVGs ou modelos 3D: cada pétala, estame, folha e
o caule nascem de curvas de Bézier, superfícies paramétricas, ruído de Perlin
e física de molas.

Visual inspirado no lírio oriental rosa (tipo *Stargazer*): pétalas
pintadas ponto a ponto, com pintas escuras, faixa central amarelo-esverdeada,
margens claras e pelos finos que brilham contra o fundo escuro. Uma paleta de
lírio branco está disponível na tecla **T**.

## Requisitos

- Windows 10/11, macOS (Intel ou Apple Silicon) ou Linux.
- Python 3.10 a 3.13 (testado com Python 3.13 em um Mac M1).

## Jeito mais fácil

Os scripts abaixo criam o ambiente na primeira vez, instalam as dependências e
abrem o programa.

- **Windows:** dê dois cliques em `executar.bat`.
- **macOS / Linux:** no Terminal, dentro da pasta do projeto, rode `./executar.sh`.

## Instalação manual

### Windows (PowerShell ou Prompt de Comando)

```bat
cd flor-generativa
py -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python main.py
```

Se o PowerShell bloquear a ativação do ambiente, rode uma vez
`Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`, ou use o Prompt de Comando.
Se o comando `py` não existir, instale o Python em python.org e marque
**"Add python.exe to PATH"** durante a instalação.

### macOS / Linux

```bash
cd flor-generativa
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python main.py
```

A janela tem 1280×820 pixels. Em telas menores, comuns em notebooks com
Windows, ela é reduzida automaticamente para caber, sem mudar o desenho.

## Controles

| Entrada        | Ação                                              |
|----------------|---------------------------------------------------|
| Mouse          | posição horizontal = direção e força do vento; movimentos rápidos criam rajadas |
| Clique na flor | a flor estremece e solta pólen das anteras        |
| Clique no ar   | uma lufada de vento em direção às flores          |
| W / S          | aumenta / diminui o vento                         |
| Espaço         | pausa / retoma                                    |
| B              | desabrochar: as flores se recolhem em botão e reabrem devagar |
| N              | alterna entre dia e noite                         |
| T              | alterna a paleta (rosa / branca)                  |
| R              | reinicia (amanhecer com as flores em botão)       |
| H              | mostra / oculta a interface (começa oculta)       |
| Esc            | sair                                              |

## Comportamento

- Ao iniciar é noite e as flores são botões. O dia amanhece sozinho e cada
  flor desabrocha no seu próprio ritmo.
- De dia as flores ficam abertas e acompanham o vento; à noite fecham
  suavemente (sem fechar por completo).
- Com o mouse por perto, a flor mais próxima se volta discretamente para ele
  e abre um pouco mais.
- Com vento forte surgem rastros de ar atravessando a cena.

## Como funciona

- **Pétalas** (`petala.py`): superfície 3D com linha central integrada a
  partir de um ângulo que cresce ao longo do comprimento (abertura na base e
  recurvatura na ponta), perfil lanceolado, calha central, bordas onduladas e
  torção. A malha das seis pétalas de cada flor é calculada em lote com NumPy.
- **Pintura por pontos**: cada pétala tem cerca de 1.400 pontos de tinta fixos
  com cor própria. A cada quadro eles são interpolados da malha (uma única
  multiplicação de matrizes), iluminados (difusa, translucidez, especular e
  oclusão na garganta), ordenados por profundidade e pintados direto no buffer
  de pixels. Estames e pistilo entram na profundidade em que estão.
- **Movimento**: molas amortecidas (`Mola`) e ruído de Perlin (`RuidoPerlin1D`)
  dão a cada pétala, estame, folha, pedicelo e ao caule seu próprio atraso e
  oscilação, o que evita movimentos repetitivos.
- **Abertura** (`SistemaAbertura`): máquina de estados natural → recolhendo →
  desabrochando → florescida, com transições por molas criticamente amortecidas.
- **Ambiente** (`ambiente.py`): céu em gradiente pré-calculado, névoa, vinheta,
  estrelas, luzes desfocadas (bokeh) e iluminação que muda do dia para a noite.

## Estrutura

```
main.py           execução principal, eventos, interface, janela
executar.bat      inicia no Windows (duplo clique)
executar.sh       inicia no macOS / Linux
flor.py           a planta: flores, estames, pistilo, botão, comportamento
petala.py         geometria, cores e movimento das pétalas
caule.py          caule, pedicelos, curvas de Bézier e hastes
folha.py          folhas lanceoladas com nervuras paralelas
animacao.py       molas, ruído, vento, ciclo dia/noite, abertura
particulas.py     pólen, vaga-lumes, brilhos, pincel de pontos, rastros de vento
ambiente.py       céu, estrelas, bokeh e iluminação
configuracoes.py  todos os parâmetros ajustáveis
```

## Desempenho

A meta é 60 FPS. Em Python puro a pintura de dezenas de milhares de pontos
por quadro é pesada, por isso o programa se adapta: quando um quadro passa do
orçamento de tempo, cada flor recalcula sua tinta a cada 3 quadros (em vez de
2) e a camada de fundo e caule é refeita a cada dois quadros. As flores
continuam sendo repintadas em todos os quadros, presas ao pedicelo.

Se o seu Mac estiver lento, reduza em `configuracoes.py`:

- `PONTOS_PETALA` (por exemplo `(46, 22)`);
- `PELOS_POR_PETALA`;
- o número de flores em `CABECAS`.

## Personalização

Por padrão a tela mostra só as flores sobre preto puro, sem textos. Em
`configuracoes.py`, `FUNDO_LIMPO = False` traz de volta o cenário completo (estrelas,
luzes desfocadas, brilho e pólen flutuante) e `MOSTRAR_INTERFACE = True` faz os
textos aparecerem desde o início.


Em `configuracoes.py` é possível mudar as paletas (`PALETAS`), a posição,
direção e tamanho de cada flor (`CABECAS`), a quantidade de folhas, a força
do vento, a duração do amanhecer e a semente das irregularidades (`SEMENTE`;
use `None` para uma planta diferente a cada execução).

## Licença

MIT — veja [LICENSE](LICENSE).
