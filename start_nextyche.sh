#!/usr/bin/env bash
set -e
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

# Prüfen, ob Ollama läuft – falls nicht, leise im Hintergrund starten
if ! curl -s http://localhost:11434/api/tags >/dev/null 2>&1; then
    nohup ollama serve >/tmp/ollama_nextyche.log 2>&1 &
    sleep 2
fi

exec python3 "$SCRIPT_DIR/nextyche_hud.py"