# nextyche v0.8.2

**nextfield | AI. Tech. Insigths.**

`nextyche` ist ein schlankes, lokales Desktop-HUD auf Python-/Tkinter-Basis für **Ollama**. Es bündelt mehrere Chat-Profile, dauerhaftes Gedächtnis, Datei-/PDF-Kontext, eine optionale Websuche, ein integriertes Code-Studio und eine sichere Sandbox (`playground/`) in einer einzigen lokalen Oberfläche – ohne Cloud-Zwang und ohne Abos.

---

## Features (v0.8.2)

- **3-Spalten-HUD:** Einklappbare Chat-Sidebar links, aktiver Chatverlauf in der Mitte und **CODE-STUDIO** rechts.
- **Profile mit getrennten Daten:** Vordefinierte Profile (`Standard`, `Coding`, `Recherche`) mit jeweils eigenem System-Prompt, eigenen Chat-Sitzungen und eigenem Gedächtnis.
- **Profilübergreifende Live-Suche:** Durchsucht Titel und Nachrichten über alle Profile hinweg direkt in der Sidebar.
- **Automatische Chat-Titel:** Vergibt nach dem ersten Nachrichtenaustausch automatisch einen kurzen deutschen Titel (manuelles Umbenennen per Doppelklick bleibt jederzeit möglich).
- **Dauerhaftes Gedächtnis (`Gedächtnis`):** Pflegbare Fakten pro Profil, die bei jeder Anfrage in den Kontext einfließen.
- **Arbeitsordner (`Dateien`):** Lädt Text-, Code- und PDF-Dateien aus `./workspace/` direkt in den Kontext (und Code-Dateien ins Code-Studio).
- **Playground-Sandbox (`Playground`):** Im Profil `Coding` kann `nextyche` über Steuer-Tags Ordner und Dateien sicher innerhalb von `./playground/` anlegen – wahlweise im **Bestätigen**-Modus (*Änderungen anwenden*) oder im **AUTO**-Modus.
- **CODE-STUDIO:** Automatische Code-Extraktion aus Antworten, Zeilennummern, optionales Syntax-Highlighting via Pygments, Sprachauswahl, Einfügen/Kopieren/Leeren.
- **Websuche- & Code-Toggle:** Optionale DuckDuckGo-Websuche ohne API-Key (`Web`) und direkte Übergabe des Inhalts aus dem Code-Studio (`Code`) an den Prompt.
- **Stop-Funktion & Live-Datum:** Laufende Antworten lassen sich jederzeit abbrechen; das aktuelle Systemdatum und die Uhrzeit werden automatisch mitgegeben.

---

## Voraussetzungen

- Python 3 (mit `tkinter`)
- Laufendes lokales **Ollama** unter `http://localhost:11434` mit passendem Modell (Standard in `config.json`: `nextyche`)
- Python-Paket: `requests`
- Optional:
  - `pypdf` (für PDF-Dateien aus `./workspace/`)
  - `Pillow` / `python3-pil.imagetk` (für skalierte Darstellung von `Logo_N.png`)
  - `pygments` (für Syntax-Highlighting im Code-Studio)

---

## Konfiguration (`config.json`)

Die wichtigsten Parameter:

| Schlüssel | Beschreibung | Standard |
| --- | --- | --- |
| `brand` | Markenname im Header/Fenstertitel | `nextfield` |
| `project` | Projektname | `nextyche` |
| `version` | Angezeigte Versionsnummer | `0.8.2` |
| `logo_file` | Dateiname des Logos im Projektordner | `Logo_N.png` |
| `api_url` | Ollama-Chat-Endpoint | `http://localhost:11434/api/chat` |
| `model` | Verwendetes Ollama-Modell | `nextyche` |
| `playground_auto_apply` | `true` = Playground-Änderungen direkt ausführen | `false` |
| `max_history_messages` | Anzahl der Nachrichten im Kontext | `30` |
| `max_file_chars` | Zeichenlimit beim Laden aus `./workspace/` | `12000` |

---

## Start

Direkt im Projektordner:

```bash
python3 nextyche_hud.py
```

### Desktop-Verknüpfung (Linux, `nextyche.desktop`)

```ini
[Desktop Entry]
Type=Application
Name=nextyche v0.8.2
Comment=nextfield | nextyche Lokaler KI-Assistent (Ollama HUD)
Exec=python3 "/home/manuel/_nextfield-Projekte/nextfield - nextyche/nextyche_hud.py"
Path=/home/manuel/_nextfield-Projekte/nextfield - nextyche
Icon=/home/manuel/_nextfield-Projekte/nextfield - nextyche/Logo_N.png
Terminal=false
Categories=Utility;Development;
StartupNotify=false
```

Ausführbar machen:

```bash
chmod +x nextyche.desktop
```

---

## Ordnerstruktur & Datenschutz

Lokale Daten werden automatisch angelegt und sollten über `.gitignore` **nicht** auf GitHub hochgeladen werden:

- `sessions/` & `profiles/` – Chat-Sitzungen und profilspezifische Daten
- `memory.json` & `history.json` – Dauerhaftes Gedächtnis & Verlauf des Standardprofils
- `workspace/` – Eigene Dateien/PDFs für den Kontext
- `playground/` – Sandbox-Ordner für von `nextyche` erzeugte Dateien