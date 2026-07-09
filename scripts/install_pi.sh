#!/bin/sh
set -eu

PROJECT_DIR=${PROJECT_DIR:-/home/yanglab/Mlx90640Data/RAT-MONITOR-PROJECT-MASTER}

sudo apt update
sudo apt install -y \
  python3 python3-venv python3-pip \
  i2c-tools git \
  mosquitto mosquitto-clients \
  python3-dev libopenblas-dev

cd "$PROJECT_DIR"
./scripts/fetch_melexis_library.sh
make -C src/native
python3 -m venv .venv
. .venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt
pip install -e src/app

sudo cp config/mosquitto/rat-monitor.conf /etc/mosquitto/conf.d/rat-monitor.conf
sudo systemctl restart mosquitto

sudo cp config/udev/99-rat-monitor.rules /etc/udev/rules.d/99-rat-monitor.rules
sudo usermod -aG i2c,gpio "$USER"
sudo udevadm control --reload-rules
sudo udevadm trigger

sudo cp config/systemd/rat-monitor.service /etc/systemd/system/rat-monitor.service
sudo cp config/systemd/rat-monitor-web.service /etc/systemd/system/rat-monitor-web.service
sudo systemctl daemon-reload

echo "Install finished. Enable services with:"
echo "sudo systemctl enable --now rat-monitor.service rat-monitor-web.service"
