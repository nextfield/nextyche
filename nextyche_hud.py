import datetime
import json
import os
import platform
import re
import subprocess
import threading
import tkinter as tk
from tkinter import scrolledtext, simpledialog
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

try:
    from pygments import lex
    from pygments.lexers import get_lexer_by_name, guess_lexer, TextLexer
    from pygments.token import Token
    HAS_PYGMENTS = True
except ImportError:
    HAS_PYGMENTS = False


BASE_DIR = os.path.dirname(os.path.abspath(__file__))

PLAYGROUND_SYSTEM_PROMPT = (
    'Du hast Zugriff auf einen sicheren Sandbox-Arbeitsordner namens "playground/". '
    "Wenn der Nutzer dich bittet, Ordner anzulegen, Dateien zu erstellen oder Code/Dateien in einem Projekt anzupassen, "
    "nutze ausschließlich relative Pfade (ohne führenden Slash und ohne ..) mit folgenden exakten Steuer-Tags:\n"
    "1. Ordner anlegen:\n"
    "[[MKDIR: projektname/unterordner]]\n"
    "2. Datei erstellen oder überschreiben:\n"
    "[[WRITE_FILE: projektname/dateiname.py]]\n"
    "```python\n"
    "# vollständiger Dateiinhalt\n"
    "```\n"
    "[[END_FILE]]\n"
    "Regeln: Gib innerhalb von [[WRITE_FILE: ...]] und [[END_FILE]] immer den vollständigen, lauffähigen Dateiinhalt aus "
    '(keine Platzhalter wie "... restlicher Code ..."). Nutze diese Tags nur, wenn Dateien oder Ordner tatsächlich '
    "erstellt oder geändert werden sollen."
)


def now_iso():
    return datetime.datetime.now().isoformat(timespec="seconds")


def new_session_id():
    return datetime.datetime.now().strftime("session_%Y%m%d_%H%M%S_%f")


def make_auto_title(text, max_len=34):
    clean = " ".join(text.strip().split())
    if not clean:
        return "Neuer Chat"
    if len(clean) <= max_len:
        return clean
    return clean[: max_len - 1].rstrip() + "…"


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


def resolve_safe_subpath(root_dir_abs, rel_path):
    clean_rel = rel_path.strip().lstrip("/\\")
    if not clean_rel:
        return None
    base = os.path.realpath(root_dir_abs)
    target = os.path.realpath(os.path.join(base, clean_rel))
    if target == base or not target.startswith(base + os.sep):
        return None
    return target


def open_in_file_manager(target_path):
    abs_target = os.path.abspath(target_path)
    system_name = platform.system()
    if system_name == "Windows":
        if os.path.isfile(abs_target):
            subprocess.Popen(["explorer", "/select,", abs_target])
        else:
            os.startfile(abs_target)
    elif system_name == "Darwin":
        if os.path.isfile(abs_target):
            subprocess.Popen(["open", "-R", abs_target])
        else:
            subprocess.Popen(["open", abs_target])
    else:
        folder = abs_target if os.path.isdir(abs_target) else os.path.dirname(abs_target)
        subprocess.Popen(["xdg-open", folder])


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


def extract_code_blocks(markdown_text):
    pattern = re.compile(r"```([a-zA-Z0-9_+-]*)\n(.*?)```", re.DOTALL)
    matches = pattern.findall(markdown_text)
    if not matches:
        return "", ""
    lang = next((m[0].strip() for m in matches if m[0].strip()), "")
    if len(matches) == 1:
        return lang, matches[0][1].rstrip()
    parts = []
    for idx, (m_lang, m_code) in enumerate(matches, start=1):
        header = f"# --- Block {idx}" + (f" ({m_lang})" if m_lang else "") + " ---"
        parts.append(f"{header}\n{m_code.rstrip()}")
    return lang, "\n\n".join(parts)


def strip_markdown_fences(raw_block):
    text = raw_block.strip()
    m = re.match(r"^```[a-zA-Z0-9_+-]*\r?\n(.*?)\r?\n```$", text, re.DOTALL)
    if m:
        return m.group(1)
    if text.startswith("```") and text.endswith("```"):
        lines = text.splitlines()
        if len(lines) >= 2:
            return "\n".join(lines[1:-1])
    return text


def parse_playground_actions(reply_text):
    mkdirs = []
    for m in re.finditer(r"\[\[MKDIR:\s*(.+?)\s*\]\]", reply_text):
        p = m.group(1).strip()
        if p and p not in mkdirs:
            mkdirs.append(p)

    files = []
    for m in re.finditer(r"\[\[WRITE_FILE:\s*(.+?)\s*\]\]\r?\n(.*?)\r?\n\[\[END_FILE\]\]", reply_text, re.DOTALL):
        rel_path = m.group(1).strip()
        content = strip_markdown_fences(m.group(2))
        if rel_path:
            files.append((rel_path, content))

    return {"mkdirs": mkdirs, "files": files}


