# nextyche (v0.5.0)
Ein Projekt von **nextfield** | *AI. Tech. Insigths.*

Lokaler, autarker KI-Assistent auf Basis von Ollama mit zweistufigem Gedächtnis (`memory.json` & `history.json`), freigegebenem Dokumenten-Ordner (`workspace/`), PDF-Analyse und einem grafischen Split-Screen-HUD (`nextyche_hud.py`) inklusive integriertem Code-Studio.

## Features (v0.5.0)
- **Split-Screen-HUD (`nextyche_hud.py`):** Zweigeteilte Dark-Tech-Oberfläche mit Live-Streaming links und integriertem **CODE-STUDIO** (Zeilennummern, automatische Spracherkennung, VS-Code-inspiriertes Syntax-Highlighting via Pygments) rechts.
- **Bidirektionaler Code-Workflow:** Code-Blöcke aus Antworten landen automatisch im Code-Studio; eigener Code kann direkt aus dem Studio (`Mit Code senden`) an `nextyche` übergeben werden.
- **Ein-Klick-Steuerung:** `Erinnere dich` (Toggle-Merkmodus), `Gedächtnis` (Verwaltung & Löschfunktion), `Dateien` (klickbare Auswahl aus `workspace/`), `Chat kopieren`, `Code kopieren`, `Verlauf löschen` und `Beenden`.
- **Zweistufiges Gedächtnis:** Dauerhafte Fakten in `memory.json` (bleiben nach Neustart und Reset erhalten) sowie begrenzter Sitzungsverlauf in `history.json`.
- **Freigegebener Arbeitsordner (`workspace/`):** Sicheres Einlesen von PDF-Bedienungsanleitungen (`pypdf`), Code- und Textdateien.
- **Terminal-Client (`nextyche.py`):** Vollwertige CLI-Alternative mit identischer Datenbasis.

## Systemvoraussetzungen & Setup (Ubuntu / Debian)
1. Systempakete installieren:
   ```bash
   sudo apt update
   sudo apt install -y python3-requests python3-pypdf python3-tk python3-pil.imagetk python3-pygments