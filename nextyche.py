import json
import os
import requests

try:
    from pypdf import PdfReader
    HAS_PYPDF = True
except ImportError:
    HAS_PYPDF = False


def load_json(path, default):
    if not os.path.exists(path):
        return default
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except (json.JSONDecodeError, OSError):
        return default


def save_json(path, data):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def resolve_workspace_file(workspace_dir, filename):
    base = os.path.abspath(workspace_dir)
    target = os.path.abspath(os.path.join(base, filename))
    if not target.startswith(base + os.sep):
        return None
    return target


def read_workspace_file(filepath, max_chars):
    ext = os.path.splitext(filepath)[1].lower()
    text = ""

    if ext == ".pdf":
        if not HAS_PYPDF:
            raise RuntimeError("PDF-Unterstützung fehlt. Bitte 'sudo apt install python3-pypdf' ausführen.")
        reader = PdfReader(filepath)
        pages = []
        for i, page in enumerate(reader.pages, start=1):
            page_text = page.extract_text() or ""
            if page_text.strip():
                pages.append(f"--- Seite {i} ---\n{page_text}")
        text = "\n\n".join(pages)
    else:
        with open(filepath, "r", encoding="utf-8", errors="replace") as f:
            text = f.read()

    truncated = False
    if len(text) > max_chars:
        text = text[:max_chars]
        truncated = True

    return text, truncated


def build_payload_messages(memories, history, max_history):
    payload_msgs = []
    if memories:
        mem_block = "Dauerhafte Fakten und Erinnerungen über den Nutzer:\n" + "\n".join(
            f"- {m}" for m in memories
        )
        payload_msgs.append({"role": "system", "content": mem_block})
    payload_msgs.extend(history[-max_history:])
    return payload_msgs


def send_to_ollama(api_url, model, project_name, memories, history, max_hist):
    payload = {
        "model": model,
        "messages": build_payload_messages(memories, history, max_hist),
        "stream": True
    }

    print(f"{project_name} > ", end="", flush=True)
    full_reply = ""

    with requests.post(api_url, json=payload, stream=True, timeout=120) as resp:
        resp.raise_for_status()
        for line in resp.iter_lines():
            if not line:
                continue
            chunk = json.loads(line.decode("utf-8"))
            token = chunk.get("message", {}).get("content", "")
            print(token, end="", flush=True)
            full_reply += token
            if chunk.get("done"):
                break
    print("\n")
    return full_reply


