<div align="center">

# 🌀 FRACTAL_RASP_PICO_2W
### Motor Gráfico de Fractais em Tempo Real para Raspberry Pi Pico 2 W (RP2350) + GeeekPi EP-0172

![Platform](https://img.shields.io/badge/Hardware-Raspberry%20Pi%20Pico%202%20W%20(RP2350)-C51A4A?style=for-the-badge&logo=raspberrypi&logoColor=white)
![Language](https://img.shields.io/badge/MicroPython-Viper%20ARM%20Thumb--2-2B2728?style=for-the-badge&logo=python&logoColor=white)
![Display](https://img.shields.io/badge/Display-ST7796S%203.5%22%20320x480-007ACC?style=for-the-badge)
![Touch](https://img.shields.io/badge/Touch-GT911%20Capacitivo-009688?style=for-the-badge)

*Renderização dinâmica do Conjunto de Julia com metamorfose geométrica contínua, zoom interativo por toque na tela, rotação de espectro (color cycling) e aceleração nativa ARM Cortex-M33 a 300 MHz.*

</div>

https://wiki.52pi.com/index.php?title=EP-0172
---

## ✨ Visão Geral do Projeto

O **FRACTAL_RASP_PICO_2W** explora o poder computacional do microcontrolador **RP2350** (ARM Cortex-M33 Dual-Core com 520 KB de SRAM) acoplado à placa de desenvolvimento **GeeekPi Pico Breadboard Kit Plus (EP-0172)** para gerar o **Conjunto de Julia** ($z_{n+1} = z_n^2 + c$) em tempo real.

Ao contrário de renderizadores estáticos, o sistema recalcula continuamente a geometria complexa enquanto rotaciona paletas de 128 cores, permitindo que o usuário toque diretamente nas espirais na tela para mergulhar em detalhes infinitos com ajuste automático de profundidade de cálculo.

```text
          . : + * # @ # * + : .
       . + @ % & * : . : * & % @ + .
     : # & * : .   ( c )   . : * & # :      z(n+1) = z(n)² + c
   . @ % : .   + # @ % @ # +   . : % @ .    c = 0.7885 · e^(iθ)
   * & *   . # % : .   . : % # .   * & *    Escala Q17.14 | 300 MHz
   . @ % : .   + # @ % @ # +   . : % @ .
     : # & * : .   ( z )   . : * & # :
       . + @ % & * : . : * & % @ + .
          . : + * # @ # * + : .
```

---

## 🚀 Arquitetura e Otimizações (RP2350 vs. RP2040)

Para alcançar alta definição e fluidez visual em MicroPython sobre um barramento SPI, o motor gráfico foi projetado em quatro camadas de otimização:

1. **Compilação Nativa (`@micropython.viper`):** Os loops críticos de iteração complexa e expansão de linha são compilados diretamente para código de máquina **ARM Thumb-2** do Cortex-M33 a **300 MHz**.
2. **Aritmética de Ponto Fixo de Alta Precisão (`Q17.14`):** Os números complexos são escalados por $2^{14}$ (`16384`), quadruplicando a precisão numérica em relação ao RP2040 (`Q19.12`) e permitindo ampliação limpa até **180×**.
3. **Profundidade Adaptativa de Iterações (`64 → 110`):** Conforme o usuário aproxima a câmera nas bordas fractais, o algoritmo eleva dinamicamente o limite máximo de iterações (`max_iter`) para preservar a nitidez dos filamentos internos.
4. **Barramento SPI0 em Rajada a 75 MHz:** O buffer interno de `160 × 240` pontos (`38,4 KB` em SRAM) é expandido em escala `2×` para preencher a resolução nativa de `320 × 480` pixels em formato **RGB565**, transmitindo linhas completas via SPI0.

| Característica Técnica | Pico W (`RP2040`) | Pico 2 W (`RP2350`) | Ganho no Projeto |
| :--- | :--- | :--- | :--- |
| **Núcleo / Clock** | Cortex-M0+ @ 250 MHz | **Cortex-M33 @ 300 MHz** | Maior throughput por ciclo |
| **SRAM Disponível** | 264 KB | **520 KB** | Buffers maiores e paletas de 128 cores |
| **Grade Interna** | `106 × 160` (escala 3×) | **`160 × 240` (escala 2×)** | **2,25× mais pixels calculados** |
| **Precisão Ponto Fixo** | `Q19.12` (`4096`) | **`Q17.14` (`16384`)** | Zoom 4× mais profundo sem pixelar |
| **Clock SPI Display** | 62,5 MHz | **75,0 MHz** | Atualização de tela mais rápida |

---

## 🔌 Mapeamento de Hardware (GeeekPi EP-0172)

| Periférico | Protocolo / Sinal | Pinos no Pico 2 W | Configuração no Firmware |
| :--- | :--- | :--- | :--- |
| **Display TFT 3,5" (ST7796S)** | SPI0 (`75 MHz`) | `GP2` (SCK), `GP3` (MOSI), `GP5` (CS), `GP6` (DC), `GP7` (RST) | Resolução `320 × 480` px (RGB565) |
| **Touch Capacitivo (GT911)** | I2C0 (`400 kHz`) | `GP8` (SDA), `GP9` (SCL), `GP10` (RST), `GP11` (INT) | Detecção automática (`0x5D` / `0x14`) |
| **Joystick Analógico** | ADC / Digital | `GP26` (ADC0 - Eixo Y), `GP27` (ADC1 - Eixo X), `GP22` (SW) | Navegação 2D + Pausa geométrica |
| **Botões Físicos** | Digital Input | `GP15` (`BTN1`), `GP14` (`BTN2`) | `Pin.PULL_UP` interno habilitado |
| **LEDs Indicadores** | Digital Output (3,3 V) | `GP16` (`D1`), `GP17` (`D2`) | `D1` pulsa a cada quadro renderizado |
| **Buzzer Piezoelétrico** | PWM | `GP13` | Feedback sonoro tátil nos comandos |
| **LED1 RGB (WS2812B)** | Digital Output (`0 V`) | `GP12` (via jumper `R18 = 0 Ω`) | Travado em `0 V` no boot (ver nota) |

> **Nota de Engenharia — LED1 RGB (`GP12` / `R18`):**  
> Na placa **EP-0172**, o LED endereçável WS2812B (`LED1`) é alimentado pela linha de **5 V (`VBUS`)**, exigindo nível lógico alto mínimo de $0,7 \times V_{DD} = 3,5\text{ V}$ no pino `DIN`, enquanto as saídas GPIO do RP2350 operam em **3,3 V**. Para evitar que ruídos no barramento de 5 V travem o LED em branco durante a energização, o firmware configura `Pin(12, Pin.OUT, value=0)` imediatamente na inicialização.

---

## 🎮 Guia de Controles Interativos

| Controle | Ação no Sistema | Feedback |
| :--- | :--- | :--- |
| **Toque na Tela (`GT911`)** | Centraliza a câmera no ponto tocado e aplica **Zoom In 2×** (até 180×) | Bip agudo (`1900 Hz`) |
| **Botão `BTN1` (`GP15`) — Curto** | Aplica **Zoom Out 2×** (afasta a visualização) | Bip médio (`1200 Hz`) |
| **Botão `BTN1` (`GP15`) — Segurar** | **Reseta** câmera e zoom para a visão inicial (`1×`, centro `0,0`) | Bip grave (`900 Hz`) |
| **Botão `BTN2` (`GP14`)** | Alterna entre as **4 paletas de 128 cores** (*Neon*, *Plasma*, *Lava*, *Esmeralda*) | Bip (`2100 Hz`) |
| **Joystick (Eixos X/Y)** | Move a câmera livremente pelo plano complexo (proporcional ao nível de zoom) | Deslocamento contínuo |
| **Clique no Joystick (`GP22`)** | **Congela / Retoma** a metamorfose geométrica (mantendo o fluxo de cores ativo) | Bip (`1000` / `1500 Hz`) |

---

## 📂 Estrutura do Repositório

```text
FRACTAL_RASP_PICO_2W/
├── main.py       # Firmware principal (RP2350 @ 300 MHz, Viper, Touch GT911 e Fractal Julia)
├── st7796.py     # Driver MicroPython para o controlador gráfico TFT ST7796S
└── README.md     # Documentação técnica e guia de operação
```

---

## 🛠️ Instalação e Uso

1. Grave o firmware oficial do **MicroPython para Raspberry Pi Pico 2 W (RP2350)** na placa (via modo `BOOTSEL` ou pelo **Thonny IDE**).
2. Conecte o Pico 2 W ao computador e transfira os arquivos `st7796.py` e `main.py` para a raiz (`/`) da memória flash interna.
3. Reinicie a alimentação da placa: o script `main.py` iniciará automaticamente em **300 MHz**.

---

## 📚 Referências Técnicas

* **Hardware Kit:** [52Pi Wiki — GeeekPi Pico Breadboard Kit Plus (EP-0172)](https://wiki.52pi.com/index.php?title=EP-0172)
* **SDK / Exemplos Oficiais:** [geeekpi/pico_breakboard_kit](https://github.com/geeekpi/pico_breakboard_kit)
* **Microcontrolador:** [Raspberry Pi RP2350 Datasheet](https://datasheets.raspberrypi.com/rp2350/rp2350-datasheet.pdf)

---

<div align="center">

Desenvolvido por **Robison Egydio Lopes Junior** ([@robisonjunior](https://github.com/robisonjunior))

</div>
