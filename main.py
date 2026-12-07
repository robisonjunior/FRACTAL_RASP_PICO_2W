from machine import Pin, SPI, I2C, ADC, PWM, freq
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

# Display ST7796S em SPI0 a 75 MHz
spi = SPI(0, baudrate=75_000_000, polarity=0, phase=0, sck=Pin(2), mosi=Pin(3), miso=Pin(4))
tft = ST7796(spi, cs=Pin(5), dc=Pin(6), rst=Pin(7))

# Touch Capacitivo GT911 (I2C0: GP8/GP9, TPRST=GP10, TPINT=GP11)
tp_rst = Pin(10, Pin.OUT, value=0)
tp_int = Pin(11, Pin.OUT, value=0)
time.sleep_ms(50)
tp_rst(1)
time.sleep_ms(10)
tp_int.init(Pin.IN)
time.sleep_ms(100)

i2c = I2C(0, sda=Pin(8), scl=Pin(9), freq=400_000)
devs = i2c.scan()
GT911_ADDR = 0x5D if 0x5D in devs else (0x14 if 0x14 in devs else None)

joy_x = ADC(Pin(26))
joy_y = ADC(Pin(27))
joy_sw = Pin(22, Pin.IN, Pin.PULL_UP)
btn1 = Pin(15, Pin.IN, Pin.PULL_UP)  # Zoom Out (toque curto) / Reset (segurar)
btn2 = Pin(14, Pin.IN, Pin.PULL_UP)  # Troca paleta de cores

W, H = 160, 240
mapa_iter = bytearray(W * H)
linha_buf = bytearray(320 * 2)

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
                if zr2 + zi2 > 65536:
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

# Variaveis de camera e animacao
centro_x = 0.0
centro_y = 0.0
zoom = 1.0
angulo = 0.0
fase_cor = 0
tema = 0
pausado = False
dedo_ativo = False

print("Zoom por toque ativo! Toque na tela = Zoom In | BTN1 = Zoom Out / Reset | Joystick = Mover")

while True:
    ESCALA = 16384

    # 1. Leitura do Touch GT911: tocar na tela centraliza no ponto e aplica Zoom 2x
    if GT911_ADDR:
        status = i2c.readfrom_mem(GT911_ADDR, 0x814E, 1, addrsize=16)[0]
        if status & 0x80:
            if (status & 0x0F) > 0:
                if not dedo_ativo and zoom < 180.0:
                    dedo_ativo = True
                    dados = i2c.readfrom_mem(GT911_ADDR, 0x8150, 4, addrsize=16)
                    tx = dados[0] | (dados[1] << 8)
                    ty = dados[2] | (dados[3] << 8)
                    # Converte coordenada do toque (0..319, 0..479) para o plano complexo
                    centro_x += ((tx - 160) / 320.0) * (2.8 / zoom)
                    centro_y += ((ty - 240) / 480.0) * (4.2 / zoom)
                    zoom *= 2.0
                    bip(1900, 20)
            else:
                dedo_ativo = False
            i2c.writeto_mem(GT911_ADDR, 0x814E, b'\x00', addrsize=16)

    # 2. BTN1 (GP15): Toque curto = Zoom Out 2x | Segurar = Reset 1x
    if btn1.value() == 0:
        t0 = time.ticks_ms()
        while btn1.value() == 0:
            if time.ticks_diff(time.ticks_ms(), t0) > 450:
                centro_x, centro_y, zoom = 0.0, 0.0, 1.0
                bip(900, 50)
                break
        else:
            zoom = max(0.5, zoom / 2.0)
            bip(1200, 25)
        time.sleep_ms(120)

    # 3. BTN2 (GP14): Troca paleta de cores
    if btn2.value() == 0:
        tema = (tema + 1) % 4
        bip(2100, 25)
        time.sleep_ms(150)

    # 4. Clique no Joystick (GP22): Congela/solta a forma para dar zoom com calma
    if joy_sw.value() == 0:
        pausado = not pausado
        bip(1500 if not pausado else 1000, 35)
        time.sleep_ms(220)

    # 5. Joystick (Eixos X/Y): Navega pela tela (move a camera)
    vx = joy_y.read_u16()
    vy = joy_x.read_u16()
    passo_cam = 0.12 / zoom
    if vx < 18000:
        centro_x -= passo_cam
    elif vx > 48000:
        centro_x += passo_cam
    if vy < 18000:
        centro_y -= passo_cam
    elif vy > 48000:
        centro_y += passo_cam

    # Calcula quadro atual
    jx_f = 0.7885 * math.cos(angulo)
    jy_f = 0.7885 * math.sin(angulo)

    dx = int((2.8 / (160 * zoom)) * ESCALA)
    dy = int((4.2 / (240 * zoom)) * ESCALA)
    x0 = int(centro_x * ESCALA) - 80 * dx
    y0 = int(centro_y * ESCALA) - 120 * dy

    # Aumenta detalhes automaticamente conforme o zoom fica mais profundo (64 -> 110 iteracoes)
    max_iter = min(110, 64 + int(math.log(max(1.0, zoom)) * 10))

    calcular_julia_rp2350(mapa_iter, x0, y0, dx, dy, max_iter, int(jx_f * ESCALA), int(jy_f * ESCALA))
    pal = gerar_paleta(tema, fase_cor)
    desenhar_quadro(pal)

    if not pausado:
        angulo += 0.045
    fase_cor = (fase_cor + 3) % 127
    led_d1.value(not led_d1.value())