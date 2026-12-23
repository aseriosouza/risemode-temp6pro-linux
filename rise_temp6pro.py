#!/usr/bin/env python3
"""
Driver do display do air cooler Rise Mode Temp 6 Pro para Linux.

Protocolo extraido por engenharia reversa do DeviceDriver.exe oficial
(Air Cooler Rise Mode - Software (Windows), Inno Setup -> app/DeviceDriver.exe)
e confirmado contra o report descriptor do proprio device:

    06 01 ff   Usage Page (Vendor-defined 0xFF01)
    09 01      Usage 1
    a1 01      Collection (Application)
    85 07        Report ID 0x07
    75 08        Report Size 8 bits
    95 3f        Report Count 63
    b1 02        FEATURE (Data,Var,Abs)

Ou seja: feature report ID 0x07 com 63 bytes de dados (buffer de 64 com o ID).

Layout do report:
    buf[0] = 0x07                 report ID
    buf[1] = temperatura / 100 % 10
    buf[2] = temperatura / 10  % 10
    buf[3] = temperatura % 10
    buf[4] = flags: bit0 (0x01) = Fahrenheit, 0 = Celsius
                    bit4 (0x10) = o segundo valor e' uso de CPU em %
    buf[5] = uso / 100 % 10
    buf[6] = uso / 10  % 10
    buf[7] = uso % 10
    buf[8..63] = 0
O app oficial envia a cada 1000 ms. Temperatura limitada a 999, uso a 100.

IMPORTANTE: o device precisa estar ligado ao driver usbhid do kernel. Se algum
script com pyusb desanexar o driver, o /dev/hidraw some e o controlador passa a
ignorar tudo. Nesse caso rode `sudo ./reanexar.sh`.

Uso:
    ./rise_temp6pro.py --demo      # alterna 11/99, para conferir a olho
    ./rise_temp6pro.py --test      # 88 C / 88% fixo
    ./rise_temp6pro.py             # loop com valores reais
"""

import argparse
import fcntl
import glob
import os
import sys
import time

VENDOR_ID = 0x1A2C
PRODUCT_ID = 0x4984

REPORT_ID = 0x07
REPORT_LEN = 64          # 1 byte de report ID + 63 de dados

FLAG_FAHRENHEIT = 0x01
FLAG_USAGE = 0x10        # o segundo valor e' uso de CPU
CMD_PROBE = 0xFD


def _hidiocsfeature(size):
    """_IOC(_IOC_WRITE|_IOC_READ, 'H', 0x06, size)"""
    return 0xC0000000 | (size << 16) | (ord("H") << 8) | 0x06


