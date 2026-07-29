#!/usr/bin/env bash
# Instala o driver do display do Rise Mode Temp 6 Pro.
#
#   ./install.sh              instala a regra udev e o servico de usuario
#   ./install.sh --uninstall  desfaz
#
# Pede sudo apenas para a regra udev. O servico roda como usuario comum.

set -eu

REPO=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
DRIVER="$REPO/rise_temp6pro.py"
UDEV_RULE=/etc/udev/rules.d/99-risemode-temp6pro.rules
SERVICE_NAME=risemode-display.service
SERVICE_DIR="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user"
SERVICE="$SERVICE_DIR/$SERVICE_NAME"

desinstalar() {
  echo "== removendo o servico =="
  systemctl --user disable --now "$SERVICE_NAME" 2>/dev/null || true
  rm -f "$SERVICE"
  systemctl --user daemon-reload 2>/dev/null || true

  echo "== removendo a regra udev (precisa de sudo) =="
  sudo rm -f "$UDEV_RULE"
  sudo udevadm control --reload-rules || true

  echo "Desinstalado."
  exit 0
}

[ "${1:-}" = "--uninstall" ] && desinstalar

echo "== conferindo dependencias =="
if ! command -v python3 >/dev/null 2>&1; then
  echo "python3 nao encontrado. Instale com: sudo apt install python3" >&2
  exit 1
fi
if ! python3 -c "import psutil" 2>/dev/null; then
  echo "  psutil faltando, instalando..."
  sudo apt-get install -y python3-psutil
fi
echo "  ok"

echo ""
echo "== instalando a regra udev (precisa de sudo) =="
# Da acesso ao device sem root, para o servico nao precisar de privilegio.
sudo tee "$UDEV_RULE" >/dev/null <<'EOF'
# Rise Mode Temp 6 Pro - display do air cooler
SUBSYSTEM=="hidraw", ATTRS{idVendor}=="1a2c", ATTRS{idProduct}=="4984", MODE="0666"
SUBSYSTEM=="usb", ATTRS{idVendor}=="1a2c", ATTRS{idProduct}=="4984", MODE="0666"
EOF
sudo udevadm control --reload-rules
sudo udevadm trigger --subsystem-match=hidraw || true
echo "  $UDEV_RULE"

echo ""
echo "== instalando o servico de usuario =="
chmod +x "$DRIVER" "$REPO/reanexar.sh" 2>/dev/null || true
mkdir -p "$SERVICE_DIR"
cat > "$SERVICE" <<EOF
[Unit]
Description=Display do air cooler Rise Mode Temp 6 Pro
After=graphical-session.target

[Service]
Type=simple
ExecStart=/usr/bin/python3 $DRIVER
Restart=always
RestartSec=5

[Install]
WantedBy=default.target
EOF
systemctl --user daemon-reload
systemctl --user enable --now "$SERVICE_NAME"
echo "  $SERVICE"

echo ""
sleep 3
if systemctl --user is-active --quiet "$SERVICE_NAME"; then
  echo "Instalado e rodando."
  echo "O display ja deve estar mostrando a temperatura."
else
  echo "O servico nao subiu. Veja o log:"
  echo "    journalctl --user -u $SERVICE_NAME -n 30"
  echo ""
  echo "Se a mensagem for sobre /dev/hidraw nao encontrado, rode:"
  echo "    sudo $REPO/reanexar.sh"
fi
