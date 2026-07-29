#!/usr/bin/env bash
# Devolve o display do cooler ao driver usbhid do kernel.
#
# Scripts que usam pyusb/libusb desanexam o driver do kernel e deixam a
# interface em usbfs. Nesse estado o /dev/hidraw do cooler desaparece e o
# controlador passa a aceitar tudo silenciosamente, sem mostrar nada na tela.
# Este script re-enumera o device para o usbhid assumir de novo.
#
# Uso: sudo ./reanexar.sh

set -u

VID=1a2c
PID=4984

if [ "$(id -u)" -ne 0 ]; then
  echo "Rode com sudo: sudo $0" >&2
  exit 1
fi

# Acha o caminho sysfs do device pelo VID/PID (ex.: 2-6)
DEV=""
for d in /sys/bus/usb/devices/*/idVendor; do
  dir=$(dirname "$d")
  [ "$(cat "$d" 2>/dev/null)" = "$VID" ] || continue
  [ "$(cat "$dir/idProduct" 2>/dev/null)" = "$PID" ] || continue
  DEV=$(basename "$dir")
  break
done

if [ -z "$DEV" ]; then
  echo "Device $VID:$PID nao encontrado. O cabo USB do cooler esta conectado?" >&2
  exit 1
fi

echo "Device encontrado: $DEV"

mostra_estado() {
  for i in /sys/bus/usb/devices/"$DEV"/"$DEV":*; do
    [ -d "$i" ] || continue
    drv=$(basename "$(readlink "$i/driver" 2>/dev/null)" 2>/dev/null) || drv=""
    echo "  $(basename "$i"): ${drv:-NENHUM}"
  done
}

echo ""
echo "== antes =="
mostra_estado

echo ""
echo "== re-enumerando =="
if echo -n "$DEV" > /sys/bus/usb/drivers/usb/unbind 2>/dev/null; then
  echo "  unbind ok"
else
  echo "  unbind falhou (talvez ja estivesse solto)"
fi
sleep 2
if echo -n "$DEV" > /sys/bus/usb/drivers/usb/bind 2>/dev/null; then
  echo "  bind ok"
else
  echo "  bind falhou"
fi
sleep 3

echo ""
echo "== depois =="
mostra_estado

echo ""
echo "== nos hidraw do cooler =="
# O uevent traz HID_ID=0003:00001A2C:00004984, por isso o padrao com curingas.
alvo_v=$(echo "$VID" | tr '[:lower:]' '[:upper:]')
alvo_p=$(echo "$PID" | tr '[:lower:]' '[:upper:]')
achou=0
for h in /dev/hidraw*; do
  [ -e "$h" ] || continue
  n=$(basename "$h")
  id=$(grep HID_ID "/sys/class/hidraw/$n/device/uevent" 2>/dev/null || true)
  case "$id" in
    *"$alvo_v"*"$alvo_p"*)
      achou=1
      rd="/sys/class/hidraw/$n/device/report_descriptor"
      marca=""
      # 85 07 = Report ID 7 ; b1 02 = FEATURE -> e' o no que interessa
      if [ -f "$rd" ] && od -An -tx1 -v "$rd" 2>/dev/null | tr -d ' \n' | grep -q "8507"; then
        marca="  <- este e' o do display"
      fi
      echo "  $h$marca"
      ;;
  esac
done

if [ "$achou" -eq 0 ]; then
  echo "  NENHUM - o usbhid nao conseguiu se ligar ao device."
  echo "  Tente desconectar e reconectar o cabo USB do cooler."
  exit 1
fi

echo ""
echo "Pronto. Agora rode o driver:  ./rise_temp6pro.py --demo"
