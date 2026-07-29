#!/usr/bin/env bash
# Detecta o display do cooler Risemode Temp 6 Pro no USB.
# Uso: ./detectar.sh            -> lista todos os USB e destaca candidatos
#      ./detectar.sh --monitor  -> monitora ao vivo (conecte/reconecte o cabo)

set -u

destacar_candidatos() {
  echo "===== Dispositivos USB atuais ====="
  lsusb
  echo ""
  echo "===== Procurando o ID do driver (aa88:8666) ====="
  if lsusb -d aa88: 2>/dev/null | grep -q .; then
    echo ">>> ENCONTRADO: $(lsusb -d aa88:)"
  else
    echo "aa88:8666 NAO encontrado."
  fi
  echo ""
  echo "===== Candidatos a display (HID desconhecidos, fora de teclado/mouse/wifi) ====="
  for d in /sys/bus/usb/devices/*/idVendor; do
    dir=$(dirname "$d")
    vid=$(cat "$d" 2>/dev/null)
    pid=$(cat "$dir/idProduct" 2>/dev/null)
    prod=$(cat "$dir/product" 2>/dev/null)
    manu=$(cat "$dir/manufacturer" 2>/dev/null)
    case "$vid" in
      1d6b|8087) continue ;;  # hubs/controllers
    esac
    echo "  $vid:$pid  |  ${manu:-?}  |  ${prod:-?}"
  done
}

if [ "${1:-}" = "--monitor" ]; then
  echo "Monitorando eventos USB. Conecte/reconecte o cabo do display agora."
  echo "Ctrl+C para sair."
  udevadm monitor --udev --subsystem-match=usb 2>/dev/null
else
  destacar_candidatos
fi
