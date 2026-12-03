# nextyche (v0.3.0)
Ein Projekt von **nextfield** | *AI. Tech. Insigths.*

Lokaler, textbasierter KI-Assistent auf Basis von Ollama mit dauerhaftem Fakten- und Sitzungsgedächtnis sowie Zugriff auf einen freigegebenen Arbeitsordner (`workspace/`).

## Setup & Start
1. Abhängigkeiten installieren (Ubuntu/Debian):
   `sudo apt install python3-requests python3-pypdf`
2. Modell bauen:
   `ollama create nextyche -f Modelfile`
3. Client starten:
   `python3 nextyche.py`

## Befehle im Chat
- `/remember <Fakt>` – Speichert einen dauerhaften Fakt in `memory.json`
- `/memories` – Listet alle gespeicherten Fakten auf
- `/forget <Nr>` – Löscht einen gespeicherten Fakt anhand seiner Nummer
- `/files` – Listet alle Dateien im freigegebenen Ordner `workspace/` auf
- `/file <Datei> [Frage]` – Liest eine PDF- oder Textdatei aus `workspace/` ein und beantwortet direkt oder im weiteren Gespräch Fragen dazu
- `/reset` – Löscht den laufenden Sitzungsverlauf (`history.json`), behält aber `memory.json`
- `/exit` – Beendet den Client
