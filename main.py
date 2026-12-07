from machine import Pin, SPI, ADC, PWM, freq
from st7796 import ST7796
import micropython
import time
import math

# Overclock estavel do RP2350 (Pico 2 W) para 300 MHz
freq(300_000_000)

# Mantem LED1 RGB (GP12) apagado na EP-0172
Pin(12, Pin.OUT, value=0)
led_d1 = Pin(16, Pin.OUT, value=0)
led_d2 = Pin(17, Pin.OUT, value=0)

buzzer = PWM(Pin(13))
buzzer.duty_u16(0)

def bip(f=1600, ms=25):
    buzzer.freq(f)
    buzzer.duty_u16(15000)
    time.sleep_ms(ms)
    buzzer.duty_u16(0)

# Display ST7796S em SPI0 a 75 MHz (divisor exato dos 300 MHz do RP2350)
spi = SPI(0, baudrate=75_000_000, polarity=0, phase=0, sck=Pin(2), mosi=Pin(3), miso=Pin(4))
tft = ST7796(spi, cs=Pin(5), dc=Pin(6), rst=Pin(7))

joy_x = ADC(Pin(26))
joy_y = ADC(Pin(27))
joy_sw = Pin(22, Pin.IN, Pin.PULL_UP)
btn1 = Pin(15, Pin.IN, Pin.PULL_UP)  # Liga/desliga mergulho de zoom automatico
btn2 = Pin(14, Pin.IN, Pin.PULL_UP)  # Alterna paleta de cores

# Resolucao interna 160x240 -> expandida 2x para preencher 320x480 com alta nitidez
W, H = 160, 240
mapa_iter = bytearray(W * H)
linha_buf = bytearray(320 * 2)

# Nucleo matematico nativo ARM Cortex-M33 (@micropython.viper) com 64 iteracoes
@micropython.viper
def calcular_julia_rp2350(buf: ptr8, x0: int, y0: int, dx: int, dy: int, max_it: int, jx: int, jy: int):
    idx: int = 0
    cy: int = y0
    for _ in range(240):
        cx: int = x0
        for _ in range(160):
            zr: int = cx
            zi: int = cy
            it: int = 0
            while it < max_it:
                zr2: int = (zr * zr) >> 14
                zi2: int = (zi * zi) >> 14
                if zr2 + zi2 > 65536:  # 4.0 << 14 (maior precisao no zoom!)
                    break
                zi = ((zr * zi) >> 13) + jy
                zr = zr2 - zi2 + jx
                it += 1

            buf[idx] = 127 if it == max_it else ((it * 2) % 127)
            idx += 1
            cx += dx
        cy += dy

@micropython.viper
def expandir_linha_2x(src: ptr8, dst: ptr8, pal: ptr8, offset: int):
    s_idx: int = offset
    d_idx: int = 0
    for _ in range(160):
        c: int = src[s_idx] << 1
        hi: int = pal[c]
        lo: int = pal[c + 1]
        dst[d_idx] = hi
        dst[d_idx + 1] = lo
        dst[d_idx + 2] = hi
        dst[d_idx + 3] = lo
        s_idx += 1
        d_idx += 4

# Paleta estendida de 128 cores suaves para degradês mais ricos
def gerar_paleta(tema=0, shift=0):
    pal = bytearray(128 * 2)
    for i in range(127):
        t = ((i + shift) % 127) / 127.0 * 6.283185
        if tema == 0:    # Neon Psicodelico
            r = int((math.sin(t) * 0.5 + 0.5) * 31)
            g = int((math.sin(t + 2.094) * 0.5 + 0.5) * 63)
            b = int((math.sin(t + 4.188) * 0.5 + 0.5) * 31)
        elif tema == 1:  # Plasma Eletrico
            r = int((math.sin(t * 2.0) * 0.5 + 0.5) * 31)
            g = int((math.cos(t) * 0.5 + 0.5) * 48)
            b = int((math.sin(t + 1.57) * 0.5 + 0.5) * 31)
        elif tema == 2:  # Fogo / Lava
            v = (i + shift) % 127
            r = min(31, v >> 1)
            g = max(0, min(63, v - 36))
            b = max(0, min(31, (v - 84) >> 1))
        else:            # Ouro / Esmeralda
            r = int((math.cos(t) * 0.5 + 0.5) * 28)
            g = int((math.sin(t) * 0.5 + 0.5) * 63)
            b = int((math.sin(t * 3.0) * 0.5 + 0.5) * 16)
        cor = (r << 11) | (g << 5) | b
        pal[i * 2] = (cor >> 8) & 0xFF
        pal[i * 2 + 1] = cor & 0xFF
    # Nucleo interno do fractal em azul-profundo sutil
    pal[254] = 0x00
    pal[255] = 0x06
    return pal

def desenhar_quadro(paleta):
    tft.set_window(0, 0, 319, 479)
    tft.dc(1)
    tft.cs(0)
    for y in range(240):
        expandir_linha_2x(mapa_iter, linha_buf, paleta, y * 160)
        spi.write(linha_buf)
        spi.write(linha_buf)
    tft.cs(1)

angulo = 0.0
fase_cor = 0
tema = 0
modo_zoom_auto = False
zoom = 1.0
zoom_dir = 1.04

print("Pico 2 W (RP2350 @ 300 MHz) ativo! Fractal HD em execucao...")

while True:
    ESCALA = 16384  # Ponto fixo Q17.14 (4x mais precisao que no Pico W)

    offset_jx = ((joy_y.read_u16() - 32768) / 32768.0) * 0.35
    offset_jy = ((joy_x.read_u16() - 32768) / 32768.0) * 0.35

    jx_f = 0.7885 * math.cos(angulo) + offset_jx
    jy_f = 0.7885 * math.sin(angulo) + offset_jy

    if modo_zoom_auto:
        zoom *= zoom_dir
        if zoom > 14.0 or zoom < 0.85:
            zoom_dir = 1.0 / zoom_dir

    dx = int((2.8 / (160 * zoom)) * ESCALA)
    dy = int((4.2 / (240 * zoom)) * ESCALA)
    x0 = -80 * dx
    y0 = -120 * dy

    calcular_julia_rp2350(mapa_iter, x0, y0, dx, dy, 64, int(jx_f * ESCALA), int(jy_f * ESCALA))
    pal = gerar_paleta(tema, fase_cor)
    desenhar_quadro(pal)

    angulo += 0.055
    fase_cor = (fase_cor + 3) % 127
    led_d1.value(not led_d1.value())

    # BTN1 (GP15): Ativa/desativa mergulho de zoom profundo (ate 14x)
    if btn1.value() == 0:
        modo_zoom_auto = not modo_zoom_auto
        if not modo_zoom_auto:
            zoom = 1.0
        bip(1500, 30)
        time.sleep_ms(150)

    # BTN2 (GP14): Troca entre as 4 paletas de 128 cores
    if btn2.value() == 0:
        tema = (tema + 1) % 4
        bip(2000, 30)
        time.sleep_ms(150)

    # Clique no Joystick (GP22): Congela a forma e mantem apenas o fluxo de cores
    if joy_sw.value() == 0:
        bip(1000, 40)
        time.sleep_ms(250)
        while joy_sw.value() == 1:
            pal = gerar_paleta(tema, fase_cor)
            desenhar_quadro(pal)
            fase_cor = (fase_cor + 3) % 127
        bip(1800, 40)
        time.sleep_ms(250)