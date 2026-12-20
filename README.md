# nextyche

**nextyche** ist ein lokaler Desktop-KI-Assistent von **nextfield** (`AI. Tech. Insigths.`), der auf Python, Tkinter und einer lokalen Ollama-Instanz basiert. Alle Chats, Erinnerungen, Profile und Sandbox-Dateien bleiben vollständig lokal auf dem eigenen System.

**Aktuelle Version:** `v0.8.0`

## Features

- **Multi-Session-Chat-Sidebar:** Mehrere getrennte Chat-Sitzungen parallel verwalten (`+ Neuer Chat`, umbenennen per Doppelklick oder Button, löschen, ein-/ausblenden über `Chats`).
- **Profil-Arbeitsbereiche (Dropdown im Header):** Schneller Wechsel zwischen `Standard`, `Coding` und `Recherche` – jeweils mit eigenem Gedächtnis (`memory.json`), eigenem `sessions/`-Ordner und eigenem System-Prompt.
- **Live-Systemdatum & -Uhrzeit:** Wird bei jeder Anfrage automatisch im Kontext mitgegeben.
- **Dynamischer `Senden` / `Stop`-Button:** Bricht laufende Streams sofort sauber ab, behält die bisherige Teilantwort mit `[abgebrochen]` bei und reduziert Wiederholungen über `repeat_penalty`.
- **Optionale Websuche (`Web`-Toggle):** Holt bei Bedarf kostenlos und ohne API-Key aktuelle Suchergebnisse (DuckDuckGo HTML) in den Kontext.
- **Persistentes Gedächtnis (`memory.json`):** Dauerhafte Fakten direkt im `Gedächtnis`-Fenster anlegen und verwalten.
- **CODE-STUDIO:** Integriertes Split-Screen-Codefenster mit Zeilennummern, Syntax-Highlighting (Pygments), Sprachauswahl, Copy/Paste und `Code`-Toggle in der Eingabeleiste.
- **Workspace (`workspace/`):** Lokale Text-, Code- und PDF-Dateien in den Kontext laden.
- **Playground-Sandbox (`playground/`):** Isolierter Arbeitsordner, in dem `nextyche` über Steuer-Tags (`[[MKDIR: ...]]`, `[[WRITE_FILE: ...]]`) Ordner und Dateien anlegen kann – wahlweise im `AUTO`- oder Bestätigungs-Modus (umschaltbar per Checkbox direkt im Playground-Fenster).
- **Aufgeräumte Toolbar:** `Chats` | `Gedächtnis` | `Dateien` | `Playground` | `Aktionen ▾` (`Chat kopieren`, `Verlauf löschen`). Beendet wird die App sauber über das normale Fenster-`X`.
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