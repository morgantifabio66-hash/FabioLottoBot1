#!/usr/bin/env bash
# === FabioLottoBot (Desktop) — Linux Launcher ===
set -Eeuo pipefail
cd "$(dirname "$0")"
PY="${PYTHON:-python3}"
if ! command -v "$PY" >/dev/null 2>&1; then
  echo "Python 3 non trovato. Installa con: sudo apt install python3 python3-venv"
  exit 1
fi
if [ ! -d ".venv" ]; then
  "$PY" -m venv .venv
fi
source .venv/bin/activate
python -m pip install --upgrade pip >/dev/null
pip install -r requirements.txt
if [ ! -f "token.txt" ]; then
  read -p "Incolla qui il BOT TOKEN di @BotFather: " TOKEN
  if [ -z "$TOKEN" ]; then echo "Nessun token."; exit 1; fi
  printf "%s" "$TOKEN" > token.txt
  chmod 600 token.txt || true
fi
export BOT_TOKEN="$(cat token.txt)"
export MPLBACKEND=Agg
echo "Avvio FabioLottoBot (polling). Ctrl+C per fermare."
exec python "FabioLottoBot_auto.py"