class NextycheHUD:
    def __init__(self, root):
        self.root = root
        self.cfg = load_json("config.json", {})
        self.brand = self.cfg.get("brand", "nextfield")
        self.project = self.cfg.get("project", "nextyche")
        self.version = self.cfg.get("version", "0.7.0")
        self.logo_file = self.cfg.get("logo_file", "Logo_N.png")
        self.api_url = self.cfg.get("api_url", "http://localhost:11434/api/chat")
        self.model = self.cfg.get("model", "nextyche")
        self.mem_file = self.cfg.get("memory_file", "memory.json")
        self.hist_file = self.cfg.get("history_file", "history.json")
        self.sessions_dir = self.cfg.get("sessions_dir", "sessions")
        self.workspace_dir = self.cfg.get("workspace_dir", "workspace")
        self.playground_dir = self.cfg.get("playground_dir", "playground")
        self.playground_auto = bool(self.cfg.get("playground_auto_apply", True))
        self.max_hist = self.cfg.get("max_history_messages", 30)
        self.max_file_chars = self.cfg.get("max_file_chars", 12000)

        self.workspace_abs = self.workspace_dir if os.path.isabs(self.workspace_dir) else os.path.join(BASE_DIR, self.workspace_dir)
        self.playground_abs = self.playground_dir if os.path.isabs(self.playground_dir) else os.path.join(BASE_DIR, self.playground_dir)
        self.sessions_abs = self.sessions_dir if os.path.isabs(self.sessions_dir) else os.path.join(BASE_DIR, self.sessions_dir)
        os.makedirs(self.workspace_abs, exist_ok=True)
        os.makedirs(self.playground_abs, exist_ok=True)
        os.makedirs(self.sessions_abs, exist_ok=True)

        self.memories = load_json(self.mem_file, [])
        self.sessions = []
        self.current_session = None
        self.history = []
        self.sidebar_visible = True

        self.remember_mode = False
        self.is_generating = False
        self.logo_img = None
        self.pending_actions = None

        self.bg_main = "#0f141a"
        self.bg_panel = "#161d26"
        self.bg_sidebar = "#111720"
        self.bg_code = "#0b0f14"
        self.bg_gutter = "#111720"
        self.bg_input = "#1c2530"
        self.fg_text = "#e6edf3"
        self.fg_muted = "#8b949e"
        self.accent = "#00d4ff"
        self.accent_warn = "#f59e0b"
        self.accent_green = "#10b981"
        self.accent_purple = "#a855f7"
        self.danger = "#ef4444"

        self.root.title(f"{self.brand} | {self.project} v{self.version}")
        self.root.geometry("1480x820")
        self.root.minsize(1050, 620)
        self.root.configure(bg=self.bg_main)

        self._load_sessions_from_disk()
        self._load_logo()
        self._build_ui()
        self._refresh_session_list()
        self._render_current_session()

    def _session_path(self, session_id):
        return os.path.join(self.sessions_abs, f"{session_id}.json")

    def _load_sessions_from_disk(self):
        loaded = []
        for fname in os.listdir(self.sessions_abs):
            if not fname.endswith(".json"):
                continue
            fpath = os.path.join(self.sessions_abs, fname)
            data = load_json(fpath, None)
            if isinstance(data, dict) and data.get("id"):
                loaded.append(data)

        if not loaded:
            legacy_hist = load_json(self.hist_file, [])
            sid = new_session_id()
            title = "Importierter Chat" if legacy_hist else "Neuer Chat"
            if legacy_hist:
                first_user = next((m.get("content", "") for m in legacy_hist if m.get("role") == "user"), "")
                if first_user and not first_user.startswith("Ich habe dir die Datei '"):
                    title = make_auto_title(first_user)
            session = {
                "id": sid,
                "title": title,
                "created_at": now_iso(),
                "updated_at": now_iso(),
                "messages": legacy_hist if isinstance(legacy_hist, list) else [],
            }
            save_json(self._session_path(sid), session)
            loaded.append(session)

        loaded.sort(key=lambda s: s.get("updated_at", ""), reverse=True)
        self.sessions = loaded
        self.current_session = self.sessions[0]
        self.history = self.current_session.setdefault("messages", [])

    def _save_current_session(self):
        if not self.current_session:
            return
        self.current_session["updated_at"] = now_iso()
        self.current_session["messages"] = self.history
        save_json(self._session_path(self.current_session["id"]), self.current_session)
        # Parallel kompatibel halten für die CLI (nextyche.py)
        save_json(self.hist_file, self.history)
        self.sessions.sort(key=lambda s: s.get("updated_at", ""), reverse=True)

    def _refresh_session_list(self):
        if not hasattr(self, "session_listbox"):
            return
        self.session_listbox.delete(0, tk.END)
        active_idx = 0
        for idx, sess in enumerate(self.sessions):
            title = sess.get("title", "Neuer Chat")
            count = len(sess.get("messages", []))
            self.session_listbox.insert(tk.END, f" {title}  ({count})")
            if self.current_session and sess["id"] == self.current_session["id"]:
                active_idx = idx
        if self.sessions:
            self.session_listbox.selection_clear(0, tk.END)
            self.session_listbox.selection_set(active_idx)
            self.session_listbox.activate(active_idx)

    def create_new_session(self):
        if self.is_generating:
            return
        sid = new_session_id()
        session = {
            "id": sid,
            "title": "Neuer Chat",
            "created_at": now_iso(),
            "updated_at": now_iso(),
            "messages": [],
        }
        self.sessions.insert(0, session)
        self.current_session = session
        self.history = session["messages"]
        self._save_current_session()
        self._refresh_session_list()
        self._render_current_session()
        self._update_status()
        self.input_entry.focus_set()

    def on_select_session(self, _event=None):
        if self.is_generating:
            self._refresh_session_list()
            return
        sel = self.session_listbox.curselection()
        if not sel:
            return
        idx = sel[0]
        if idx >= len(self.sessions):
            return
        chosen = self.sessions[idx]
        if self.current_session and chosen["id"] == self.current_session["id"]:
            return
        self.current_session = chosen
        self.history = chosen.setdefault("messages", [])
        self.pending_actions = None
        self.btn_apply_pg.pack_forget()
        self._render_current_session()
        self._update_status()

    def rename_selected_session(self, _event=None):
        if not self.current_session:
            return
        old_title = self.current_session.get("title", "Neuer Chat")
        new_title = simpledialog.askstring(
            "Chat umbenennen",
            "Neuer Name für diese Sitzung:",
            initialvalue=old_title,
            parent=self.root,
        )
        if new_title is None:
            return
        new_title = new_title.strip()
        if not new_title:
            return
        self.current_session["title"] = new_title
        self._save_current_session()
        self._refresh_session_list()
        self._update_status()

    def delete_selected_session(self):
        if self.is_generating or not self.current_session:
            return
        sid = self.current_session["id"]
        fpath = self._session_path(sid)
        if os.path.exists(fpath):
            try:
                os.remove(fpath)
            except OSError:
                pass
        self.sessions = [s for s in self.sessions if s["id"] != sid]
        if not self.sessions:
            self.create_new_session()
            return
        self.current_session = self.sessions[0]
        self.history = self.current_session.setdefault("messages", [])
        self._save_current_session()
        self._refresh_session_list()
        self._render_current_session()
        self._update_status()

    def toggle_sidebar(self):
        if self.sidebar_visible:
            self.paned.forget(self.sidebar_pane)
            self.sidebar_visible = False
            self.btn_toggle_sidebar.config(bg=self.bg_panel, fg=self.fg_text)
        else:
            self.paned.add(self.sidebar_pane, before=self.chat_pane, minsize=180, width=230)
            self.sidebar_visible = True
            self.btn_toggle_sidebar.config(bg="#1e293b", fg=self.accent)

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
            tk.Label(brand_frame, image=self.logo_img, bg=self.bg_panel).pack(side=tk.LEFT, padx=(0, 8))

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

        toolbar = tk.Frame(self.root, bg=self.bg_main, padx=14, pady=8)
        toolbar.pack(fill=tk.X)

        btn_style = {
            "font": ("DejaVu Sans", 9, "bold"),
            "relief": tk.FLAT,
            "padx": 10,
            "pady": 6,
            "cursor": "hand2",
            "bd": 0,
        }

        self.btn_toggle_sidebar = tk.Button(
            toolbar,
            text="Chats",
            bg="#1e293b",
            fg=self.accent,
            activebackground=self.accent,
            activeforeground="#000000",
            command=self.toggle_sidebar,
            **btn_style,
        )
        self.btn_toggle_sidebar.pack(side=tk.LEFT, padx=(0, 6))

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
        self.btn_remember.pack(side=tk.LEFT, padx=(0, 6))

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
        self.btn_memories.pack(side=tk.LEFT, padx=(0, 6))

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
        self.btn_files.pack(side=tk.LEFT, padx=(0, 6))

        self.btn_playground = tk.Button(
            toolbar,
            text="Playground",
            bg=self.bg_panel,
            fg=self.accent_purple,
            activebackground=self.accent_purple,
            activeforeground="#ffffff",
            command=self.open_playground_window,
            **btn_style,
        )
        self.btn_playground.pack(side=tk.LEFT, padx=(0, 6))

        self.btn_pg_mode = tk.Button(
            toolbar,
            text="",
            command=self.toggle_playground_mode,
            **btn_style,
        )
        self.btn_pg_mode.pack(side=tk.LEFT, padx=(0, 6))
        self._refresh_pg_mode_button()

        self.btn_apply_pg = tk.Button(
            toolbar,
            text="Änderungen anwenden",
            bg=self.accent_green,
            fg="#000000",
            activebackground="#34d399",
            activeforeground="#000000",
            command=self.apply_pending_playground_actions,
            **btn_style,
        )

        self.btn_copy_chat = tk.Button(
            toolbar,
            text="Chat kopieren",
            bg=self.bg_panel,
            fg=self.fg_text,
            activebackground=self.accent_green,
            activeforeground="#000000",
            command=self.copy_all_chat,
            **btn_style,
        )
        self.btn_copy_chat.pack(side=tk.LEFT, padx=(0, 6))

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
        self.btn_reset.pack(side=tk.LEFT, padx=(0, 6))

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

        self.paned = tk.PanedWindow(
            self.root,
            orient=tk.HORIZONTAL,
            bg="#24303e",
            sashwidth=5,
            sashrelief=tk.FLAT,
            bd=0,
        )
        self.paned.pack(fill=tk.BOTH, expand=True, padx=14, pady=(2, 4))

        # --- Linke Spalte: Chat-Sidebar ---
        self.sidebar_pane = tk.Frame(self.paned, bg=self.bg_sidebar)
        self.paned.add(self.sidebar_pane, minsize=180, width=230)

        sb_header = tk.Frame(self.sidebar_pane, bg="#121821", padx=8, pady=6)
        sb_header.pack(fill=tk.X)

        tk.Label(
            sb_header,
            text="CHATS",
            font=("DejaVu Sans Mono", 9, "bold"),
            fg=self.accent,
            bg="#121821",
        ).pack(side=tk.LEFT)

        tk.Button(
            self.sidebar_pane,
            text="+ Neuer Chat",
            font=("DejaVu Sans", 9, "bold"),
            bg=self.accent,
            fg="#000000",
            activebackground="#38bdf8",
            activeforeground="#000000",
            relief=tk.FLAT,
            pady=6,
            cursor="hand2",
            command=self.create_new_session,
        ).pack(fill=tk.X, padx=8, pady=8)

        self.session_listbox = tk.Listbox(
            self.sidebar_pane,
            font=("DejaVu Sans", 9),
            bg=self.bg_sidebar,
            fg=self.fg_text,
            selectbackground="#1e293b",
            selectforeground=self.accent,
            activestyle="none",
            relief=tk.FLAT,
            highlightthickness=0,
            bd=4,
            exportselection=False,
        )
        self.session_listbox.pack(fill=tk.BOTH, expand=True, padx=6, pady=(0, 6))
        self.session_listbox.bind("<<ListboxSelect>>", self.on_select_session)
        self.session_listbox.bind("<Double-Button-1>", self.rename_selected_session)

        sb_footer = tk.Frame(self.sidebar_pane, bg=self.bg_sidebar, padx=8, pady=6)
        sb_footer.pack(fill=tk.X)

        sb_btn = {
            "font": ("DejaVu Sans", 8, "bold"),
            "relief": tk.FLAT,
            "padx": 6,
            "pady": 4,
            "cursor": "hand2",
            "bd": 0,
        }

        tk.Button(
            sb_footer,
            text="Umbenennen",
            bg=self.bg_panel,
            fg=self.fg_text,
            activebackground="#334155",
            activeforeground=self.fg_text,
            command=self.rename_selected_session,
            **sb_btn,
        ).pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 4))

        tk.Button(
            sb_footer,
            text="Löschen",
            bg="#2b1619",
            fg="#fca5a5",
            activebackground=self.danger,
            activeforeground="#ffffff",
            command=self.delete_selected_session,
            **sb_btn,
        ).pack(side=tk.RIGHT, fill=tk.X, expand=True)

        # --- Mittlere Spalte: Aktiver Chat ---
        self.chat_pane = tk.Frame(self.paned, bg=self.bg_main)
        self.paned.add(self.chat_pane, minsize=400, width=670)

        self.chat_box = scrolledtext.ScrolledText(
            self.chat_pane,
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
        self.chat_box.tag_config("sys_msg", foreground="#fbbf24", font=("DejaVu Sans", 9, "italic"))
        self.chat_box.tag_config("pg_msg", foreground="#c084fc", font=("DejaVu Sans Mono", 9, "bold"))
        self.chat_box.tag_config("body", foreground=self.fg_text, font=("DejaVu Sans", 11))

        # --- Rechte Spalte: CODE-STUDIO ---
        right_pane = tk.Frame(self.paned, bg=self.bg_code)
        self.paned.add(right_pane, minsize=360, width=540)

        code_header = tk.Frame(right_pane, bg="#121821", padx=10, pady=6)
        code_header.pack(fill=tk.X)

        tk.Label(
            code_header,
            text="CODE-STUDIO",
            font=("DejaVu Sans Mono", 9, "bold"),
            fg=self.accent,
            bg="#121821",
        ).pack(side=tk.LEFT)

        self.code_lang_var = tk.StringVar(value="auto")
        lang_menu = tk.OptionMenu(
            code_header,
            self.code_lang_var,
            "auto", "python", "bash", "json", "html", "css", "javascript", "sql", "c", "cpp",
            command=lambda _: self._highlight_code(),
        )
        lang_menu.config(
            font=("DejaVu Sans Mono", 8),
            bg=self.bg_panel,
            fg=self.fg_text,
            activebackground=self.accent,
            activeforeground="#000000",
            relief=tk.FLAT,
            highlightthickness=0,
            bd=0,
            padx=6,
            pady=2,
        )
        lang_menu["menu"].config(bg=self.bg_panel, fg=self.fg_text)
        lang_menu.pack(side=tk.LEFT, padx=(10, 0))

        self.code_file_label = tk.Label(
            code_header,
            text="",
            font=("DejaVu Sans Mono", 8),
            fg=self.fg_muted,
            bg="#121821",
        )
        self.code_file_label.pack(side=tk.LEFT, padx=(8, 0))

        small_btn = {
            "font": ("DejaVu Sans", 8, "bold"),
            "relief": tk.FLAT,
            "padx": 8,
            "pady": 3,
            "cursor": "hand2",
            "bd": 0,
        }

        tk.Button(
            code_header,
            text="Leeren",
            bg=self.bg_panel,
            fg=self.fg_muted,
            activebackground="#334155",
            activeforeground=self.fg_text,
            command=self.clear_code_panel,
            **small_btn,
        ).pack(side=tk.RIGHT, padx=(4, 0))

        self.btn_copy_code = tk.Button(
            code_header,
            text="Code kopieren",
            bg=self.accent,
            fg="#000000",
            activebackground="#38bdf8",
            activeforeground="#000000",
            command=self.copy_code_panel,
            **small_btn,
        )
        self.btn_copy_code.pack(side=tk.RIGHT, padx=(4, 0))

        tk.Button(
            code_header,
            text="Einfügen",
            bg=self.bg_panel,
            fg=self.fg_text,
            activebackground="#334155",
            activeforeground=self.fg_text,
            command=self.paste_into_code_panel,
            **small_btn,
        ).pack(side=tk.RIGHT)

        editor_body = tk.Frame(right_pane, bg=self.bg_code)
        editor_body.pack(fill=tk.BOTH, expand=True)

        self.line_numbers = tk.Text(
            editor_body,
            width=4,
            padx=6,
            pady=10,
            takefocus=0,
            border=0,
            background=self.bg_gutter,
            foreground="#4b5563",
            font=("DejaVu Sans Mono", 10),
            state=tk.DISABLED,
            wrap=tk.NONE,
        )
        self.line_numbers.pack(side=tk.LEFT, fill=tk.Y)

        code_vscroll = tk.Scrollbar(editor_body, orient=tk.VERTICAL)
        code_vscroll.pack(side=tk.RIGHT, fill=tk.Y)

        code_hscroll = tk.Scrollbar(right_pane, orient=tk.HORIZONTAL)
        code_hscroll.pack(fill=tk.X)

        self.code_box = tk.Text(
            editor_body,
            wrap=tk.NONE,
            font=("DejaVu Sans Mono", 10),
            bg=self.bg_code,
            fg="#d4d4d4",
            insertbackground="#ffffff",
            selectbackground="#264f78",
            relief=tk.FLAT,
            padx=10,
            pady=10,
            undo=True,
            yscrollcommand=self._on_code_yscroll,
            xscrollcommand=code_hscroll.set,
        )
        self.code_box.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        code_vscroll.config(command=self._on_scrollbar_y)
        code_hscroll.config(command=self.code_box.xview)

        self._setup_syntax_tags()
        self.code_box.bind("<KeyRelease>", self._on_code_modified)
        self.code_box.bind("<<Paste>>", lambda _: self.root.after(10, self._on_code_modified))
        self._update_line_numbers()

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

        input_frame = tk.Frame(self.root, bg=self.bg_main, padx=14, pady=10)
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
        self.input_entry.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 8))
        self.input_entry.bind("<Return>", self.on_send)
        self.input_entry.focus_set()

        self.btn_send_with_code = tk.Button(
            input_frame,
            text="Mit Code senden",
            font=("DejaVu Sans", 9, "bold"),
            bg="#1e293b",
            fg=self.accent,
            activebackground="#334155",
            activeforeground="#ffffff",
            relief=tk.FLAT,
            padx=12,
            pady=9,
            cursor="hand2",
            command=self.on_send_with_code,
        )
        self.btn_send_with_code.pack(side=tk.RIGHT, padx=(0, 8))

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

        self._update_status()

    def _refresh_pg_mode_button(self):
        if self.playground_auto:
            self.btn_pg_mode.config(
                text="PG: AUTO",
                bg="#271a38",
                fg="#d8b4fe",
                activebackground=self.accent_purple,
                activeforeground="#ffffff",
            )
        else:
            self.btn_pg_mode.config(
                text="PG: BESTÄTIGEN",
                bg=self.bg_panel,
                fg=self.fg_muted,
                activebackground="#334155",
                activeforeground=self.fg_text,
            )

    def toggle_playground_mode(self):
        self.playground_auto = not self.playground_auto
        self._refresh_pg_mode_button()
        mode_text = "AUTO (erstellt Ordner & Dateien direkt)" if self.playground_auto else "BESTÄTIGEN (wartet auf Klick auf 'Änderungen anwenden')"
        self._append_text(f"System: Playground-Modus gewechselt -> {mode_text}\n\n", "sys_msg")

    def _setup_syntax_tags(self):
        self.code_box.tag_config("tok_keyword", foreground="#c586c0")
        self.code_box.tag_config("tok_name_func", foreground="#dcdcaa")
        self.code_box.tag_config("tok_name_class", foreground="#4ec9b0")
        self.code_box.tag_config("tok_name_builtin", foreground="#4fc1ff")
        self.code_box.tag_config("tok_string", foreground="#ce9178")
        self.code_box.tag_config("tok_number", foreground="#b5cea8")
        self.code_box.tag_config("tok_comment", foreground="#6a9955", font=("DejaVu Sans Mono", 10, "italic"))
        self.code_box.tag_config("tok_operator", foreground="#d4d4d4")
        self.code_box.tag_config("tok_decorator", foreground="#dcdcaa")

    def _on_code_yscroll(self, *args):
        self.line_numbers.yview_moveto(args[0])

    def _on_scrollbar_y(self, *args):
        self.code_box.yview(*args)
        self.line_numbers.yview(*args)

    def _update_line_numbers(self):
        line_count = int(self.code_box.index("end-1c").split(".")[0])
        numbers = "\n".join(str(i) for i in range(1, line_count + 1))
        self.line_numbers.config(state=tk.NORMAL)
        self.line_numbers.delete("1.0", tk.END)
        self.line_numbers.insert("1.0", numbers)
        self.line_numbers.config(state=tk.DISABLED)

    def _on_code_modified(self, _event=None):
        self._update_line_numbers()
        self._highlight_code()

    def _highlight_code(self):
        code_text = self.code_box.get("1.0", "end-1c")
        for tag in (
            "tok_keyword", "tok_name_func", "tok_name_class", "tok_name_builtin",
            "tok_string", "tok_number", "tok_comment", "tok_operator", "tok_decorator"
        ):
            self.code_box.tag_remove(tag, "1.0", tk.END)

        if not HAS_PYGMENTS or not code_text.strip():
            return

        lang = self.code_lang_var.get()
        try:
            if lang and lang != "auto":
                lexer = get_lexer_by_name(lang, stripnl=False)
            else:
                lexer = guess_lexer(code_text)
        except Exception:
            lexer = TextLexer()

        idx = 0
        for ttype, value in lex(code_text, lexer):
            length = len(value)
            if length == 0:
                continue
            start_pos = f"1.0+{idx}c"
            end_pos = f"1.0+{idx + length}c"
            idx += length

            tag = None
            if ttype in Token.Keyword or ttype in Token.Keyword.Namespace:
                tag = "tok_keyword"
            elif ttype in Token.Name.Function:
                tag = "tok_name_func"
            elif ttype in Token.Name.Class:
                tag = "tok_name_class"
            elif ttype in Token.Name.Builtin:
                tag = "tok_name_builtin"
            elif ttype in Token.Name.Decorator:
                tag = "tok_decorator"
            elif ttype in Token.Literal.String:
                tag = "tok_string"
            elif ttype in Token.Literal.Number:
                tag = "tok_number"
            elif ttype in Token.Comment:
                tag = "tok_comment"

            if tag:
                self.code_box.tag_add(tag, start_pos, end_pos)

    def set_code_panel(self, code_text, lang="", label=""):
        if lang:
            lang_clean = lang.lower()
            if lang_clean == "py":
                lang_clean = "python"
            elif lang_clean == "sh":
                lang_clean = "bash"
            elif lang_clean == "js":
                lang_clean = "javascript"
            if lang_clean in ("python", "bash", "json", "html", "css", "javascript", "sql", "c", "cpp"):
                self.code_lang_var.set(lang_clean)
            else:
                self.code_lang_var.set("auto")
        else:
            self.code_lang_var.set("auto")

        self.code_file_label.config(text=f"[{label}]" if label else "")
        self.code_box.delete("1.0", tk.END)
        self.code_box.insert("1.0", code_text)
        self._update_line_numbers()
        self._highlight_code()

    def clear_code_panel(self):
        self.code_box.delete("1.0", tk.END)
        self.code_lang_var.set("auto")
        self.code_file_label.config(text="")
        self._update_line_numbers()

    def paste_into_code_panel(self):
        try:
            clip = self.root.clipboard_get()
            self.code_box.delete("1.0", tk.END)
            self.code_box.insert("1.0", clip)
            self.code_file_label.config(text="")
            self._on_code_modified()
        except tk.TclError:
            pass

    def copy_code_panel(self):
        text = self.code_box.get("1.0", "end-1c")
        if not text.strip():
            return
        self.root.clipboard_clear()
        self.root.clipboard_append(text)
        self.btn_copy_code.config(text="Kopiert!", bg=self.accent_green)
        self.root.after(1400, lambda: self.btn_copy_code.config(text="Code kopieren", bg=self.accent))

    def copy_all_chat(self):
        text = self.chat_box.get("1.0", "end-1c").strip()
        if not text:
            return
        self.root.clipboard_clear()
        self.root.clipboard_append(text)
        self.btn_copy_chat.config(text="Chat kopiert!", bg=self.accent_green, fg="#000000")
        self.root.after(1400, lambda: self.btn_copy_chat.config(text="Chat kopieren", bg=self.bg_panel, fg=self.fg_text))

    def _update_status(self):
        chat_title = self.current_session.get("title", "Neuer Chat") if self.current_session else "-"
        self.status_label.config(
            text=f"Modell: {self.model}  |  Chat: {chat_title} ({len(self.history)})  |  Chats: {len(self.sessions)}  |  Fakten: {len(self.memories)}"
        )

    def _append_text(self, text, tag="body"):
        self.chat_box.config(state=tk.NORMAL)
        self.chat_box.insert(tk.END, text, tag)
        self.chat_box.see(tk.END)
        self.chat_box.config(state=tk.DISABLED)

    def _render_current_session(self):
        self.chat_box.config(state=tk.NORMAL)
        self.chat_box.delete("1.0", tk.END)
        self.chat_box.config(state=tk.DISABLED)

        if not self.history:
            self._append_text(
                f"System: {self.brand} | {self.project} v{self.version} bereit (Multi-Session & Playground-Sandbox aktiv).\n\n",
                "sys_msg",
            )
            self.clear_code_panel()
            return

        last_code = ("", "")
        for msg in self.history[-self.max_hist:]:
            role = msg.get("role")
            content = msg.get("content", "")
            if role == "user":
                self._append_text("Du:\n", "user_label")
                display_text = "[Dokument / Projektstruktur in den Kontext geladen]" if (
                    content.startswith("Ich habe dir die Datei '") or content.startswith("Hier ist die aktuelle Verzeichnisstruktur von playground/:")
                ) else content
                self._append_text(f"{display_text}\n\n", "body")
            elif role == "assistant":
                self._append_text(f"{self.project}:\n", "ai_label")
                self._append_text(f"{content}\n\n", "body")
                extracted = extract_code_blocks(content)
                if extracted[1]:
                    last_code = extracted
        if last_code[1]:
            self.set_code_panel(last_code[1], last_code[0])
        else:
            self.clear_code_panel()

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

    def _list_playground_tree(self):
        items = []
        for root_dir, dirs, files in os.walk(self.playground_abs):
            dirs[:] = sorted(d for d in dirs if not d.startswith("."))
            files = sorted(f for f in files if not f.startswith("."))
            rel_root = os.path.relpath(root_dir, self.playground_abs)
            if rel_root != ".":
                items.append(("DIR", rel_root + "/"))
            for f in files:
                rel_f = f if rel_root == "." else os.path.join(rel_root, f)
                items.append(("FILE", rel_f))
        return items

    def open_playground_window(self):
        win = tk.Toplevel(self.root)
        win.title(f"Playground Sandbox (./{self.playground_dir}/)")
        win.geometry("720x460")
        win.configure(bg=self.bg_main)

        tk.Label(
            win,
            text=f"Von {self.project} verwaltete Ordner & Dateien in ./{self.playground_dir}/:",
            font=("DejaVu Sans", 10, "bold"),
            fg=self.accent_purple,
            bg=self.bg_main,
            pady=10,
            padx=12,
            anchor="w",
        ).pack(fill=tk.X)

        listbox = tk.Listbox(
            win,
            font=("DejaVu Sans Mono", 10),
            bg=self.bg_panel,
            fg=self.fg_text,
            selectbackground=self.accent_purple,
            selectforeground="#ffffff",
            relief=tk.FLAT,
            bd=8,
        )
        listbox.pack(fill=tk.BOTH, expand=True, padx=12, pady=(0, 10))

        items = self._list_playground_tree()
        if not items:
            listbox.insert(tk.END, "(Playground ist noch leer – bitte nextyche, ein Projekt anzulegen)")
        else:
            for kind, rel_path in items:
                prefix = "[ORDNER] " if kind == "DIR" else "  [DATEI] "
                listbox.insert(tk.END, f"{prefix}{rel_path}")

        def open_in_studio(_event=None):
            if not items:
                return
            sel = listbox.curselection()
            if not sel:
                return
            kind, rel_path = items[sel[0]]
            if kind != "FILE":
                return
            target = resolve_safe_subpath(self.playground_abs, rel_path)
            if not target or not os.path.isfile(target):
                return
            with open(target, "r", encoding="utf-8", errors="replace") as f:
                content = f.read()
            ext = os.path.splitext(rel_path)[1].lower().lstrip(".")
            self.set_code_panel(content, ext, label=f"playground/{rel_path}")
            win.destroy()

        def open_selected_in_explorer():
            target = self.playground_abs
            if items:
                sel = listbox.curselection()
                if sel:
                    _kind, rel_path = items[sel[0]]
                    resolved = resolve_safe_subpath(self.playground_abs, rel_path.rstrip("/"))
                    if resolved and os.path.exists(resolved):
                        target = resolved
            try:
                open_in_file_manager(target)
            except Exception as e:
                self._append_text(f"System: Dateimanager konnte nicht geöffnet werden: {e}\n\n", "sys_msg")

        def send_tree_to_context():
            if self.is_generating:
                return
            tree_lines = [f"- ({k}) {p}" for k, p in items] if items else ["(leer)"]
            tree_str = "\n".join(tree_lines)
            win.destroy()
            prompt = (
                "Hier ist die aktuelle Verzeichnisstruktur von playground/:\n"
                f"{tree_str}\n\n"
                "Berücksichtige diese bestehenden Dateien für meine nächsten Anweisungen."
            )
            self._append_text("System: Aktuelle Playground-Struktur an nextyche übergeben.\n\n", "sys_msg")
            self._send_prompt(prompt, show_in_chat=False)

        listbox.bind("<Double-Button-1>", open_in_studio)

        btn_bar = tk.Frame(win, bg=self.bg_main, padx=12, pady=8)
        btn_bar.pack(fill=tk.X)

        tk.Button(
            btn_bar,
            text="Im CODE-STUDIO öffnen",
            font=("DejaVu Sans", 9, "bold"),
            bg=self.accent_purple,
            fg="#ffffff",
            relief=tk.FLAT,
            padx=11,
            pady=5,
            cursor="hand2",
            command=open_in_studio,
        ).pack(side=tk.LEFT, padx=(0, 6))

        tk.Button(
            btn_bar,
            text="Im Dateimanager öffnen",
            font=("DejaVu Sans", 9, "bold"),
            bg=self.accent_green,
            fg="#000000",
            relief=tk.FLAT,
            padx=11,
            pady=5,
            cursor="hand2",
            command=open_selected_in_explorer,
        ).pack(side=tk.LEFT, padx=(0, 6))

        tk.Button(
            btn_bar,
            text="Struktur an KI senden",
            font=("DejaVu Sans", 9, "bold"),
            bg=self.bg_panel,
            fg=self.accent,
            relief=tk.FLAT,
            padx=11,
            pady=5,
            cursor="hand2",
            command=send_tree_to_context,
        ).pack(side=tk.LEFT)

        tk.Button(
            btn_bar,
            text="Schließen",
            font=("DejaVu Sans", 9, "bold"),
            bg=self.bg_panel,
            fg=self.fg_text,
            relief=tk.FLAT,
            padx=11,
            pady=5,
            cursor="hand2",
            command=win.destroy,
        ).pack(side=tk.RIGHT)

    def _execute_playground_actions(self, actions):
        created_dirs = 0
        written_files = []
        blocked = []

        for rel_dir in actions.get("mkdirs", []):
            target_dir = resolve_safe_subpath(self.playground_abs, rel_dir)
            if not target_dir:
                blocked.append(rel_dir)
                continue
            os.makedirs(target_dir, exist_ok=True)
            created_dirs += 1

        last_file_info = None
        for rel_file, content in actions.get("files", []):
            target_file = resolve_safe_subpath(self.playground_abs, rel_file)
            if not target_file:
                blocked.append(rel_file)
                continue
            os.makedirs(os.path.dirname(target_file), exist_ok=True)
            with open(target_file, "w", encoding="utf-8") as f:
                f.write(content)
            written_files.append(rel_file)
            last_file_info = (rel_file, content)

        if created_dirs or written_files:
            summary_parts = []
            if created_dirs:
                summary_parts.append(f"{created_dirs} Ordner")
            if written_files:
                summary_parts.append(f"{len(written_files)} Datei(en): " + ", ".join(written_files))
            self._append_text(
                f"[PLAYGROUND] Ausgeführt in ./{self.playground_dir}/ -> " + " | ".join(summary_parts) + "\n\n",
                "pg_msg",
            )

        if blocked:
            self._append_text(
                f"System: Sicherheits-Blockade für Pfad(e) außerhalb von playground/: {', '.join(blocked)}\n\n",
                "sys_msg",
            )

        if last_file_info:
            rel_file, content = last_file_info
            ext = os.path.splitext(rel_file)[1].lower().lstrip(".")
            self.set_code_panel(content, ext, label=f"playground/{rel_file}")

    def apply_pending_playground_actions(self):
        if not self.pending_actions:
            return
        actions = self.pending_actions
        self.pending_actions = None
        self.btn_apply_pg.pack_forget()
        self._execute_playground_actions(actions)

    def _process_workspace_file(self, filename):
        filepath = resolve_safe_subpath(self.workspace_abs, filename)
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

        ext = os.path.splitext(filename)[1].lower().lstrip(".")
        if ext in ("py", "sh", "json", "html", "css", "js", "sql", "c", "cpp", "txt", "md"):
            self.set_code_panel(content, ext, label=f"workspace/{filename}")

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
        self._save_current_session()
        self._refresh_session_list()
        self._update_status()
        self._render_current_session()
        self._append_text("System: Verlauf dieses Chats gelöscht (andere Chats & dauerhafte Fakten bleiben erhalten).\n\n", "sys_msg")

    def exit_app(self):
        save_json(self.mem_file, self.memories)
        self._save_current_session()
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

    def on_send_with_code(self):
        if self.is_generating:
            return
        code_text = self.code_box.get("1.0", "end-1c").strip()
        if not code_text:
            self._append_text("System: Im Code-Studio rechts steht aktuell kein Code zum Senden.\n\n", "sys_msg")
            return

        question = self.input_entry.get().strip()
        self.input_entry.delete(0, tk.END)
        lang = self.code_lang_var.get()
        lang_tag = "" if lang == "auto" else lang

        if question:
            combined = f"{question}\n\n```{lang_tag}\n{code_text}\n```"
        else:
            combined = f"Bitte analysiere und erkläre folgenden Code:\n\n```{lang_tag}\n{code_text}\n```"

        self._send_prompt(combined, show_in_chat=True)

    def _build_payload_messages(self):
        payload_msgs = [{"role": "system", "content": PLAYGROUND_SYSTEM_PROMPT}]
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
        self.btn_send_with_code.config(state=tk.DISABLED)
        self.pending_actions = None
        self.btn_apply_pg.pack_forget()

        if show_in_chat:
            self._append_text("Du:\n", "user_label")
            self._append_text(f"{prompt_text}\n\n", "body")
            if self.current_session and self.current_session.get("title") == "Neuer Chat":
                self.current_session["title"] = make_auto_title(prompt_text)

        self.history.append({"role": "user", "content": prompt_text})
        self._save_current_session()
        self._refresh_session_list()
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
            self._save_current_session()
            self.root.after(0, self._finish_generation, True, full_reply)

        except requests.exceptions.ConnectionError:
            self.history.pop()
            self._save_current_session()
            self.root.after(0, self._append_text, "\n[Fehler: Ollama läuft nicht auf localhost:11434]", "sys_msg")
            self.root.after(0, self._finish_generation, False, "")
        except Exception as e:
            self.history.pop()
            self._save_current_session()
            self.root.after(0, self._append_text, f"\n[Fehler: {e}]", "sys_msg")
            self.root.after(0, self._finish_generation, False, "")

    def _finish_generation(self, success, full_reply):
        self._append_text("\n\n", "body")
        if success and full_reply:
            actions = parse_playground_actions(full_reply)
            has_pg_ops = bool(actions["mkdirs"] or actions["files"])

            if has_pg_ops:
                if self.playground_auto:
                    self._execute_playground_actions(actions)
                else:
                    self.pending_actions = actions
                    self.btn_apply_pg.pack(side=tk.LEFT, padx=(0, 6), before=self.btn_copy_chat)
                    self._append_text(
                        f"System: {len(actions['mkdirs'])} Ordner & {len(actions['files'])} Datei(en) vorbereitet – klicke oben auf 'Änderungen anwenden'.\n\n",
                        "sys_msg",
                    )
            else:
                lang, extracted_code = extract_code_blocks(full_reply)
                if extracted_code:
                    self.set_code_panel(extracted_code, lang)

        self.is_generating = False
        self.btn_send.config(state=tk.NORMAL)
        self.btn_send_with_code.config(state=tk.NORMAL)
        self._refresh_session_list()
        self._update_status()
        self.input_entry.focus_set()


if __name__ == "__main__":
    root = tk.Tk()
    app = NextycheHUD(root)
    root.protocol("WM_DELETE_WINDOW", app.exit_app)
    root.mainloop()