def chat():
    cfg = load_json("config.json", {})
    project_name = cfg.get("project", "nextyche")
    version = cfg.get("version", "0.3.0")
    api_url = cfg.get("api_url", "http://localhost:11434/api/chat")
    model = cfg.get("model", "nextyche")
    mem_file = cfg.get("memory_file", "memory.json")
    hist_file = cfg.get("history_file", "history.json")
    workspace_dir = cfg.get("workspace_dir", "workspace")
    max_hist = cfg.get("max_history_messages", 30)
    max_file_chars = cfg.get("max_file_chars", 12000)

    os.makedirs(workspace_dir, exist_ok=True)
    memories = load_json(mem_file, [])
    history = load_json(hist_file, [])

    print(f"\n=== {project_name} v{version} (Modell: {model}) ===")
    print(f"Geladen: {len(memories)} Fakten | {len(history)} Verlauf-Nachrichten | Ordner: ./{workspace_dir}/")
    print("Befehle: /remember <Fakt> | /memories | /forget <Nr> | /files | /file <Datei> [Frage] | /reset | /exit\n")

    while True:
        try:
            user_input = input("Du > ").strip()
        except (KeyboardInterrupt, EOFError):
            print("\nBeendet.")
            break

        if not user_input:
            continue

        cmd = user_input.lower()

        if cmd == "/exit":
            break

        if cmd == "/reset":
            history.clear()
            save_json(hist_file, history)
            print("[Sitzungsverlauf gelöscht – dauerhafte Fakten bleiben erhalten]\n")
            continue

        if cmd.startswith("/remember "):
            fact = user_input[10:].strip()
            if fact:
                memories.append(fact)
                save_json(mem_file, memories)
                print(f"[Gespeichert (#{len(memories)}): {fact}]\n")
            continue

        if cmd == "/memories":
            if not memories:
                print("[Noch keine dauerhaften Fakten gespeichert]\n")
            else:
                print("\n--- Dauerhaftes Gedächtnis ---")
                for idx, m in enumerate(memories, start=1):
                    print(f"{idx}. {m}")
                print("------------------------------\n")
            continue

        if cmd.startswith("/forget "):
            arg = user_input[8:].strip()
            if arg.isdigit():
                idx = int(arg) - 1
                if 0 <= idx < len(memories):
                    removed = memories.pop(idx)
                    save_json(mem_file, memories)
                    print(f"[Gelöscht: {removed}]\n")
                else:
                    print("[Ungültige Nummer]\n")
            continue

        if cmd == "/files":
            entries = sorted(
                f for f in os.listdir(workspace_dir)
                if not f.startswith(".") and os.path.isfile(os.path.join(workspace_dir, f))
            )
            if not entries:
                print(f"[Keine Dateien im Ordner ./{workspace_dir}/ gefunden]\n")
            else:
                print(f"\n--- Freigegebener Ordner (./{workspace_dir}/) ---")
                for f in entries:
                    size_kb = os.path.getsize(os.path.join(workspace_dir, f)) / 1024
                    print(f"- {f} ({size_kb:.1f} KB)")
                print("----------------------------------------------\n")
            continue

        if cmd.startswith("/file "):
            rest = user_input[6:].strip()
            if not rest:
                print("[Verwendung: /file <Dateiname> [optionale Frage]]\n")
                continue

            parts = rest.split(" ", 1)
            filename = parts[0]
            question = parts[1].strip() if len(parts) > 1 else ""

            filepath = resolve_workspace_file(workspace_dir, filename)
            if not filepath or not os.path.isfile(filepath):
                print(f"[Datei '{filename}' nicht in ./{workspace_dir}/ gefunden]\n")
                continue

            try:
                content, truncated = read_workspace_file(filepath, max_file_chars)
            except Exception as e:
                print(f"[Fehler beim Lesen der Datei: {e}]\n")
                continue

            if not content.strip():
                print(f"[Datei '{filename}' enthält keinen lesbaren Text (evtl. reiner Bild-Scan)]\n")
                continue

            trunc_note = f" [Hinweis: Text auf {max_file_chars} Zeichen gekürzt]" if truncated else ""
            print(f"[Datei '{filename}' geladen ({len(content)} Zeichen){trunc_note}]")

            if question:
                prompt_text = (
                    f"Hier ist der Inhalt der Datei '{filename}' aus meinem freigegebenen Ordner:\n\n"
                    f"```\n{content}\n```\n\n"
                    f"Beantworte dazu folgende Frage präzise anhand der Datei: {question}"
                )
            else:
                prompt_text = (
                    f"Ich habe dir die Datei '{filename}' aus meinem freigegebenen Ordner in den Kontext geladen:\n\n"
                    f"```\n{content}\n```\n\n"
                    f"Bestätige kurz, worum es in der Datei geht, und warte auf meine Fragen dazu."
                )

            history.append({"role": "user", "content": prompt_text})
            save_json(hist_file, history)

            try:
                full_reply = send_to_ollama(api_url, model, project_name, memories, history, max_hist)
                history.append({"role": "assistant", "content": full_reply})
                save_json(hist_file, history)
            except requests.exceptions.ConnectionError:
                print("\n[Fehler] Ollama läuft nicht auf localhost:11434.\n")
                history.pop()
                save_json(hist_file, history)
            except Exception as e:
                print(f"\n[Fehler] {e}\n")
                history.pop()
                save_json(hist_file, history)
            continue

        history.append({"role": "user", "content": user_input})
        save_json(hist_file, history)

        try:
            full_reply = send_to_ollama(api_url, model, project_name, memories, history, max_hist)
            history.append({"role": "assistant", "content": full_reply})
            save_json(hist_file, history)
        except requests.exceptions.ConnectionError:
            print("\n[Fehler] Ollama läuft nicht auf localhost:11434.\n")
            history.pop()
            save_json(hist_file, history)
        except Exception as e:
            print(f"\n[Fehler] {e}\n")
            history.pop()
            save_json(hist_file, history)


if __name__ == "__main__":
    chat()
