# nextyche (v0.2.0)
Ein Projekt von **nextfield** | *AI. Tech. Insigths.*

Lokaler, textbasierter KI-Assistent auf Basis von Ollama mit dauerhaftem Fakten- und Sitzungsgedächtnis.

## Setup & Start
1. Modell bauen:
   `ollama create nextyche -f Modelfile`
2. Client starten:
   `python3 nextyche.py`

## Befehle im Chat
- `/remember <Fakt>` – Speichert einen dauerhaften Fakt in `memory.json`
- `/memories` – Listet alle gespeicherten Fakten auf
- `/forget <Nr>` – Löscht einen gespeicherten Fakt anhand seiner Nummer
- `/reset` – Löscht den laufenden Sitzungsverlauf (`history.json`), behält aber `memory.json`
- `/exit` – Beendet den Client
