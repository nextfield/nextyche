# nextyche

**nextyche** ist ein lokaler Desktop-KI-Assistent von **nextfield** (`AI. Tech. Insigths.`), der auf Python, Tkinter und einer lokalen Ollama-Instanz basiert. Alle Chats, Erinnerungen und Sandbox-Dateien bleiben vollständig lokal auf dem eigenen System.

**Aktuelle Version:** `v0.7.0`

## Features

- **Multi-Session-Chat-Sidebar:** Mehrere getrennte Chat-Sitzungen parallel verwalten (`+ Neuer Chat`, umbenennen per Doppelklick oder Button, löschen, ein-/ausblenden über `Chats`).
- **Persistentes Gedächtnis (`memory.json`):** Dauerhafte Fakten über den Button `Erinnere dich` speichern und über das `Gedächtnis`-Fenster verwalten.
- **CODE-STUDIO:** Integriertes Split-Screen-Codefenster mit Zeilennummern, Syntax-Highlighting (Pygments), Sprachauswahl, Copy/Paste und `Mit Code senden`.
- **Workspace (`workspace/`):** Lokale Text-, Code- und PDF-Dateien in den Kontext laden.
- **Playground-Sandbox (`playground/`):** Isolierter Arbeitsordner, in dem `nextyche` über Steuer-Tags (`[[MKDIR: ...]]`, `[[WRITE_FILE: ...]]`) Ordner und Dateien anlegen kann – wahlweise im `PG: AUTO`- oder `PG: BESTÄTIGEN`-Modus.
- **Linux-Starter (`start_nextyche.sh`):** Startet Ollama bei Bedarf leise im Hintergrund und öffnet anschließend `nextyche_hud.py` ohne dauerhaftes Terminalfenster.

## Voraussetzungen

- Python 3 (inkl. `tkinter`)
- Lokal laufendes [Ollama](https://ollama.com/) mit dem in `config.json` eingetragenen Modell (Standard: `nextyche`)
- Python-Pakete: `requests` (optional: `pypdf`, `Pillow`, `pygments`)

## Starten

### Direkt per Skript (Linux)
```bash
chmod +x start_nextyche.sh
./start_nextyche.sh