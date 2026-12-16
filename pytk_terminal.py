"""PyTk Terminal: a multi-tab terminal emulator in one Python file (tkinter only).

Run it with:  python pytk_terminal.py   (or press F5 in IDLE)

Type commands at the prompt like in any terminal. Programs can read what you
type while they run, Ctrl+C interrupts, Tab completes, Up/Down browse history.
Type  help  for the built-in commands and shortcuts.

Limits: commands run through pipes (not a real console), so full-screen
programs (vim, nano, top, less) won't work, and a command that leaves a
background job holding its output (cmd &) won't return the prompt until it ends.
"""

import codecs
import getpass
import json
import os
import queue
import re
import shlex
import signal
import socket
import subprocess
import sys
import threading
import time
import tkinter as tk
from tkinter import filedialog, font as tkfont, messagebox, ttk

IS_WIN = os.name == "nt"
HOME = os.path.expanduser("~")
SETTINGS_FILE = os.path.join(HOME, ".pytk_terminal.json")
HISTORY_FILE = os.path.join(HOME, ".pytk_terminal_history")
MAX_SCROLLBACK = 20000
PYVER = f"Python {sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}"

DEFAULTS = {
    "theme": "Dark", "font_size": 11, "use_py": True, "force_color": True,
    "show_time": True, "beep_long": True, "topmost": False, "geometry": "980x640",
}

ANSI_DARK = ["#1e1e1e", "#e06c75", "#98c379", "#e5c07b", "#61afef", "#c678dd", "#56b6c2", "#d0d0d0",
             "#5c6370", "#ff7b86", "#b5e890", "#ffd68a", "#7ec3ff", "#e08fff", "#7fdbe8", "#ffffff"]
ANSI_LIGHT = ["#000000", "#c91b00", "#00a000", "#a87c00", "#0225c7", "#a1269e", "#007a8c", "#6b6b6b",
              "#4d4d4d", "#e0301e", "#16b516", "#c4a000", "#3b5bdb", "#c030c0", "#1fa0b4", "#2b2b2b"]
THEMES = {
    "Dark": dict(bg="#1a1b1e", fg="#d7dae0", cursor="#ffffff", sel="#3a4a6b", dim="#7d8590",
                 user="#98c379", path="#61afef", err="#e06c75", chrome="#25262b", tab="#2f3037",
                 find="#5a4b00", ansi=ANSI_DARK),
    "Light": dict(bg="#fbfbfb", fg="#222222", cursor="#000000", sel="#b9d3ff", dim="#8a8f98",
                  user="#1a7f37", path="#0550ae", err="#cf222e", chrome="#e9eaec", tab="#d9dadd",
                  find="#ffe58f", ansi=ANSI_LIGHT),
    "Solarized": dict(bg="#002b36", fg="#93a1a1", cursor="#93a1a1", sel="#0b4a5a", dim="#586e75",
                      user="#859900", path="#268bd2", err="#dc322f", chrome="#073642", tab="#0b3f4d",
                      find="#6b5b00", ansi=ANSI_DARK),
    "Matrix": dict(bg="#000000", fg="#33ff66", cursor="#33ff66", sel="#0d4d1f", dim="#157a31",
                   user="#00ff41", path="#00cc33", err="#ff3333", chrome="#0a0a0a", tab="#06210f",
                   find="#3d5c00", ansi=ANSI_DARK),
}

BUILTINS = {"cd", "chdir", "pwd", "clear", "cls", "exit", "quit", "history", "alias",
            "unalias", "export", "unset", "help", "set"}

HELP_TEXT = """Built-in commands
  cd [dir]          change folder (cd - goes back, cd ~ goes home)
  pwd               show the current folder
  clear / cls       clear the screen
  history [-c]      show (or clear) command history
  alias [n=value]   list or create aliases       unalias name
  export NAME=val   set an environment variable  unset NAME
  exit / quit       close this tab
  Anything else runs through your system shell, so  &&  |  >  work as usual.
  python / pip      use the same Python that runs this window.

Shortcuts
  Ctrl+C interrupt (twice = kill)   Ctrl+D end input / close tab   Ctrl+L clear
  Ctrl+T new tab   Ctrl+W close tab   Ctrl+Tab next tab   Ctrl+F find
  Ctrl+S save output   Ctrl +/-/0 zoom   Tab complete   Up/Down history
  Ctrl+U clear line   Ctrl+A / Home start of line   F11 fullscreen
"""


