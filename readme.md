# nextyche (v0.6.1)
Ein Projekt von **nextfield** | *AI. Tech. Insigths.*

Lokaler, autarker KI-Assistent auf Basis von Ollama mit zweistufigem Gedächtnis (`memory.json` & `history.json`), freigegebenem Dokumenten-Ordner (`workspace/`), isolierter Entwicklungs-Sandbox (`playground/`) und einem grafischen Split-Screen-HUD (`nextyche_hud.py`) inklusive integriertem Code-Studio.

## Features (v0.6.1)
- **Autonome Playground-Sandbox (`playground/`):** `nextyche` kann auf Anweisung eigenständig Projektordner anlegen sowie vollständige Quellcode-Dateien erstellen und bearbeiten (durch `os.path.realpath()` gegen Path-Traversal abgesichert).
- **Sicherheits-Modi & Explorer:** Umschalter zwischen `PG: AUTO` (sofortige Ausführung) und `PG: BESTÄTIGEN` (Freigabe über `Änderungen anwenden`), eigener `Playground`-Browser mit direkter Vorschau im Code-Studio (`Im CODE-STUDIO öffnen`), direktem Öffnen im System-Dateimanager (`Im Dateimanager öffnen` für Linux/Windows/macOS) sowie Kontext-Übergabe (`Struktur an KI senden`).
- **Split-Screen-HUD (`nextyche_hud.py`):** Zweigeteilte Dark-Tech-Oberfläche mit Live-Streaming links und integriertem **CODE-STUDIO** (Zeilennummern, automatische Spracherkennung, VS-Code-inspiriertes Syntax-Highlighting via Pygments) rechts.
- **Bidirektionaler Code-Workflow:** Code-Blöcke aus Antworten und neu generierte Playground-Dateien landen automatisch im Code-Studio; eigener Code kann direkt aus dem Studio (`Mit Code senden`) an `nextyche` übergeben werden.
- **Ein-Klick-Steuerung:** `Erinnere dich` (Toggle-Merkmodus), `Gedächtnis`, `Dateien` (klickbare Auswahl aus `workspace/`), `Playground`, `Chat kopieren`, `Code kopieren`, `Verlauf löschen` und `Beenden`.
- **Zweistufiges Gedächtnis:** Dauerhafte Fakten in `memory.json` (bleiben nach Neustart und Reset erhalten) sowie begrenzter Sitzungsverlauf in `history.json`.
- **Freigegebener Arbeitsordner (`workspace/`):** Sicheres Einlesen von PDF-Bedienungsanleitungen (`pypdf`), Code- und Textdateien.
- **Terminal-Client (`nextyche.py`):** Vollwertige CLI-Alternative mit identischer Datenbasis.

## Systemvoraussetzungen & Setup (Ubuntu / Debian)
1. Systempakete installieren:
   ```bash
   sudo apt update
   sudo apt install -y python3-requests python3-pypdf python3-tk python3-pil.imagetk python3-pygments