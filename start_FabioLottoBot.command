#!/usr/bin/env bash
# === FabioLottoBot (Desktop) — macOS Launcher ===
set -Eeuo pipefail
cd "$(dirname "$0")"
# Trova Python
CANDIDATES=("${PYTHON:-}" "/opt/homebrew/bin/python3" "/usr/local/bin/python3" "/usr/bin/python3" "python3")
PY=""
for p in "${CANDIDATES[@]}"; do
  if [ -n "$p" ] && command -v "$p" >/dev/null 2>&1; then PY="$p"; break; fi
done
if [ -z "$PY" ]; then
  osascript -e 'display alert "Python 3 non trovato" message "Installa Homebrew e poi: brew install python"'
  exit 1
fi
# Crea venv se manca
if [ ! -d ".venv" ]; then
  "$PY" -m venv .venv
fi
source .venv/bin/activate
# Installa dipendenze
python -m pip install --upgrade pip >/dev/null
pip install -r requirements.txt
# Chiedi token se mancante (salvato in token.txt)
if [ ! -f "token.txt" ]; then
  read -p "Incolla qui il BOT TOKEN di @BotFather: " TOKEN
  if [ -z "$TOKEN" ]; then
    echo "Nessun token inserito."; exit 1
  fi
  printf "%s" "$TOKEN" > token.txt
  chmod 600 token.txt || true
fi
export BOT_TOKEN="$(cat token.txt)"
export MPLBACKEND=Agg
echo "Avvio FabioLottoBot (polling). Chiudi la finestra per fermarlo."
exec python "FabioLottoBot_auto.py"