def digits(value, limit):
    v = max(0, min(int(value), limit))
    return (v // 100) % 10, (v // 10) % 10, v % 10


def build_report(temp, usage, fahrenheit=False):
    """Monta os 64 bytes do feature report, com o report ID no byte 0."""
    t_h, t_d, t_u = digits(temp, 999)
    u_h, u_d, u_u = digits(usage, 100)

    flags = FLAG_USAGE
    if fahrenheit:
        flags |= FLAG_FAHRENHEIT

    buf = bytearray(REPORT_LEN)
    buf[0] = REPORT_ID
    buf[1], buf[2], buf[3] = t_h, t_d, t_u
    buf[4] = flags
    buf[5], buf[6], buf[7] = u_h, u_d, u_u
    return bytes(buf)


def find_nodes():
    """Nos hidraw do cooler, com o que declara o feature report ID 7 na frente."""
    alvo = f"{VENDOR_ID:08X}:{PRODUCT_ID:08X}"
    encontrados = []
    for path in sorted(glob.glob("/dev/hidraw*")):
        nome = os.path.basename(path)
        uevent = f"/sys/class/hidraw/{nome}/device/uevent"
        try:
            with open(uevent) as fh:
                if alvo not in fh.read().upper():
                    continue
        except OSError:
            continue

        # prioriza o no cuja collection declara Report ID 7 + FEATURE
        prioridade = 1
        try:
            with open(f"/sys/class/hidraw/{nome}/device/report_descriptor", "rb") as fh:
                desc = fh.read()
            if b"\x85\x07" in desc and b"\xb1\x02" in desc:
                prioridade = 0
        except OSError:
            pass
        encontrados.append((prioridade, path))

    if not encontrados:
        raise RuntimeError(
            "nenhum /dev/hidraw do cooler encontrado.\n"
            "O driver usbhid provavelmente esta desanexado. Rode:\n"
            "    sudo ./reanexar.sh"
        )
    encontrados.sort()
    return [p for _, p in encontrados]


class Display:
    def __init__(self, node=None):
        self.nodes = [node] if node else find_nodes()
        self.node = self.nodes[0]

    def send(self, buf):
        """Envia o feature report; tenta os outros nos se o primeiro falhar."""
        erro = None
        for node in self.nodes:
            try:
                fd = os.open(node, os.O_RDWR)
                try:
                    fcntl.ioctl(fd, _hidiocsfeature(len(buf)), buf)
                    self.node = node
                    return True
                finally:
                    os.close(fd)
            except OSError as exc:
                erro = exc
        raise RuntimeError(f"falha ao escrever em {self.nodes}: {erro}")

    def probe(self):
        buf = bytearray(REPORT_LEN)
        buf[0] = REPORT_ID
        buf[1] = CMD_PROBE
        return self.send(bytes(buf))

    def update(self, temp, usage, fahrenheit=False):
        return self.send(build_report(temp, usage, fahrenheit))


def read_temp():
    import psutil

    temps = psutil.sensors_temperatures()
    coretemp = temps.get("coretemp") or []
    for entry in coretemp:
        if "Package" in (entry.label or ""):
            return entry.current
    if coretemp:
        return coretemp[0].current
    for chip in ("k10temp", "zenpower"):
        entries = temps.get(chip) or []
        for label in ("Tdie", "Tctl"):
            for entry in entries:
                if entry.label == label:
                    return entry.current
        if entries:
            return entries[0].current
    for entries in temps.values():
        if entries:
            return entries[0].current
    raise RuntimeError("nenhum sensor de temperatura encontrado")


def read_usage(interval=None):
    import psutil

    return psutil.cpu_percent(interval=interval)


def main():
    parser = argparse.ArgumentParser(description="Display do Rise Mode Temp 6 Pro")
    parser.add_argument("--demo", action="store_true",
                        help="alterna 11 e 99 para conferir a olho")
    parser.add_argument("--test", action="store_true",
                        help="mostra 88 C / 88%% fixo")
    parser.add_argument("--probe", action="store_true",
                        help="envia so o handshake 0x07 0xFD")
    parser.add_argument("--fahrenheit", action="store_true",
                        help="mostra a temperatura em Fahrenheit")
    parser.add_argument("--node", help="forca um /dev/hidrawN especifico")
    parser.add_argument("--interval", type=float, default=1.0,
                        help="intervalo entre atualizacoes (padrao: 1.0s)")
    parser.add_argument("--duration", type=float, default=15.0,
                        help="duracao de --test/--demo em segundos (padrao: 15)")
    args = parser.parse_args()

    try:
        display = Display(args.node)
    except RuntimeError as exc:
        print(f"[ERRO] {exc}", file=sys.stderr)
        return 1

    print(f"[OK] Display em {display.node} (candidatos: {', '.join(display.nodes)})")

    try:
        if args.probe:
            display.probe()
            print("Handshake 0x07 0xFD enviado.")
            return 0

        if args.demo:
            print(f"Alternando 11 <-> 99 por {args.duration:.0f}s. Va olhar o cooler.")
            fim = time.time() + args.duration
            i = 0
            while time.time() < fim:
                temp, uso = ((11, 11), (99, 99))[i % 2]
                display.update(temp, uso, args.fahrenheit)
                print(f"  enviando {temp} / {uso}%   ", end="\r", flush=True)
                i += 1
                time.sleep(2.0)
            print("\nDemo terminado.")
            return 0

        if args.test:
            print(f"Enviando 88 C / 88% por {args.duration:.0f}s.")
            fim = time.time() + args.duration
            while time.time() < fim:
                display.update(88, 88, args.fahrenheit)
                time.sleep(args.interval)
            return 0

        unidade = "F" if args.fahrenheit else "C"
        print(f"Atualizando a cada {args.interval}s. Ctrl+C para sair.")
        read_usage(interval=None)
        while True:
            temp = read_temp()
            usage = read_usage(interval=args.interval)
            if args.fahrenheit:
                temp = temp * 1.8 + 32
            display.update(temp, usage, args.fahrenheit)
            print(f"  {temp:.0f}{unidade}  |  {usage:.0f}% uso   ", end="\r", flush=True)

    except KeyboardInterrupt:
        print("\nEncerrado.")
        return 0
    except Exception as exc:
        print(f"\n[ERRO] {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
