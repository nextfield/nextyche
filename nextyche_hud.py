import json
import os
import threading
import tkinter as tk
from tkinter import scrolledtext
import requests

try:
    from pypdf import PdfReader
    HAS_PYPDF = True
except ImportError:
    HAS_PYPDF = False

try:
    from PIL import Image, ImageTk
    HAS_PIL = True
except ImportError:
    HAS_PIL = False


BASE_DIR = os.path.dirname(os.path.abspath(__file__))


def load_json(path, default):
    full_path = path if os.path.isabs(path) else os.path.join(BASE_DIR, path)
    if not os.path.exists(full_path):
        return default
    try:
        with open(full_path, "r", encoding="utf-8") as f:
            return json.load(f)
    except (json.JSONDecodeError, OSError):
        return default


def save_json(path, data):
    full_path = path if os.path.isabs(path) else os.path.join(BASE_DIR, path)
    with open(full_path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def resolve_workspace_file(workspace_dir, filename):
    base = os.path.abspath(workspace_dir if os.path.isabs(workspace_dir) else os.path.join(BASE_DIR, workspace_dir))
    target = os.path.abspath(os.path.join(base, filename))
    if not target.startswith(base + os.sep):
        return None
    return target


def read_workspace_file(filepath, max_chars):
    ext = os.path.splitext(filepath)[1].lower()
    if ext == ".pdf":
        if not HAS_PYPDF:
            raise RuntimeError("PDF-Unterstützung fehlt (sudo apt install python3-pypdf).")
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


class NextycheHUD:
    def __init__(self, root):
        self.root = root
        self.cfg = load_json("config.json", {})
        self.brand = self.cfg.get("brand", "nextfield")
        self.project = self.cfg.get("project", "nextyche")
        self.version = self.cfg.get("version", "0.4.0")
        self.logo_file = self.cfg.get("logo_file", "Logo_N.png")
        self.api_url = self.cfg.get("api_url", "http://localhost:11434/api/chat")
        self.model = self.cfg.get("model", "nextyche")
        self.mem_file = self.cfg.get("memory_file", "memory.json")
        self.hist_file = self.cfg.get("history_file", "history.json")
        self.workspace_dir = self.cfg.get("workspace_dir", "workspace")
        self.max_hist = self.cfg.get("max_history_messages", 30)
        self.max_file_chars = self.cfg.get("max_file_chars", 12000)

        self.workspace_abs = self.workspace_dir if os.path.isabs(self.workspace_dir) else os.path.join(BASE_DIR, self.workspace_dir)
        os.makedirs(self.workspace_abs, exist_ok=True)
        self.memories = load_json(self.mem_file, [])
        self.history = load_json(self.hist_file, [])

        self.remember_mode = False
        self.is_generating = False
        self.logo_img = None

        self.bg_main = "#0f141a"
        self.bg_panel = "#161d26"
        self.bg_input = "#1c2530"
        self.fg_text = "#e6edf3"
        self.fg_muted = "#8b949e"
        self.accent = "#00d4ff"
        self.accent_warn = "#f59e0b"
        self.danger = "#ef4444"

        self.root.title(f"{self.brand} | {self.project} v{self.version}")
        self.root.geometry("920x680")
        self.root.minsize(720, 520)
        self.root.configure(bg=self.bg_main)

        self._load_logo()
        self._build_ui()
        self._render_initial_history()

    def _load_logo(self):
        logo_path = self.logo_file if os.path.isabs(self.logo_file) else os.path.join(BASE_DIR, self.logo_file)
        if not os.path.exists(logo_path):
            return
        try:
            if HAS_PIL:
                img = Image.open(logo_path).convert("RGBA")
                target_h = 26
                ratio = target_h / img.height
                target_w = max(1, int(img.width * ratio))
                img = img.resize((target_w, target_h), Image.Resampling.LANCZOS)
                self.logo_img = ImageTk.PhotoImage(img)
                self.root.iconphoto(True, self.logo_img)
            else:
                raw = tk.PhotoImage(file=logo_path)
                factor = max(1, raw.height() // 26)
                self.logo_img = raw.subsample(factor, factor) if factor > 1 else raw
        except Exception:
            self.logo_img = None

    def _build_ui(self):
        header = tk.Frame(self.root, bg=self.bg_panel, padx=14, pady=10)
        header.pack(fill=tk.X)

        brand_frame = tk.Frame(header, bg=self.bg_panel)
        brand_frame.pack(side=tk.LEFT)

        if self.logo_img is not None:
            tk.Label(
                brand_frame,
                image=self.logo_img,
                bg=self.bg_panel,
            ).pack(side=tk.LEFT, padx=(0, 8))

        tk.Label(
            brand_frame,
            text=self.brand,
            font=("DejaVu Sans", 13, "bold"),
            fg=self.fg_text,
            bg=self.bg_panel,
        ).pack(side=tk.LEFT)

        tk.Label(
            brand_frame,
            text="  |  ",
            font=("DejaVu Sans", 12),
            fg=self.fg_muted,
            bg=self.bg_panel,
        ).pack(side=tk.LEFT)

        tk.Label(
            brand_frame,
            text=f"{self.project} v{self.version}",
            font=("DejaVu Sans Mono", 12, "bold"),
            fg=self.accent,
            bg=self.bg_panel,
        ).pack(side=tk.LEFT)

        self.status_label = tk.Label(
            header,
            text="",
            font=("DejaVu Sans", 9),
            fg=self.fg_muted,
            bg=self.bg_panel,
        )
        self.status_label.pack(side=tk.RIGHT)
        self._update_status()

        toolbar = tk.Frame(self.root, bg=self.bg_main, padx=14, pady=8)
        toolbar.pack(fill=tk.X)

        btn_style = {
            "font": ("DejaVu Sans", 10, "bold"),
            "relief": tk.FLAT,
            "padx": 12,
            "pady": 6,
            "cursor": "hand2",
            "bd": 0,
        }

        self.btn_remember = tk.Button(
            toolbar,
            text="Erinnere dich",
            bg=self.bg_panel,
            fg=self.fg_text,
            activebackground=self.accent_warn,
            activeforeground="#000000",
            command=self.toggle_remember_mode,
            **btn_style,
        )
        self.btn_remember.pack(side=tk.LEFT, padx=(0, 8))

        self.btn_memories = tk.Button(
            toolbar,
            text="Gedächtnis",
            bg=self.bg_panel,
            fg=self.fg_text,
            activebackground=self.accent,
            activeforeground="#000000",
            command=self.open_memories_window,
            **btn_style,
        )
        self.btn_memories.pack(side=tk.LEFT, padx=(0, 8))

        self.btn_files = tk.Button(
            toolbar,
            text="Dateien",
            bg=self.bg_panel,
            fg=self.fg_text,
            activebackground=self.accent,
            activeforeground="#000000",
            command=self.open_files_window,
            **btn_style,
        )
        self.btn_files.pack(side=tk.LEFT, padx=(0, 8))

        self.btn_reset = tk.Button(
            toolbar,
            text="Verlauf löschen",
            bg=self.bg_panel,
            fg=self.fg_text,
            activebackground="#334155",
            activeforeground=self.fg_text,
            command=self.reset_history,
            **btn_style,
        )
        self.btn_reset.pack(side=tk.LEFT, padx=(0, 8))

        self.btn_exit = tk.Button(
            toolbar,
            text="Beenden",
            bg="#2b1619",
            fg="#fca5a5",
            activebackground=self.danger,
            activeforeground="#ffffff",
            command=self.exit_app,
            **btn_style,
        )
        self.btn_exit.pack(side=tk.RIGHT)

        chat_frame = tk.Frame(self.root, bg=self.bg_main, padx=14, pady=4)
        chat_frame.pack(fill=tk.BOTH, expand=True)

        self.chat_box = scrolledtext.ScrolledText(
            chat_frame,
            wrap=tk.WORD,
            font=("DejaVu Sans", 11),
            bg=self.bg_panel,
            fg=self.fg_text,
            insertbackground=self.fg_text,
            relief=tk.FLAT,
            padx=12,
            pady=12,
            state=tk.DISABLED,
        )
        self.chat_box.pack(fill=tk.BOTH, expand=True)

        self.chat_box.tag_config("user_label", foreground="#38bdf8", font=("DejaVu Sans", 10, "bold"))
        self.chat_box.tag_config("ai_label", foreground="#34d399", font=("DejaVu Sans", 10, "bold"))
        self.chat_box.tag_config("sys_msg", foreground="#fbbf24", font=("DejaVu Sans", 10, "italic"))
        self.chat_box.tag_config("body", foreground=self.fg_text, font=("DejaVu Sans", 11))

        self.mode_banner = tk.Label(
            self.root,
            text="",
            font=("DejaVu Sans", 9, "bold"),
            fg=self.accent_warn,
            bg=self.bg_main,
            anchor="w",
            padx=16,
        )
        self.mode_banner.pack(fill=tk.X)

        input_frame = tk.Frame(self.root, bg=self.bg_main, padx=14, pady=12)
        input_frame.pack(fill=tk.X)

        self.input_entry = tk.Entry(
            input_frame,
            font=("DejaVu Sans", 11),
            bg=self.bg_input,
            fg=self.fg_text,
            insertbackground=self.fg_text,
            relief=tk.FLAT,
            bd=8,
        )
        self.input_entry.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 10))
        self.input_entry.bind("<Return>", self.on_send)
        self.input_entry.focus_set()

        self.btn_send = tk.Button(
            input_frame,
            text="Senden",
            font=("DejaVu Sans", 10, "bold"),
            bg=self.accent,
            fg="#000000",
            activebackground="#38bdf8",
            activeforeground="#000000",
            relief=tk.FLAT,
            padx=18,
            pady=8,
            cursor="hand2",
            command=self.on_send,
        )
        self.btn_send.pack(side=tk.RIGHT)

    def _update_status(self):
        self.status_label.config(
            text=f"Modell: {self.model}  |  Fakten: {len(self.memories)}  |  Verlauf: {len(self.history)}  |  Ordner: ./{self.workspace_dir}/"
        )

    def _append_text(self, text, tag="body"):
        self.chat_box.config(state=tk.NORMAL)
        self.chat_box.insert(tk.END, text, tag)
        self.chat_box.see(tk.END)
        self.chat_box.config(state=tk.DISABLED)

    def _render_initial_history(self):
        if not self.history:
            self._append_text(
                f"System: {self.brand} | {self.project} v{self.version} bereit. Nutze die Buttons oben oder schreibe direkt unten.\n\n",
                "sys_msg",
            )
            return
        for msg in self.history[-self.max_hist:]:
            role = msg.get("role")
            content = msg.get("content", "")
            if role == "user":
                self._append_text("Du:\n", "user_label")
                display_text = "[Dokument in den Kontext geladen]" if content.startswith("Ich habe dir die Datei '") else content
                self._append_text(f"{display_text}\n\n", "body")
            elif role == "assistant":
                self._append_text(f"{self.project}:\n", "ai_label")
                self._append_text(f"{content}\n\n", "body")

    def toggle_remember_mode(self):
        self.remember_mode = not self.remember_mode
        if self.remember_mode:
            self.btn_remember.config(bg=self.accent_warn, fg="#000000", text="Erinnere dich [AKTIV]")
            self.mode_banner.config(text="MERK-MODUS AKTIV: Gib den Fakt ein und drücke Enter (erneuter Klick bricht ab).")
        else:
            self.btn_remember.config(bg=self.bg_panel, fg=self.fg_text, text="Erinnere dich")
            self.mode_banner.config(text="")
        self.input_entry.focus_set()

    def open_memories_window(self):
        win = tk.Toplevel(self.root)
        win.title("Dauerhaftes Gedächtnis (memory.json)")
        win.geometry("620x420")
        win.configure(bg=self.bg_main)

        tk.Label(
            win,
            text="Gespeicherte Fakten (bleiben dauerhaft erhalten):",
            font=("DejaVu Sans", 10, "bold"),
            fg=self.accent,
            bg=self.bg_main,
            pady=10,
            padx=12,
            anchor="w",
        ).pack(fill=tk.X)

        listbox = tk.Listbox(
            win,
            font=("DejaVu Sans", 10),
            bg=self.bg_panel,
            fg=self.fg_text,
            selectbackground=self.accent,
            selectforeground="#000000",
            relief=tk.FLAT,
            bd=8,
        )
        listbox.pack(fill=tk.BOTH, expand=True, padx=12, pady=(0, 10))

        def refresh_list():
            listbox.delete(0, tk.END)
            if not self.memories:
                listbox.insert(tk.END, "(Noch keine dauerhaften Fakten gespeichert)")
            else:
                for idx, m in enumerate(self.memories, start=1):
                    listbox.insert(tk.END, f"{idx}. {m}")

        def delete_selected():
            sel = listbox.curselection()
            if not sel or not self.memories:
                return
            idx = sel[0]
            removed = self.memories.pop(idx)
            save_json(self.mem_file, self.memories)
            self._update_status()
            refresh_list()
            self._append_text(f"System: Fakt gelöscht -> {removed}\n\n", "sys_msg")

        refresh_list()

        btn_bar = tk.Frame(win, bg=self.bg_main, padx=12, pady=8)
        btn_bar.pack(fill=tk.X)

        tk.Button(
            btn_bar,
            text="Ausgewählten Fakt löschen",
            font=("DejaVu Sans", 9, "bold"),
            bg="#2b1619",
            fg="#fca5a5",
            relief=tk.FLAT,
            padx=10,
            pady=5,
            command=delete_selected,
        ).pack(side=tk.LEFT)

        tk.Button(
            btn_bar,
            text="Schließen",
            font=("DejaVu Sans", 9, "bold"),
            bg=self.bg_panel,
            fg=self.fg_text,
            relief=tk.FLAT,
            padx=12,
            pady=5,
            command=win.destroy,
        ).pack(side=tk.RIGHT)

    def open_files_window(self):
        if self.is_generating:
            return

        entries = sorted(
            f for f in os.listdir(self.workspace_abs)
            if not f.startswith(".") and os.path.isfile(os.path.join(self.workspace_abs, f))
        )

        win = tk.Toplevel(self.root)
        win.title(f"Arbeitsordner (./{self.workspace_dir}/)")
        win.geometry("560x380")
        win.configure(bg=self.bg_main)

        tk.Label(
            win,
            text=f"Dateien in ./{self.workspace_dir}/ (Doppelklick zum Laden in den Kontext):",
            font=("DejaVu Sans", 10, "bold"),
            fg=self.accent,
            bg=self.bg_main,
            pady=10,
            padx=12,
            anchor="w",
        ).pack(fill=tk.X)

        listbox = tk.Listbox(
            win,
            font=("DejaVu Sans", 10),
            bg=self.bg_panel,
            fg=self.fg_text,
            selectbackground=self.accent,
            selectforeground="#000000",
            relief=tk.FLAT,
            bd=8,
        )
        listbox.pack(fill=tk.BOTH, expand=True, padx=12, pady=(0, 10))

        if not entries:
            listbox.insert(tk.END, "(Keine Dateien im workspace-Ordner vorhanden)")
        else:
            for f in entries:
                size_kb = os.path.getsize(os.path.join(self.workspace_abs, f)) / 1024
                listbox.insert(tk.END, f"{f}   ({size_kb:.1f} KB)")

        def load_selected_file(_event=None):
            if not entries:
                return
            sel = listbox.curselection()
            if not sel:
                return
            filename = entries[sel[0]]
            win.destroy()
            self._process_workspace_file(filename)

        listbox.bind("<Double-Button-1>", load_selected_file)

        btn_bar = tk.Frame(win, bg=self.bg_main, padx=12, pady=8)
        btn_bar.pack(fill=tk.X)

        tk.Button(
            btn_bar,
            text="Datei in Kontext laden",
            font=("DejaVu Sans", 9, "bold"),
            bg=self.accent,
            fg="#000000",
            relief=tk.FLAT,
            padx=12,
            pady=5,
            command=load_selected_file,
        ).pack(side=tk.LEFT)

        tk.Button(
            btn_bar,
            text="Abbrechen",
            font=("DejaVu Sans", 9, "bold"),
            bg=self.bg_panel,
            fg=self.fg_text,
            relief=tk.FLAT,
            padx=12,
            pady=5,
            command=win.destroy,
        ).pack(side=tk.RIGHT)

    def _process_workspace_file(self, filename):
        filepath = resolve_workspace_file(self.workspace_dir, filename)
        if not filepath or not os.path.isfile(filepath):
            self._append_text(f"System: Datei '{filename}' nicht gefunden.\n\n", "sys_msg")
            return

        try:
            content, truncated = read_workspace_file(filepath, self.max_file_chars)
        except Exception as e:
            self._append_text(f"System: Fehler beim Lesen von '{filename}': {e}\n\n", "sys_msg")
            return

        if not content.strip():
            self._append_text(f"System: '{filename}' enthält keinen lesbaren Text.\n\n", "sys_msg")
            return

        trunc_note = f" (gekürzt auf {self.max_file_chars} Zeichen)" if truncated else ""
        self._append_text(f"System: Datei '{filename}' geladen ({len(content)} Zeichen{trunc_note}).\n\n", "sys_msg")

        prompt_text = (
            f"Ich habe dir die Datei '{filename}' aus meinem freigegebenen Ordner in den Kontext geladen:\n\n"
            f"```\n{content}\n```\n\n"
            f"Bestätige kurz, worum es in der Datei geht, und warte auf meine Fragen dazu."
        )
        self._send_prompt(prompt_text, show_in_chat=False)

    def reset_history(self):
        if self.is_generating:
            return
        self.history.clear()
        save_json(self.hist_file, self.history)
        self._update_status()
        self.chat_box.config(state=tk.NORMAL)
        self.chat_box.delete("1.0", tk.END)
        self.chat_box.config(state=tk.DISABLED)
        self._append_text("System: Sitzungsverlauf gelöscht (dauerhafte Fakten bleiben erhalten).\n\n", "sys_msg")

    def exit_app(self):
        save_json(self.mem_file, self.memories)
        save_json(self.hist_file, self.history)
        self.root.destroy()

    def on_send(self, _event=None):
        text = self.input_entry.get().strip()
        if not text:
            return
        self.input_entry.delete(0, tk.END)

        if self.remember_mode:
            self.memories.append(text)
            save_json(self.mem_file, self.memories)
            self._update_status()
            self._append_text(f"System: Gespeichert (#{len(self.memories)}) -> {text}\n\n", "sys_msg")
            self.toggle_remember_mode()
            return

        if self.is_generating:
            return

        self._send_prompt(text, show_in_chat=True)

    def _build_payload_messages(self):
        payload_msgs = []
        if self.memories:
            mem_block = "Dauerhafte Fakten und Erinnerungen über den Nutzer:\n" + "\n".join(
                f"- {m}" for m in self.memories
            )
            payload_msgs.append({"role": "system", "content": mem_block})
        payload_msgs.extend(self.history[-self.max_hist:])
        return payload_msgs

    def _send_prompt(self, prompt_text, show_in_chat=True):
        self.is_generating = True
        self.btn_send.config(state=tk.DISABLED)

        if show_in_chat:
            self._append_text("Du:\n", "user_label")
            self._append_text(f"{prompt_text}\n\n", "body")

        self.history.append({"role": "user", "content": prompt_text})
        save_json(self.hist_file, self.history)
        self._update_status()

        self._append_text(f"{self.project}:\n", "ai_label")

        thread = threading.Thread(target=self._stream_response, daemon=True)
        thread.start()

    def _stream_response(self):
        payload = {
            "model": self.model,
            "messages": self._build_payload_messages(),
            "stream": True,
        }
        full_reply = ""
        try:
            with requests.post(self.api_url, json=payload, stream=True, timeout=120) as resp:
                resp.raise_for_status()
                for line in resp.iter_lines():
                    if not line:
                        continue
                    chunk = json.loads(line.decode("utf-8"))
                    token = chunk.get("message", {}).get("content", "")
                    full_reply += token
                    self.root.after(0, self._append_text, token, "body")
                    if chunk.get("done"):
                        break

            self.history.append({"role": "assistant", "content": full_reply})
            save_json(self.hist_file, self.history)
            self.root.after(0, self._finish_generation, True)

        except requests.exceptions.ConnectionError:
            self.history.pop()
            save_json(self.hist_file, self.history)
            self.root.after(0, self._append_text, "\n[Fehler: Ollama läuft nicht auf localhost:11434]", "sys_msg")
            self.root.after(0, self._finish_generation, False)
        except Exception as e:
            self.history.pop()
            save_json(self.hist_file, self.history)
            self.root.after(0, self._append_text, f"\n[Fehler: {e}]", "sys_msg")
            self.root.after(0, self._finish_generation, False)

    def _finish_generation(self, _success):
        self._append_text("\n\n", "body")
        self.is_generating = False
        self.btn_send.config(state=tk.NORMAL)
        self._update_status()
        self.input_entry.focus_set()


if __name__ == "__main__":
    root = tk.Tk()
    app = NextycheHUD(root)
    root.protocol("WM_DELETE_WINDOW", app.exit_app)
    root.mainloop()