def xterm256(n):
    """Map a 0-255 xterm colour number to a hex string (for n >= 16)."""
    if n >= 232:
        v = 8 + 10 * (n - 232)
        return f"#{v:02x}{v:02x}{v:02x}"
    n -= 16
    levels = [0, 95, 135, 175, 215, 255]
    return "#%02x%02x%02x" % (levels[n // 36], levels[(n // 6) % 6], levels[n % 6])


ESC_RE = re.compile(
    r"\x1b\[([0-9;?:]*)([ -/]*)([@-~])"
    r"|\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)"
    r"|\x1b[()][0-9A-Za-z]"
    r"|\x1b[=>78MDEHNOZc]"
    r"|\r\n|\r|\x08|\x07"
    r"|[\x00-\x06\x0b\x0c\x0e-\x1a\x1c-\x1f]"
)


class Decoder:
    """UTF-8 first; fall back to a legacy code page (e.g. cmd.exe output on Windows)."""

    def __init__(self, fallback):
        self.u = codecs.getincrementaldecoder("utf-8")("strict")
        self.fb = fallback

    def decode(self, data, final=False):
        try:
            return self.u.decode(data, final)
        except UnicodeDecodeError:
            self.u.reset()
            return data.decode(self.fb, "replace")


def fallback_encoding():
    if IS_WIN:
        try:
            import ctypes
            return f"cp{ctypes.windll.kernel32.GetOEMCP()}"
        except Exception:
            pass
    return "latin-1"


def split_chain(line):
    """Split a command line on && ; (and & on Windows), respecting quotes."""
    parts, buf, op, quote, i = [], [], "", None, 0
    while i < len(line):
        ch = line[i]
        if quote:
            buf.append(ch)
            if ch == quote:
                quote = None
        elif ch in "\"'" and not (IS_WIN and ch == "'"):
            quote = ch
            buf.append(ch)
        elif ch == "\\" and not IS_WIN and i + 1 < len(line):
            buf.append(ch + line[i + 1])
            i += 1
        elif line.startswith("&&", i):
            parts.append((op, "".join(buf)))
            buf, op = [], "&&"
            i += 1
        elif (ch == ";" and not IS_WIN) or (ch == "&" and IS_WIN):
            parts.append((op, "".join(buf)))
            buf, op = [], ";"
        else:
            buf.append(ch)
        i += 1
    parts.append((op, "".join(buf)))
    return parts


class Terminal(ttk.Frame):
    def __init__(self, app):
        super().__init__(app.nb)
        self.app = app
        self.q = queue.Queue()
        self.cwd = HOME if os.path.isdir(HOME) else os.getcwd()
        self.env = self.fresh_env()
        self.aliases = self.default_aliases()
        self.proc = None
        self.running = False
        self.closed = False
        self.cmd_text = ""
        self.t_start = 0.0
        self.last_rc = 0
        self.seg_rc = 0
        self.segments = []
        self.type_ahead = []
        self.hist_pos = None
        self.draft = ""
        self.int_count = 0
        self.cr = False
        self.ow = False
        self.esc_leftover = ""
        self.fg = self.bg = None
        self.bold = self.underline = False
        self.dyn_tags = set()
        self.last_tab = None
        self.cmds_cache = None
        self.cmds_time = 0.0
        self.find_matches = []
        self.find_i = -1
        self.build()
        self.banner()
        self.show_prompt()
        self.poll_id = self.after(30, self.poll)

    # ---------- setup ----------
    def fresh_env(self):
        env = dict(os.environ)
        if IS_WIN:
            env = {k.upper(): v for k, v in env.items()}
        return env

    def default_aliases(self):
        if IS_WIN:
            return {"ls": "dir", "cat": "type", "which": "where", "cp": "copy", "mv": "move", "rm": "del"}
        if sys.platform.startswith("linux"):
            return {"ls": "ls --color=always", "ll": "ls -lah --color=always", "grep": "grep --color=always"}
        return {"ll": "ls -lah"}

    def build(self):
        app = self.app
        t = self.text = tk.Text(self, wrap="char", undo=False, font=app.font, relief="flat",
                                borderwidth=0, padx=8, pady=6, insertwidth=2, highlightthickness=0)
        sb = ttk.Scrollbar(self, orient="vertical", command=t.yview)
        t.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        t.pack(side="left", fill="both", expand=True)
        t.mark_set("input", "1.0")
        t.mark_gravity("input", "left")
        t.mark_set("ow", "1.0")

        b = t.bind
        b("<Key>", self.on_key)
        b("<Return>", self.on_return)
        b("<KP_Enter>", self.on_return)
        b("<BackSpace>", self.on_backspace)
        b("<Control-h>", self.on_backspace)
        b("<Delete>", self.on_delete)
        b("<Left>", self.on_left)
        b("<Home>", self.on_home)
        b("<Control-a>", self.on_home)
        b("<Up>", self.hist_prev)
        b("<Down>", self.hist_next)
        b("<Tab>", self.on_tab)
        b("<Control-c>", self.on_ctrl_c)
        b("<Control-d>", self.on_ctrl_d)
        b("<Control-l>", self.on_ctrl_l)
        b("<Control-u>", self.on_ctrl_u)
        b("<Control-k>", self.on_ctrl_k)
        b("<Control-o>", lambda e: "break")
        b("<<Paste>>", self.on_paste)
        b("<<Cut>>", self.on_cut)
        b("<Button-2>", lambda e: "break")
        b("<Button-3>", self.popup)
        if sys.platform == "darwin":
            b("<Button-2>", self.popup)
        for seq, fn in (("<Control-t>", app.new_tab), ("<Control-w>", app.close_current),
                        ("<Control-f>", app.show_find), ("<Control-s>", app.save_output),
                        ("<Control-plus>", lambda: app.zoom(1)), ("<Control-equal>", lambda: app.zoom(1)),
                        ("<Control-minus>", lambda: app.zoom(-1)), ("<Control-0>", app.zoom_reset),
                        ("<Control-Tab>", lambda: app.next_tab(1)),
                        ("<Control-ISO_Left_Tab>", lambda: app.next_tab(-1)),
                        ("<Control-Shift-Tab>", lambda: app.next_tab(-1)),
                        ("<F11>", app.toggle_fullscreen)):
            b(seq, lambda e, fn=fn: (fn(), "break")[1])
        b("<Control-MouseWheel>", lambda e: (app.zoom(1 if e.delta > 0 else -1), "break")[1])
        b("<Control-Button-4>", lambda e: (app.zoom(1), "break")[1])
        b("<Control-Button-5>", lambda e: (app.zoom(-1), "break")[1])
        self.apply_theme()

    def apply_theme(self):
        th = THEMES[self.app.settings["theme"]]
        t = self.text
        t.configure(bg=th["bg"], fg=th["fg"], insertbackground=th["cursor"], selectbackground=th["sel"])
        for i, c in enumerate(th["ansi"]):
            t.tag_configure(f"fg{i}", foreground=c)
            t.tag_configure(f"bg{i}", background=c)
        t.tag_configure("dim", foreground=th["dim"])
        t.tag_configure("err", foreground=th["err"])
        t.tag_configure("user", foreground=th["user"])
        t.tag_configure("path", foreground=th["path"])
        t.tag_configure("bold", font=self.app.bold_font)
        t.tag_configure("ul", underline=True)
        t.tag_configure("find", background=th["find"])
        t.tag_configure("findcur", background="#d29922", foreground="#000000")
        t.tag_raise("find")
        t.tag_raise("findcur")
        t.tag_raise("sel")

    def focus_text(self):
        self.text.focus_set()

    def banner(self):
        self.write(f"PyTk Terminal  ·  {PYVER}  ·  type 'help' for built-in commands\n", ("path",))

    # ---------- output (ANSI aware) ----------
    def style_tags(self):
        tags = []
        if self.fg:
            tags.append(self.fg)
        if self.bg:
            tags.append(self.bg)
        if self.bold:
            tags.append("bold")
        if self.underline:
            tags.append("ul")
        return tags

    def ensure_color_tag(self, name):
        if name not in self.dyn_tags and name[2:3] == "#":
            if name.startswith("fg"):
                self.text.tag_configure(name, foreground=name[2:])
            else:
                self.text.tag_configure(name, background=name[2:])
            self.text.tag_raise("sel")
            self.dyn_tags.add(name)
        return name

    def sgr(self, params):
        codes = [int(x) if x.isdigit() else 0 for x in params.replace(":", ";").split(";")] if params else [0]
        i = 0
        while i < len(codes):
            c = codes[i]
            if c == 0:
                self.fg = self.bg = None
                self.bold = self.underline = False
            elif c == 1:
                self.bold = True
            elif c == 22:
                self.bold = False
            elif c == 4:
                self.underline = True
            elif c == 24:
                self.underline = False
            elif 30 <= c <= 37:
                self.fg = f"fg{c - 30}"
            elif 90 <= c <= 97:
                self.fg = f"fg{c - 90 + 8}"
            elif c == 39:
                self.fg = None
            elif 40 <= c <= 47:
                self.bg = f"bg{c - 40}"
            elif 100 <= c <= 107:
                self.bg = f"bg{c - 100 + 8}"
            elif c == 49:
                self.bg = None
            elif c in (38, 48):
                kind = "fg" if c == 38 else "bg"
                color = None
                if i + 2 < len(codes) and codes[i + 1] == 5:
                    n = min(codes[i + 2], 255)
                    color = f"{kind}{n}" if n < 16 else self.ensure_color_tag(kind + xterm256(n))
                    i += 2
                elif i + 4 < len(codes) and codes[i + 1] == 2:
                    r, g, bl = (min(v, 255) for v in codes[i + 2:i + 5])
                    color = self.ensure_color_tag(f"{kind}#{r:02x}{g:02x}{bl:02x}")
                    i += 4
                if color:
                    if kind == "fg":
                        self.fg = color
                    else:
                        self.bg = color
            i += 1

    def csi(self, params, final):
        if final == "m":
            self.sgr(params)
        elif final == "J" and params in ("2", "3"):
            self.text.delete("1.0", "end-1c")
        elif final == "K":
            if params == "2":
                self.text.delete("end-1c linestart", "end-1c")
                self.ow = True
                self.text.mark_set("ow", "end-1c linestart")
            elif self.ow:
                self.text.delete("ow", "ow lineend")

    def _text(self, s, tags):
        s = s.replace("\x1b", "")
        if not s:
            return
        t = self.text
        if self.cr:
            self.cr = False
            if not s.startswith("\n"):
                self.ow = True
                t.mark_set("ow", "end-1c linestart")
        while s:
            nl = s.find("\n")
            seg = s if nl == -1 else s[:nl]
            if seg:
                if self.ow:
                    room = len(t.get("ow", "ow lineend"))
                    k = min(len(seg), room)
                    if k:
                        t.delete("ow", f"ow+{k}c")
                    t.insert("ow", seg, tags)
                else:
                    t.insert("end-1c", seg, tags)
            if nl == -1:
                break
            self.ow = False
            t.insert("end-1c", "\n")
            s = s[nl + 1:]

    def write(self, data, base_tags=()):
        data = self.esc_leftover + data
        self.esc_leftover = ""
        k = data.rfind("\x1b")
        if k != -1 and len(data) - k < 48 and not ESC_RE.match(data, k):
            self.esc_leftover, data = data[k:], data[:k]
        t = self.text
        at_bottom = t.yview()[1] >= 0.999
        pos = 0
        for m in ESC_RE.finditer(data):
            if m.start() > pos:
                self._text(data[pos:m.start()], tuple(self.style_tags()) + tuple(base_tags))
            pos = m.end()
            tok = m.group(0)
            if tok.startswith("\x1b["):
                self.csi(m.group(1), m.group(3))
            elif tok == "\r\n":
                self.ow = False
                self._text("\n", ())
            elif tok == "\r":
                self.cr = True
            elif tok == "\x08":
                if not self.ow:
                    self.ow = True
                    t.mark_set("ow", "end-1c")
                if t.compare("ow", ">", "ow linestart"):
                    t.mark_set("ow", "ow-1c")
            elif tok == "\x07":
                self.app.root.bell()
        if pos < len(data):
            self._text(data[pos:], tuple(self.style_tags()) + tuple(base_tags))
        if int(t.index("end-1c").split(".")[0]) > MAX_SCROLLBACK:
            t.delete("1.0", f"{MAX_SCROLLBACK // 4}.0")
        t.mark_set("input", "end-1c")
        if at_bottom:
            t.see("end")

    def ensure_newline(self):
        if self.text.compare("end-1c", "!=", "end-1c linestart"):
            self.text.insert("end-1c", "\n")

    def clear(self):
        self.text.delete("1.0", "end-1c")
        self.cr = self.ow = False

    # ---------- prompt ----------
    def short_cwd(self):
        p = self.cwd
        if p == HOME or p.startswith(HOME + os.sep):
            p = "~" + p[len(HOME):]
        return p

    def show_prompt(self, show_rc=True):
        t = self.text
        self.cr = self.ow = False
        self.esc_leftover = ""
        self.fg = self.bg = None
        self.bold = self.underline = False
        self.ensure_newline()
        if show_rc and self.last_rc:
            t.insert("end-1c", f"[{self.last_rc}] ", "err")
        try:
            user = getpass.getuser()
        except Exception:
            user = "user"
        t.insert("end-1c", f"{user}@{socket.gethostname().split('.')[0]}", "user")
        t.insert("end-1c", ":")
        t.insert("end-1c", self.short_cwd(), "path")
        t.insert("end-1c", ">" if IS_WIN else "$", "dim")
        t.insert("end-1c", " ")
        t.mark_set("input", "end-1c")
        t.mark_set("insert", "end-1c")
        t.see("end")
        self.update_title()
        self.app.refresh_status()
        if self.type_ahead:
            text, submit = self.type_ahead.pop(0)
            t.insert("end-1c", text)
            if submit:
                self.after(10, self.on_return)

    def update_title(self):
        name = os.path.basename(self.cwd.rstrip("/\\")) or self.cwd
        try:
            self.app.nb.tab(self, text=f" {'● ' if self.running else ''}{name} ")
        except tk.TclError:
            pass

    def replace_input(self, s):
        t = self.text
        t.delete("input", "end-1c")
        t.insert("end-1c", s)
        t.mark_set("insert", "end-1c")
        t.see("end")

    # ---------- key handling ----------
    def on_key(self, e):
        if e.char and len(e.char) == 1 and e.char.isprintable():
            t = self.text
            sel = t.tag_ranges("sel")
            if (sel and t.compare(str(sel[0]), "<", "input")) or t.compare("insert", "<", "input"):
                t.tag_remove("sel", "1.0", "end")
                t.mark_set("insert", "end-1c")

    def on_return(self, e=None):
        t = self.text
        line = t.get("input", "end-1c")
        t.insert("end-1c", "\n")
        t.mark_set("input", "end-1c")
        t.mark_set("insert", "end-1c")
        t.see("end")
        if self.running:
            self.send_stdin(line + "\n")
        else:
            self.execute(line)
        return "break"

    def on_backspace(self, e):
        t = self.text
        sel = t.tag_ranges("sel")
        if sel:
            return "break" if t.compare(str(sel[0]), "<", "input") else None
        if t.compare("insert", "<=", "input"):
            return "break"

    def on_delete(self, e):
        t = self.text
        sel = t.tag_ranges("sel")
        if sel:
            return "break" if t.compare(str(sel[0]), "<", "input") else None
        if t.compare("insert", "<", "input"):
            return "break"

    def on_left(self, e):
        if self.text.compare("insert", "<=", "input"):
            return "break"

    def on_home(self, e):
        self.text.mark_set("insert", "input")
        self.text.tag_remove("sel", "1.0", "end")
        return "break"

    def on_ctrl_u(self, e):
        if self.text.compare("insert", ">=", "input"):
            self.text.delete("input", "insert")
        return "break"

    def on_ctrl_k(self, e):
        if self.text.compare("insert", ">=", "input"):
            self.text.delete("insert", "end-1c")
        return "break"

    def on_ctrl_l(self, e):
        cur = self.text.get("input", "end-1c")
        self.clear()
        if not self.running:
            self.show_prompt(show_rc=False)
            self.text.insert("end-1c", cur)
        return "break"

    def on_ctrl_c(self, e):
        if self.text.tag_ranges("sel"):
            self.copy()
        elif self.running:
            self.interrupt()
        else:
            self.text.insert("end-1c", "^C\n", "dim")
            self.type_ahead.clear()
            self.show_prompt(show_rc=False)
        return "break"

    def on_ctrl_d(self, e):
        if self.running:
            self.send_eof()
        elif not self.text.get("input", "end-1c") and len(self.app.tabs()) > 1:
            self.app.close_tab(self)
        return "break"

    def on_cut(self, e):
        t = self.text
        sel = t.tag_ranges("sel")
        if sel and t.compare(str(sel[0]), ">=", "input"):
            self.copy()
            t.delete(sel[0], sel[1])
        return "break"

    def copy(self):
        sel = self.text.tag_ranges("sel")
        if sel:
            self.clipboard_clear()
            self.clipboard_append(self.text.get(sel[0], sel[1]))

    def on_paste(self, e=None):
        try:
            data = self.clipboard_get()
        except tk.TclError:
            return "break"
        t = self.text
        if t.compare("insert", "<", "input"):
            t.mark_set("insert", "end-1c")
        t.tag_remove("sel", "1.0", "end")
        parts = data.replace("\r\n", "\n").replace("\r", "\n").split("\n")
        if self.running:
            for i, p in enumerate(parts):
                t.insert("insert", p)
                if i < len(parts) - 1:
                    self.on_return()
        else:
            t.insert("insert", parts[0])
            if len(parts) > 1:
                self.type_ahead = [(p, True) for p in parts[1:-1]] + [(parts[-1], False)]
                self.on_return()
        return "break"

    def popup(self, e):
        m = tk.Menu(self, tearoff=0)
        has_sel = bool(self.text.tag_ranges("sel"))
        m.add_command(label="Copy", command=self.copy, state="normal" if has_sel else "disabled")
        m.add_command(label="Paste", command=self.on_paste)
        m.add_command(label="Select all", command=lambda: self.text.tag_add("sel", "1.0", "end-1c"))
        m.add_separator()
        m.add_command(label="Clear", command=lambda: self.on_ctrl_l(None))
        m.add_command(label="Find…", command=self.app.show_find)
        m.tk_popup(e.x_root, e.y_root)
        return "break"

    # ---------- history ----------
    def hist_prev(self, e):
        h = self.app.history
        if not h:
            return "break"
        if self.hist_pos is None:
            self.draft = self.text.get("input", "end-1c")
            self.hist_pos = len(h)
        if self.hist_pos > 0:
            self.hist_pos -= 1
            self.replace_input(h[self.hist_pos])
        return "break"

    def hist_next(self, e):
        h = self.app.history
        if self.hist_pos is None:
            return "break"
        self.hist_pos += 1
        if self.hist_pos >= len(h):
            self.hist_pos = None
            self.replace_input(self.draft)
        else:
            self.replace_input(h[self.hist_pos])
        return "break"

    # ---------- tab completion ----------
    def path_commands(self):
        if self.cmds_cache is None or time.time() - self.cmds_time > 60:
            names = set()
            for d in self.env.get("PATH", "").split(os.pathsep):
                try:
                    for n in os.listdir(d):
                        if IS_WIN:
                            stem, ext = os.path.splitext(n)
                            if ext.lower() in (".exe", ".bat", ".cmd", ".com"):
                                names.add(stem.lower())
                        elif os.access(os.path.join(d, n), os.X_OK):
                            names.add(n)
                except OSError:
                    pass
            self.cmds_cache, self.cmds_time = names, time.time()
        return self.cmds_cache

    def path_candidates(self, word):
        if word == "~":
            return ["~" + os.sep]
        expanded = os.path.expanduser(word)
        d, base = os.path.split(expanded)
        folder = os.path.join(self.cwd, d) if d else self.cwd
        prefix = word[:len(word) - len(base)]
        try:
            names = sorted(os.listdir(folder))
        except OSError:
            return []
        out = []
        for n in names:
            ok = n.lower().startswith(base.lower()) if IS_WIN else n.startswith(base)
            if not ok or (not base and n.startswith(".")):
                continue
            esc = n if IS_WIN else n.replace(" ", "\\ ")
            out.append(prefix + esc + (os.sep if os.path.isdir(os.path.join(folder, n)) else ""))
        return out

    def on_tab(self, e):
        if e.state & 0x4 or self.running:
            return None if not self.running else "break"
        t = self.text
        line = t.get("input", "insert")
        m = re.search(r"\S*$", line)
        word, head = m.group(0), line[:m.start()]
        if not head.strip() and not any(c in word for c in "/\\~."):
            pool = set(BUILTINS) | set(self.aliases) | self.path_commands()
            cands = sorted(c for c in pool if c.startswith(word))
        else:
            cands = self.path_candidates(word)
        if not cands:
            return "break"
        if len(cands) == 1:
            new = cands[0] + ("" if cands[0].endswith(os.sep) else " ")
        else:
            new = os.path.commonprefix(cands)
        if len(new) > len(word):
            t.delete(f"insert-{len(word)}c", "insert")
            t.insert("insert", new)
            self.last_tab = None
        elif len(cands) > 1:
            if self.last_tab == line:
                names = [os.path.basename(c.rstrip("/\\")) + (os.sep if c.endswith(("/", "\\")) else "")
                         for c in cands]
                width = max(len(n) for n in names) + 2
                cols = max(1, int(t.winfo_width() / max(1, self.app.font.measure("0"))) // width)
                rows = ["".join(n.ljust(width) for n in names[i:i + cols]).rstrip()
                        for i in range(0, len(names), cols)]
                cur = t.get("input", "end-1c")
                self.write("\n" + "\n".join(rows) + "\n")
                self.show_prompt(show_rc=False)
                t.insert("end-1c", cur)
                self.last_tab = None
            else:
                self.last_tab = line
        return "break"

    # ---------- running commands ----------
    def expand(self, s):
        def sub(m):
            name = m.group(1) or m.group(2) or m.group(3)
            return self.env.get(name.upper() if IS_WIN else name, "")
        return re.sub(r"\$\{(\w+)\}|\$(\w+)|%(\w+)%", sub, s)

    def execute(self, line):
        line = line.strip()
        self.hist_pos = None
        if not line:
            self.show_prompt()
            return
        self.app.add_history(line)
        segs = split_chain(line)
        if len(segs) > 1 and any(s.split(None, 1)[:1] and s.split(None, 1)[0] in BUILTINS for _, s in segs):
            self.segments = segs
        else:
            self.segments = [("", line)]
        self.cmd_text = line
        self.t_start = time.time()
        self.seg_rc = 0
        self.step()

    def step(self):
        while self.segments and not self.closed:
            op, seg = self.segments.pop(0)
            if op == "&&" and self.seg_rc != 0:
                continue
            try:
                if self.run_segment(seg):
                    return
            except Exception as exc:  # never let a bug kill the window
                self.write(f"error: {exc}\n", ("err",))
                self.seg_rc = 1
        if not self.closed:
            self.finish_line()

    def finish_line(self):
        self.last_rc = self.seg_rc
        dur = time.time() - self.t_start
        self.cr = self.ow = False
        if self.app.settings["show_time"] and dur >= 2:
            self.ensure_newline()
            self.write(f"⏱ {dur:.1f}s\n", ("dim",))
        if dur >= 10 and self.app.settings["beep_long"]:
            self.app.root.bell()
        self.show_prompt()

    def tokenize(self, seg):
        try:
            parts = shlex.split(seg, posix=not IS_WIN)
        except ValueError:
            return None
        return [p.strip('"') for p in parts] if IS_WIN else parts

    def run_segment(self, seg):
        """Run one command. Returns True if a process was started (finished later)."""
        seg = seg.strip()
        if not seg:
            return False
        first = seg.split(None, 1)
        if first[0] in self.aliases:
            seg = self.aliases[first[0]] + (" " + first[1] if len(first) > 1 else "")
        if IS_WIN and re.fullmatch(r"[A-Za-z]:", seg):
            self.seg_rc = self.builtin("cd", [seg + "\\"], "cd " + seg + "\\")
            return False
        parts = self.tokenize(seg)
        if parts and parts[0] in BUILTINS and not (
                parts[0] == "set" and not (IS_WIN and "=" in seg and not re.match(r"set\s+/", seg, re.I))):
            self.seg_rc = self.builtin(parts[0], parts[1:], seg)
            return False
        return self.spawn(self.python_rewrite(seg))

    def python_rewrite(self, seg):
        if not self.app.settings["use_py"]:
            return seg
        exe = f'"{sys.executable}"'
        word, _, rest = seg.partition(" ")
        if seg in ("python", "python3"):
            return f"{exe} -i -u"
        if word in ("python", "python3"):
            return f"{exe} {rest}"
        if word in ("pip", "pip3"):
            return f"{exe} -m pip {rest}"
        return seg

    def spawn(self, cmd):
        env = self.app.build_env(self.env)
        kw = {}
        if IS_WIN:
            kw["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.CREATE_NO_WINDOW
        else:
            kw["start_new_session"] = True
        try:
            self.proc = subprocess.Popen(cmd, shell=True, cwd=self.cwd, env=env, stdin=subprocess.PIPE,
                                         stdout=subprocess.PIPE, stderr=subprocess.STDOUT, bufsize=0, **kw)
        except OSError as e:
            self.write(f"{e}\n", ("err",))
            self.seg_rc = 127
            return False
        self.running = True
        self.int_count = 0
        self.update_title()
        threading.Thread(target=self.reader, args=(self.proc,), daemon=True).start()
        return True

    def reader(self, proc):
        dec = Decoder(fallback_encoding())
        fd = proc.stdout.fileno()
        try:
            while True:
                data = os.read(fd, 65536)
                if not data:
                    break
                self.q.put(("out", dec.decode(data)))
        except OSError:
            pass
        self.q.put(("exit", proc, proc.wait()))

    def poll(self):
        if self.closed:
            return
        try:
            chunks, n = [], 0
            while n < 300:
                try:
                    item = self.q.get_nowait()
                except queue.Empty:
                    break
                n += 1
                if item[0] == "out":
                    chunks.append(item[1])
                else:
                    if chunks:
                        self.write("".join(chunks))
                        chunks = []
                    self.on_exit(item[1], item[2])
            if chunks:
                self.write("".join(chunks))
        except Exception as exc:
            print("terminal error:", exc, file=sys.stderr)
        finally:
            if not self.closed:
                self.poll_id = self.after(30, self.poll)

    def on_exit(self, proc, rc):
        if proc is not self.proc:
            return
        self.running = False
        self.proc = None
        for pipe in (proc.stdin, proc.stdout):
            try:
                pipe.close()
            except (OSError, ValueError):
                pass
        self.seg_rc = 128 - rc if rc < 0 else rc
        self.update_title()
        self.step()

    def send_stdin(self, s):
        if self.proc and self.proc.stdin:
            try:
                self.proc.stdin.write(s.encode("utf-8"))
                self.proc.stdin.flush()
            except (OSError, ValueError):
                pass

    def send_eof(self):
        if self.proc and self.proc.stdin:
            try:
                self.proc.stdin.close()
            except (OSError, ValueError):
                pass

    def interrupt(self):
        if not self.running or not self.proc:
            return
        self.int_count += 1
        self.segments.clear()
        self.type_ahead.clear()
        self.ensure_newline()
        self.write("^C\n", ("dim",))
        if self.int_count >= 2:
            self.kill()
            return
        try:
            if IS_WIN:
                self.proc.send_signal(signal.CTRL_BREAK_EVENT)
            else:
                os.killpg(os.getpgid(self.proc.pid), signal.SIGINT)
        except (OSError, ValueError):
            self.kill()

    def kill(self):
        if not self.proc:
            return
        self.segments.clear()
        try:
            if IS_WIN:
                subprocess.run(["taskkill", "/F", "/T", "/PID", str(self.proc.pid)],
                               capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW)
            else:
                os.killpg(os.getpgid(self.proc.pid), signal.SIGKILL)
        except (OSError, ValueError):
            pass

    def dispose(self):
        self.closed = True
        try:
            self.after_cancel(self.poll_id)
        except (tk.TclError, AttributeError):
            pass
        self.kill()

    def restart(self):
        self.kill()
        self.segments.clear()
        self.type_ahead.clear()
        self.clear()
        self.env = self.fresh_env()
        self.aliases = self.default_aliases()
        self.cwd = HOME if os.path.isdir(HOME) else os.getcwd()
        self.last_rc = 0
        if not self.running:
            self.banner()
            self.show_prompt()

    # ---------- built-in commands ----------
    def builtin(self, name, args, raw):
        out = lambda s, *tags: self.write(s, tags)
        if name in ("cd", "chdir"):
            rest = raw[len(name):].strip()
            if IS_WIN:
                if rest.lower().startswith("/d"):
                    rest = rest[2:].strip()
                target = rest.strip('"')
                if not target:
                    out(self.cwd + "\n")
                    return 0
            else:
                target = args[0] if args else "~"
            target = self.expand(target)
            if target == "-":
                target = self.env.get("OLDPWD", self.cwd)
            path = os.path.abspath(os.path.join(self.cwd, os.path.expanduser(target)))
            if not os.path.isdir(path):
                out(f"cd: no such directory: {target}\n", "err")
                return 1
            self.env["OLDPWD"], self.cwd, self.env["PWD"] = self.cwd, path, path
            return 0
        if name == "pwd":
            out(self.cwd + "\n")
            return 0
        if name in ("clear", "cls"):
            self.clear()
            return 0
        if name in ("exit", "quit"):
            self.app.root.after(0, lambda: self.app.close_tab(self))
            return 0
        if name == "history":
            if args and args[0] == "-c":
                self.app.history.clear()
                self.app.save_history()
            else:
                for i, h in enumerate(self.app.history, 1):
                    out(f"{i:5}  {h}\n")
            return 0
        if name == "alias":
            rest = raw[5:].strip()
            if not rest:
                for k, v in sorted(self.aliases.items()):
                    out(f"alias {k}='{v}'\n")
            elif "=" in rest:
                k, _, v = rest.partition("=")
                v = v.strip()
                if len(v) >= 2 and v[0] == v[-1] and v[0] in "'\"":
                    v = v[1:-1]
                self.aliases[k.strip()] = v
            elif rest in self.aliases:
                out(f"alias {rest}='{self.aliases[rest]}'\n")
            else:
                out(f"alias: {rest}: not found\n", "err")
                return 1
            return 0
        if name == "unalias":
            for a in args:
                self.aliases.pop(a, None)
            return 0
        if name in ("export", "set"):
            rest = raw[len(name):].strip()
            if not rest:
                for k in sorted(self.env):
                    out(f"{k}={self.env[k]}\n")
                return 0
            items = [rest.strip('"')] if name == "set" else args
            for item in items:
                if "=" in item:
                    k, _, v = item.partition("=")
                    self.env[k.upper() if IS_WIN else k] = self.expand(v)
            return 0
        if name == "unset":
            for a in args:
                self.env.pop(a.upper() if IS_WIN else a, None)
            return 0
        if name == "help":
            out(HELP_TEXT)
            return 0
        return 0


class App:
    def __init__(self, root):
        self.root = root
        self.settings = dict(DEFAULTS)
        try:
            with open(SETTINGS_FILE, encoding="utf-8") as f:
                data = json.load(f)
            for k in DEFAULTS:
                if k in data:
                    self.settings[k] = data[k]
        except (OSError, ValueError):
            pass
        if self.settings["theme"] not in THEMES:
            self.settings["theme"] = "Dark"
        self.history = []
        try:
            with open(HISTORY_FILE, encoding="utf-8") as f:
                self.history = [ln.rstrip("\n") for ln in f if ln.strip()][-1000:]
        except OSError:
            pass

        avail = set(tkfont.families(root))
        family = next((f for f in ("Cascadia Mono", "Consolas", "Menlo", "DejaVu Sans Mono",
                                   "Liberation Mono", "Courier New") if f in avail), "Courier")
        size = max(6, min(40, int(self.settings["font_size"])))
        self.font = tkfont.Font(root, family=family, size=size)
        self.bold_font = tkfont.Font(root, family=family, size=size, weight="bold")

        root.title("PyTk Terminal")
        root.geometry(self.settings["geometry"])
        root.minsize(560, 360)
        root.attributes("-topmost", bool(self.settings["topmost"]))
        self.style = ttk.Style(root)
        self.nb = ttk.Notebook(root)
        self.build_status()
        self.build_find()
        self.nb.pack(fill="both", expand=True)
        self.build_menus()
        self.apply_theme()
        self.nb.bind("<<NotebookTabChanged>>", self.on_tab_changed)
        root.bind("<Control-t>", lambda e: self.new_tab())
        root.bind("<Control-w>", lambda e: self.close_current())
        root.bind("<Control-f>", lambda e: self.show_find())
        root.bind("<F11>", lambda e: self.toggle_fullscreen())
        root.protocol("WM_DELETE_WINDOW", self.on_close)
        self.new_tab()
        self.tick()

    # ---------- environment / history ----------
    def build_env(self, base):
        env = dict(base)
        env["PYTHONUNBUFFERED"] = "1"
        env["PYTHONIOENCODING"] = "utf-8"
        env.setdefault("PAGER", "cat")
        env["GIT_PAGER"] = "cat"
        if self.settings["force_color"]:
            env["FORCE_COLOR"] = "1"
            env["CLICOLOR_FORCE"] = "1"
        else:
            env.pop("FORCE_COLOR", None)
            env.pop("CLICOLOR_FORCE", None)
        return env

    def add_history(self, line):
        if not self.history or self.history[-1] != line:
            self.history.append(line)
            del self.history[:-1000]
            self.save_history()

    def save_history(self):
        try:
            with open(HISTORY_FILE, "w", encoding="utf-8") as f:
                f.write("\n".join(self.history) + ("\n" if self.history else ""))
        except OSError:
            pass

    def save_settings(self):
        try:
            with open(SETTINGS_FILE, "w", encoding="utf-8") as f:
                json.dump(self.settings, f, indent=2)
        except OSError:
            pass

    # ---------- tabs ----------
    def tabs(self):
        return [self.root.nametowidget(w) for w in self.nb.tabs()]

    def current(self):
        sel = self.nb.select()
        return self.root.nametowidget(sel) if sel else None

    def new_tab(self):
        t = Terminal(self)
        self.nb.add(t, text=" terminal ")
        self.nb.select(t)
        t.update_title()
        t.focus_text()

    def close_current(self):
        t = self.current()
        if t:
            self.close_tab(t)

    def close_tab(self, t):
        if t.closed:
            return
        if t.running and not messagebox.askyesno("PyTk Terminal", "A command is still running. Close this tab anyway?"):
            return
        t.dispose()
        if len(self.tabs()) <= 1:
            self.on_close(force=True)
            return
        self.nb.forget(t)
        t.destroy()
        cur = self.current()
        if cur:
            cur.focus_text()

    def next_tab(self, step):
        tabs = self.tabs()
        cur = self.current()
        if len(tabs) > 1 and cur in tabs:
            self.nb.select(tabs[(tabs.index(cur) + step) % len(tabs)])

    def on_tab_changed(self, e=None):
        t = self.current()
        if t:
            t.focus_text()
            self.refresh_status()
            if self.find_frame.winfo_ismapped():
                self.run_find()

    def on_close(self, force=False):
        if not force and any(t.running for t in self.tabs()):
            if not messagebox.askyesno("PyTk Terminal", "Commands are still running. Quit anyway?"):
                return
        try:
            self.root.after_cancel(self.tick_id)
        except (AttributeError, tk.TclError):
            pass
        for t in self.tabs():
            t.dispose()
        if not self.root.attributes("-fullscreen"):
            self.settings["geometry"] = self.root.geometry()
        self.save_settings()
        self.root.destroy()

    # ---------- status bar ----------
    def build_status(self):
        self.status = ttk.Frame(self.root)
        self.status.pack(side="bottom", fill="x")
        self.st_cwd, self.st_run, self.st_right = tk.StringVar(), tk.StringVar(), tk.StringVar()
        ttk.Label(self.status, textvariable=self.st_cwd, style="Status.TLabel").pack(side="left", padx=8)
        ttk.Label(self.status, textvariable=self.st_run, style="Run.TLabel").pack(side="left", padx=8)
        ttk.Button(self.status, text="＋", width=3, command=self.new_tab, style="Tool.TButton").pack(side="right", padx=4)
        ttk.Label(self.status, textvariable=self.st_right, style="Status.TLabel").pack(side="right", padx=8)

    def refresh_status(self):
        t = self.current()
        if not t:
            return
        self.st_cwd.set(t.cwd)
        self.st_right.set(f"exit {t.last_rc}  ·  {PYVER}")
        if t.running:
            cmd = t.cmd_text if len(t.cmd_text) <= 40 else t.cmd_text[:37] + "…"
            self.st_run.set(f"● {cmd}  ·  {time.time() - t.t_start:.1f}s")
        else:
            self.st_run.set("")

    def tick(self):
        self.refresh_status()
        self.tick_id = self.root.after(250, self.tick)

    # ---------- find bar ----------
    def build_find(self):
        f = self.find_frame = ttk.Frame(self.root)
        ttk.Label(f, text="Find:", style="Status.TLabel").pack(side="left", padx=(8, 4))
        self.find_var = tk.StringVar()
        self.find_entry = ttk.Entry(f, textvariable=self.find_var, width=32)
        self.find_entry.pack(side="left", padx=4, pady=3)
        ttk.Button(f, text="▲", width=3, command=lambda: self.find_step(-1), style="Tool.TButton").pack(side="left")
        ttk.Button(f, text="▼", width=3, command=lambda: self.find_step(1), style="Tool.TButton").pack(side="left", padx=2)
        self.find_count = tk.StringVar()
        ttk.Label(f, textvariable=self.find_count, style="Status.TLabel").pack(side="left", padx=8)
        ttk.Button(f, text="✕", width=3, command=self.hide_find, style="Tool.TButton").pack(side="right", padx=6)
        self.find_var.trace_add("write", lambda *a: self.run_find())
        self.find_entry.bind("<Return>", lambda e: self.find_step(1))
        self.find_entry.bind("<Shift-Return>", lambda e: self.find_step(-1))
        self.find_entry.bind("<Escape>", lambda e: self.hide_find())

    def show_find(self):
        if not self.find_frame.winfo_ismapped():
            self.find_frame.pack(side="bottom", fill="x", before=self.status)
        t = self.current()
        if t:
            sel = t.text.tag_ranges("sel")
            if sel:
                self.find_var.set(t.text.get(sel[0], sel[1]).strip()[:80])
        self.find_entry.focus_set()
        self.find_entry.selection_range(0, "end")
        self.run_find()

    def hide_find(self):
        for t in self.tabs():
            t.text.tag_remove("find", "1.0", "end")
            t.text.tag_remove("findcur", "1.0", "end")
        self.find_frame.pack_forget()
        t = self.current()
        if t:
            t.focus_text()

    def run_find(self):
        t = self.current()
        if not t:
            return
        txt = t.text
        txt.tag_remove("find", "1.0", "end")
        txt.tag_remove("findcur", "1.0", "end")
        t.find_matches, t.find_i = [], -1
        pat = self.find_var.get()
        if not pat:
            self.find_count.set("")
            return
        cnt, idx = tk.IntVar(), "1.0"
        while len(t.find_matches) < 5000:
            idx = txt.search(pat, idx, stopindex="end", nocase=True, count=cnt)
            if not idx or cnt.get() == 0:
                break
            end = f"{idx}+{cnt.get()}c"
            txt.tag_add("find", idx, end)
            t.find_matches.append((idx, end))
            idx = end
        if t.find_matches:
            self.find_goto(t, len(t.find_matches) - 1)
        else:
            self.find_count.set("0/0")

    def find_goto(self, t, i):
        t.text.tag_remove("findcur", "1.0", "end")
        t.find_i = i
        a, b = t.find_matches[i]
        t.text.tag_add("findcur", a, b)
        t.text.see(a)
        self.find_count.set(f"{i + 1}/{len(t.find_matches)}")

    def find_step(self, d):
        t = self.current()
        if t and t.find_matches:
            self.find_goto(t, (t.find_i + d) % len(t.find_matches))
        return "break"

    # ---------- menus / settings ----------
    def build_menus(self):
        r = self.root
        bar = tk.Menu(r)
        cur = lambda f: (lambda: (self.current() and f(self.current())))

        m = tk.Menu(bar, tearoff=0)
        m.add_command(label="New tab", accelerator="Ctrl+T", command=self.new_tab)
        m.add_command(label="Close tab", accelerator="Ctrl+W", command=self.close_current)
        m.add_command(label="Save output…", accelerator="Ctrl+S", command=self.save_output)
        m.add_separator()
        m.add_command(label="Quit", command=self.on_close)
        bar.add_cascade(label="File", menu=m)

        m = tk.Menu(bar, tearoff=0)
        m.add_command(label="Copy", command=cur(lambda t: t.copy()))
        m.add_command(label="Paste", command=cur(lambda t: t.on_paste()))
        m.add_command(label="Select all", command=cur(lambda t: t.text.tag_add("sel", "1.0", "end-1c")))
        m.add_separator()
        m.add_command(label="Find…", accelerator="Ctrl+F", command=self.show_find)
        m.add_command(label="Clear screen", accelerator="Ctrl+L", command=cur(lambda t: t.on_ctrl_l(None)))
        bar.add_cascade(label="Edit", menu=m)

        m = tk.Menu(bar, tearoff=0)
        self.theme_var = tk.StringVar(value=self.settings["theme"])
        for name in THEMES:
            m.add_radiobutton(label=name, variable=self.theme_var, value=name, command=self.change_theme)
        m.add_separator()
        m.add_command(label="Zoom in", accelerator="Ctrl++", command=lambda: self.zoom(1))
        m.add_command(label="Zoom out", accelerator="Ctrl+-", command=lambda: self.zoom(-1))
        m.add_command(label="Reset zoom", accelerator="Ctrl+0", command=self.zoom_reset)
        m.add_separator()
        self.top_var = tk.BooleanVar(value=self.settings["topmost"])
        m.add_checkbutton(label="Always on top", variable=self.top_var, command=self.change_topmost)
        m.add_command(label="Fullscreen", accelerator="F11", command=self.toggle_fullscreen)
        bar.add_cascade(label="View", menu=m)

        m = tk.Menu(bar, tearoff=0)
        m.add_command(label="Interrupt", accelerator="Ctrl+C", command=cur(lambda t: t.interrupt()))
        m.add_command(label="Send end-of-input", accelerator="Ctrl+D", command=cur(lambda t: t.send_eof()))
        m.add_command(label="Kill process", command=cur(lambda t: t.kill()))
        m.add_separator()
        m.add_command(label="Restart this session", command=cur(lambda t: t.restart()))
        bar.add_cascade(label="Terminal", menu=m)

        m = tk.Menu(bar, tearoff=0)
        self.opt_vars = {}
        for key, label in (("use_py", "Use this Python for python / pip"),
                           ("force_color", "Ask programs for colour output"),
                           ("show_time", "Show how long slow commands took"),
                           ("beep_long", "Beep after commands over 10 seconds")):
            v = self.opt_vars[key] = tk.BooleanVar(value=self.settings[key])
            m.add_checkbutton(label=label, variable=v, command=lambda k=key: self.change_option(k))
        bar.add_cascade(label="Settings", menu=m)

        m = tk.Menu(bar, tearoff=0)
        m.add_command(label="Commands and shortcuts", command=lambda: messagebox.showinfo("PyTk Terminal", HELP_TEXT))
        bar.add_cascade(label="Help", menu=m)
        r.config(menu=bar)

    def change_theme(self):
        self.settings["theme"] = self.theme_var.get()
        self.save_settings()
        self.apply_theme()

    def change_option(self, key):
        self.settings[key] = self.opt_vars[key].get()
        self.save_settings()

    def change_topmost(self):
        self.settings["topmost"] = self.top_var.get()
        self.root.attributes("-topmost", self.settings["topmost"])
        self.save_settings()

    def toggle_fullscreen(self):
        self.root.attributes("-fullscreen", not self.root.attributes("-fullscreen"))

    def zoom(self, d):
        size = max(6, min(40, self.settings["font_size"] + d))
        self.settings["font_size"] = size
        self.font.configure(size=size)
        self.bold_font.configure(size=size)
        self.save_settings()

    def zoom_reset(self):
        self.zoom(DEFAULTS["font_size"] - self.settings["font_size"])

    def save_output(self):
        t = self.current()
        if not t:
            return
        path = filedialog.asksaveasfilename(title="Save output", defaultextension=".txt",
                                            initialfile="terminal_output.txt",
                                            filetypes=[("Text", "*.txt"), ("All", "*.*")])
        if not path:
            return
        try:
            with open(path, "w", encoding="utf-8") as f:
                f.write(t.text.get("1.0", "end-1c"))
        except OSError as e:
            messagebox.showerror("PyTk Terminal", str(e))

    def apply_theme(self):
        th = THEMES[self.settings["theme"]]
        s = self.style
        s.theme_use("clam")
        self.root.configure(bg=th["chrome"])
        s.configure(".", background=th["chrome"], foreground=th["fg"], fieldbackground=th["bg"],
                    bordercolor=th["tab"], lightcolor=th["tab"], darkcolor=th["tab"], troughcolor=th["chrome"])
        s.configure("TNotebook", background=th["chrome"], borderwidth=0)
        s.configure("TNotebook.Tab", background=th["tab"], foreground=th["dim"], padding=(12, 4))
        s.map("TNotebook.Tab", background=[("selected", th["bg"])], foreground=[("selected", th["fg"])])
        s.configure("Status.TLabel", background=th["chrome"], foreground=th["dim"])
        s.configure("Run.TLabel", background=th["chrome"], foreground=th["user"])
        s.configure("Tool.TButton", background=th["tab"], foreground=th["fg"], padding=(4, 1))
        s.map("Tool.TButton", background=[("active", th["sel"])])
        s.configure("TEntry", fieldbackground=th["bg"], foreground=th["fg"], insertcolor=th["fg"])
        s.configure("Vertical.TScrollbar", background=th["tab"], troughcolor=th["bg"],
                    arrowcolor=th["fg"], bordercolor=th["bg"])
        for t in self.tabs():
            t.apply_theme()


def main():
    if IS_WIN:
        try:
            import ctypes
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:
            pass
    root = tk.Tk()
    App(root)
    root.mainloop()


if __name__ == "__main__":
    main()
