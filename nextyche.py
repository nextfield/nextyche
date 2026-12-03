import json
import os
import requests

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

def build_payload_messages(memories, history, max_history):
    payload_msgs = []
    if memories:
        mem_block = "Dauerhafte Fakten und Erinnerungen über den Nutzer:\n" + "\n".join(
            f"- {m}" for m in memories
        )
        payload_msgs.append({"role": "system", "content": mem_block})
    payload_msgs.extend(history[-max_history:])
    return payload_msgs

def chat():
    cfg = load_json("config.json", {})
    api_url = cfg.get("api_url", "http://localhost:11434/api/chat")
    model = cfg.get("model", "nextyche")
    mem_file = cfg.get("memory_file", "memory.json")
    hist_file = cfg.get("history_file", "history.json")
    max_hist = cfg.get("max_history_messages", 30)

    memories = load_json(mem_file, [])
    history = load_json(hist_file, [])

    print(f"\n=== {cfg.get('project', 'nextyche')} v{cfg.get('version', '0.2.0')} (Modell: {model}) ===")
    print(f"Geladen: {len(memories)} dauerhafte Fakten | {len(history)} Verlauf-Nachrichten")
    print("Befehle: /remember <Fakt> | /memories | /forget <Nr> | /reset | /exit\n")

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

        history.append({"role": "user", "content": user_input})
        save_json(hist_file, history)

        payload = {
            "model": model,
            "messages": build_payload_messages(memories, history, max_hist),
            "stream": True
        }

        print(f"{cfg.get('project', 'nextyche')} > ", end="", flush=True)
        full_reply = ""

        try:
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
