import json
import sys
import requests

def load_config(path="config.json"):
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)

def chat():
    cfg = load_config()
    api_url = cfg["api_url"]
    model = cfg["model"]
    messages = []

    print(f"\n=== {cfg['project']} v{cfg['version']} (Modell: {model}) ===")
    print("Befehle: '/reset' (Verlauf löschen), '/exit' (Beenden)\n")

    while True:
        try:
            user_input = input("Du > ").strip()
        except (KeyboardInterrupt, EOFError):
            print("\nBeendet.")
            break

        if not user_input:
            continue
        if user_input.lower() == "/exit":
            break
        if user_input.lower() == "/reset":
            messages.clear()
            print("[Kontext zurückgesetzt]\n")
            continue

        messages.append({"role": "user", "content": user_input})

        payload = {
            "model": model,
            "messages": messages,
            "stream": True
        }

        print(f"{cfg['project']} > ", end="", flush=True)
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
            messages.append({"role": "assistant", "content": full_reply})

        except requests.exceptions.ConnectionError:
            print("\n[Fehler] Ollama läuft nicht auf localhost:11434.\n")
            messages.pop()
        except Exception as e:
            print(f"\n[Fehler] {e}\n")
            messages.pop()

if __name__ == "__main__":
    chat()