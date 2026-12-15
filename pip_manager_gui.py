"""Python Module Manager (window version).

Run it with:  python pip_manager_gui.py   (or press F5 in IDLE)

Features: dark/light theme, 4 languages, tabs (submenus), hover help text,
spinner + live timer, Cancel button (or Esc), clear output (Ctrl+L),
"did you mean...?" name suggestions, sound when a job finishes, saved
settings, a summary report after batch jobs, and installing the missing
imports of any .py script.
"""

import ast
import difflib
import importlib.util
import json
import os
import queue
import re
import subprocess
import sys
import threading
import time
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

NO_WINDOW = {"creationflags": subprocess.CREATE_NO_WINDOW} if sys.platform == "win32" else {}
SETTINGS_FILE = os.path.join(os.path.expanduser("~"), ".pip_manager_gui.json")
DEFAULTS = {"theme": "dark", "lang": "en", "sound": True}
LANGS = {"English": "en", "Español": "es", "Français": "fr", "Deutsch": "de"}
LANG_INDEX = {"en": 0, "es": 1, "fr": 2, "de": 3}

PALETTES = {
    "dark": dict(bg="#1e1e1e", fg="#e8e8e8", field="#2d2d2d", btn="#3a3a3a", btn_hi="#4a4a4a",
                 out="#121212", accent="#4c8bf5", dim="#9a9a9a", good="#3fb950", bad="#f85149"),
    "light": dict(bg="#f2f2f2", fg="#1b1b1b", field="#ffffff", btn="#e0e0e0", btn_hi="#d0d0d0",
                  out="#ffffff", accent="#2563eb", dim="#666666", good="#1a7f37", bad="#cf222e"),
}

# Import name -> PyPI name, for modules where they differ
IMPORT_TO_PYPI = {
    "cv2": "opencv-python", "PIL": "pillow", "yaml": "pyyaml", "sklearn": "scikit-learn",
    "skimage": "scikit-image", "bs4": "beautifulsoup4", "dateutil": "python-dateutil",
    "dotenv": "python-dotenv", "serial": "pyserial", "Crypto": "pycryptodome",
    "discord": "discord.py", "git": "GitPython", "OpenSSL": "pyopenssl", "attr": "attrs",
    "jwt": "PyJWT", "docx": "python-docx", "pptx": "python-pptx", "fitz": "PyMuPDF",
    "win32api": "pywin32", "win32com": "pywin32", "win32gui": "pywin32", "PyQt5": "PyQt5",
    "magic": "python-magic", "usb": "pyusb", "zmq": "pyzmq", "wx": "wxPython",
}


def canon(name):
    return re.sub(r"[-_.]+", "-", name).lower()


POPULAR = {canon(x) for x in (
    "requests numpy pandas matplotlib scipy flask django fastapi pillow pygame beautifulsoup4 "
    "selenium pytest tensorflow torch scikit-learn opencv-python pyinstaller openpyxl sqlalchemy "
    "aiohttp httpx rich click tqdm pydantic pyyaml jinja2 lxml psutil pyqt5 pyside6 customtkinter "
    "discord.py colorama setuptools wheel virtualenv black pylint flake8 numba seaborn plotly "
    "streamlit python-dotenv pyserial pyautogui pynput keyboard pyperclip yt-dlp pygame-ce"
).split()}

# key: (English, Español, Français, Deutsch)
S = {
    "title": ("Python Module Manager", "Gestor de módulos de Python", "Gestionnaire de modules Python", "Python-Modulverwaltung"),
    "modules": ("Module(s):", "Módulo(s):", "Module(s) :", "Modul(e):"),
    "tab_install": ("Install", "Instalar", "Installer", "Installieren"),
    "tab_manage": ("Manage", "Gestionar", "Gérer", "Verwalten"),
    "tab_info": ("Info", "Info", "Infos", "Info"),
    "tab_settings": ("Settings", "Ajustes", "Réglages", "Einstellungen"),
    "install": ("Install", "Instalar", "Installer", "Installieren"),
    "update": ("Update", "Actualizar", "Mettre à jour", "Aktualisieren"),
    "reinstall": ("Reinstall", "Reinstalar", "Réinstaller", "Neu installieren"),
    "scan": ("Install missing imports from a script…", "Instalar importaciones que faltan de un script…",
             "Installer les imports manquants d'un script…", "Fehlende Importe eines Skripts installieren…"),
    "uninstall": ("Uninstall", "Desinstalar", "Désinstaller", "Deinstallieren"),
    "update_all": ("Update ALL outdated", "Actualizar TODOS los desactualizados", "Tout mettre à jour", "ALLE veralteten aktualisieren"),
    "req_export": ("Export requirements…", "Exportar requirements…", "Exporter requirements…", "Requirements exportieren…"),
    "req_install": ("Install from requirements…", "Instalar desde requirements…", "Installer depuis requirements…", "Aus Requirements installieren…"),
    "upgrade_pip": ("Upgrade pip itself", "Actualizar pip", "Mettre à jour pip", "pip selbst aktualisieren"),
    "list": ("List installed", "Listar instalados", "Lister les modules", "Installierte anzeigen"),
    "show": ("Show module info", "Ver info del módulo", "Infos sur le module", "Modulinfo anzeigen"),
    "check": ("Check dependencies", "Comprobar dependencias", "Vérifier les dépendances", "Abhängigkeiten prüfen"),
    "h_install": ("Install the modules typed above.", "Instala los módulos escritos arriba.",
                  "Installe les modules saisis ci-dessus.", "Installiert die oben eingegebenen Module."),
    "h_update": ("Upgrade the typed modules to their latest version.", "Actualiza los módulos escritos a su última versión.",
                 "Met à jour les modules saisis vers leur dernière version.", "Aktualisiert die Module auf die neueste Version."),
    "h_reinstall": ("Uninstall, then install the typed modules again.", "Desinstala y vuelve a instalar los módulos escritos.",
                    "Désinstalle puis réinstalle les modules saisis.", "Deinstalliert und installiert die Module erneut."),
    "h_scan": ("Pick a .py file and install any modules it imports that are missing.",
               "Elige un archivo .py e instala los módulos que importa y faltan.",
               "Choisissez un fichier .py et installez les modules importés manquants.",
               "Wählt eine .py-Datei und installiert fehlende importierte Module."),
    "h_uninstall": ("Remove the typed modules (asks first).", "Elimina los módulos escritos (pregunta antes).",
                    "Supprime les modules saisis (demande confirmation).", "Entfernt die Module (fragt vorher nach)."),
    "h_update_all": ("Find every outdated module and upgrade them.", "Busca todos los módulos desactualizados y los actualiza.",
                     "Trouve tous les modules obsolètes et les met à jour.", "Sucht alle veralteten Module und aktualisiert sie."),
    "h_req_export": ("Save all installed modules to a requirements file.", "Guarda todos los módulos instalados en un archivo requirements.",
                     "Enregistre tous les modules installés dans un fichier requirements.", "Speichert alle installierten Module in einer Requirements-Datei."),
    "h_req_install": ("Install everything listed in a requirements file.", "Instala todo lo que aparece en un archivo requirements.",
                      "Installe tout ce qui figure dans un fichier requirements.", "Installiert alles aus einer Requirements-Datei."),
    "h_upgrade_pip": ("Upgrade pip to the latest version.", "Actualiza pip a la última versión.",
                      "Met pip à jour vers la dernière version.", "Aktualisiert pip auf die neueste Version."),
    "h_list": ("Show every installed module and its version.", "Muestra todos los módulos instalados y su versión.",
               "Affiche tous les modules installés et leur version.", "Zeigt alle installierten Module mit Version."),
    "h_show": ("Show version, location and dependencies of the typed modules.", "Muestra versión, ubicación y dependencias de los módulos escritos.",
               "Affiche version, emplacement et dépendances des modules saisis.", "Zeigt Version, Ort und Abhängigkeiten der Module."),
    "h_check": ("Look for missing or conflicting dependencies.", "Busca dependencias que faltan o entran en conflicto.",
                "Recherche les dépendances manquantes ou en conflit.", "Sucht fehlende oder widersprüchliche Abhängigkeiten."),
    "h_cancel": ("Stop the running job (Esc).", "Detiene la tarea en curso (Esc).", "Arrête la tâche en cours (Échap).", "Stoppt die laufende Aufgabe (Esc)."),
    "h_clear": ("Clear the output area (Ctrl+L).", "Limpia el área de salida (Ctrl+L).", "Efface la zone de sortie (Ctrl+L).", "Leert den Ausgabebereich (Strg+L)."),
    "h_default": ("Hover over a button to see what it does.", "Pasa el ratón sobre un botón para ver qué hace.",
                  "Survolez un bouton pour voir son rôle.", "Fahre über eine Schaltfläche, um die Funktion zu sehen."),
    "cancel": ("Cancel", "Cancelar", "Annuler", "Abbrechen"),
    "clear": ("Clear", "Limpiar", "Effacer", "Leeren"),
    "ready": ("Ready.", "Listo.", "Prêt.", "Bereit."),
    "step": ("Step {i}/{n}: {name}", "Paso {i}/{n}: {name}", "Étape {i}/{n} : {name}", "Schritt {i}/{n}: {name}"),
    "checking": ("Checking for outdated modules…", "Buscando módulos desactualizados…", "Recherche des modules obsolètes…", "Suche nach veralteten Modulen…"),
    "theme": ("Theme", "Tema", "Thème", "Design"),
    "dark": ("Dark", "Oscuro", "Sombre", "Dunkel"),
    "light": ("Light", "Claro", "Clair", "Hell"),
    "language": ("Language", "Idioma", "Langue", "Sprache"),
    "sound": ("Beep when a job finishes", "Sonar al terminar una tarea", "Bip à la fin d'une tâche", "Signalton nach Abschluss"),
    "need_modules": ("Type at least one module name first.", "Escribe primero al menos un módulo.",
                     "Saisissez d'abord au moins un module.", "Gib zuerst mindestens ein Modul ein."),
    "did_you_mean": ("'{a}' wasn't found. Did you mean '{b}'?\n\nYes = use '{b}'\nNo = keep '{a}'\nCancel = stop",
                     "No se encontró '{a}'. ¿Quisiste decir '{b}'?\n\nSí = usar '{b}'\nNo = mantener '{a}'\nCancelar = detener",
                     "« {a} » est introuvable. Vouliez-vous dire « {b} » ?\n\nOui = utiliser « {b} »\nNon = garder « {a} »\nAnnuler = arrêter",
                     "'{a}' wurde nicht gefunden. Meintest du '{b}'?\n\nJa = '{b}' verwenden\nNein = '{a}' behalten\nAbbrechen = stoppen"),
    "confirm_uninstall": ("Really uninstall: {m}?", "¿Desinstalar de verdad: {m}?", "Vraiment désinstaller : {m} ?", "Wirklich deinstallieren: {m}?"),
    "confirm_update_all": ("Update {n} outdated modules?\n\n{m}", "¿Actualizar {n} módulos desactualizados?\n\n{m}",
                           "Mettre à jour {n} modules obsolètes ?\n\n{m}", "{n} veraltete Module aktualisieren?\n\n{m}"),
    "all_up_to_date": ("Everything is up to date.", "Todo está actualizado.", "Tout est à jour.", "Alles ist aktuell."),
    "summary": ("Summary", "Resumen", "Résumé", "Zusammenfassung"),
    "ok": ("OK", "OK", "OK", "OK"),
    "failed": ("FAILED", "ERROR", "ÉCHEC", "FEHLER"),
    "skipped": ("skipped", "omitido", "ignoré", "übersprungen"),
    "total": ("Total time", "Tiempo total", "Temps total", "Gesamtzeit"),
    "done_ok": ("Done in {s}s", "Listo en {s} s", "Terminé en {s} s", "Fertig in {s} s"),
    "done_fail": ("Finished with errors ({s}s)", "Terminó con errores ({s} s)", "Terminé avec des erreurs ({s} s)", "Mit Fehlern beendet ({s} s)"),
    "cancelled": ("Cancelled.", "Cancelado.", "Annulé.", "Abgebrochen."),
    "scan_none": ("No missing modules found.", "No faltan módulos.", "Aucun module manquant.", "Keine fehlenden Module gefunden."),
    "scan_confirm": ("Missing modules found:\n\n{m}\n\nInstall them?", "Módulos que faltan:\n\n{m}\n\n¿Instalarlos?",
                     "Modules manquants :\n\n{m}\n\nLes installer ?", "Fehlende Module:\n\n{m}\n\nInstallieren?"),
    "saved": ("Saved {n} package(s) to {p}", "Guardados {n} paquete(s) en {p}",
              "{n} paquet(s) enregistré(s) dans {p}", "{n} Paket(e) gespeichert in {p}"),
    "read_error": ("Could not read the file: {e}", "No se pudo leer el archivo: {e}",
                   "Impossible de lire le fichier : {e}", "Datei konnte nicht gelesen werden: {e}"),
    "pick_script": ("Choose a Python script", "Elige un script de Python", "Choisissez un script Python", "Python-Skript wählen"),
    "pick_req": ("Choose a requirements file", "Elige un archivo requirements", "Choisissez un fichier requirements", "Requirements-Datei wählen"),
    "save_req": ("Save requirements file", "Guardar archivo requirements", "Enregistrer le fichier requirements", "Requirements-Datei speichern"),
}


def load_settings():
    settings = dict(DEFAULTS)
    try:
        with open(SETTINGS_FILE, encoding="utf-8") as f:
            data = json.load(f)
        for key in DEFAULTS:
            if key in data:
                settings[key] = data[key]
    except (OSError, ValueError):
        pass
    if settings["lang"] not in LANG_INDEX:
        settings["lang"] = "en"
    if settings["theme"] not in PALETTES:
        settings["theme"] = "dark"
    return settings


class App:
    def __init__(self, root):
        self.root = root
        self.s = load_settings()
        self.q = queue.Queue()
        self.busy = False
        self.cancelled = False
        self.proc = None
        self.t0 = 0.0
        self.installed = set()
        self.status_text = ""
        self.action_btns = []
        self.style = ttk.Style(root)
        self.build_ui()
        root.bind("<Escape>", lambda e: self.cancel())
        root.bind("<Control-l>", lambda e: self.clear())
        self.poll()
        self.refresh_installed()

    # ---------- text / settings ----------
    def t(self, key):
        return S[key][LANG_INDEX[self.s["lang"]]]

    def save(self):
        try:
            with open(SETTINGS_FILE, "w", encoding="utf-8") as f:
                json.dump(self.s, f, indent=2)
        except OSError:
            pass

    def change_theme(self):
        self.s["theme"] = self.theme_var.get()
        self.save()
        self.apply_theme()

    def change_lang(self, event=None):
        self.s["lang"] = LANGS[self.lang_var.get()]
        self.save()
        self.root.after(10, self.build_ui)

    def change_sound(self):
        self.s["sound"] = self.sound_var.get()
        self.save()

    # ---------- UI ----------
    def build_ui(self):
        old_out = self.out.get("1.0", "end-1c") if hasattr(self, "out") else ""
        old_entry = self.entry.get() if hasattr(self, "entry") else ""
        old_tab = self.nb.index("current") if hasattr(self, "nb") else 0
        for w in self.root.winfo_children():
            w.destroy()
        self.action_btns = []
        self.root.title(self.t("title"))
        if not self.root.winfo_viewable():
            self.root.geometry("880x640")
            self.root.minsize(720, 520)

        m = ttk.Frame(self.root, padding=10)
        m.pack(fill="both", expand=True)
        m.columnconfigure(0, weight=1)
        m.rowconfigure(2, weight=1)

        top = ttk.Frame(m)
        top.grid(row=0, column=0, sticky="ew")
        ttk.Label(top, text=self.t("modules")).pack(side="left")
        self.entry = ttk.Entry(top)
        self.entry.pack(side="left", fill="x", expand=True, padx=(8, 0))
        self.entry.insert(0, old_entry)
        self.entry.bind("<Return>", lambda e: self.do_install())

        self.nb = ttk.Notebook(m)
        self.nb.grid(row=1, column=0, sticky="ew", pady=8)
        tabs = [
            ("tab_install", [("install", self.do_install), ("update", self.do_update),
                             ("reinstall", self.do_reinstall), ("scan", self.do_scan)]),
            ("tab_manage", [("uninstall", self.do_uninstall), ("update_all", self.do_update_all),
                            ("req_export", self.do_req_export), ("req_install", self.do_req_install),
                            ("upgrade_pip", self.do_upgrade_pip)]),
            ("tab_info", [("list", self.do_list), ("show", self.do_show), ("check", self.do_check)]),
        ]
        for tabkey, items in tabs:
            f = ttk.Frame(self.nb, padding=10)
            self.nb.add(f, text=self.t(tabkey))
            f.columnconfigure((0, 1), weight=1, uniform="c")
            for i, (key, cmd) in enumerate(items):
                self.button(f, key, cmd).grid(row=i // 2, column=i % 2, sticky="ew", padx=4, pady=4)

        sf = ttk.Frame(self.nb, padding=14)
        self.nb.add(sf, text=self.t("tab_settings"))
        ttk.Label(sf, text=self.t("theme")).grid(row=0, column=0, sticky="w")
        self.theme_var = tk.StringVar(value=self.s["theme"])
        for i, val in enumerate(("dark", "light")):
            ttk.Radiobutton(sf, text=self.t(val), value=val, variable=self.theme_var,
                            command=self.change_theme).grid(row=0, column=1 + i, padx=8, sticky="w")
        ttk.Label(sf, text=self.t("language")).grid(row=1, column=0, sticky="w")
        self.lang_var = tk.StringVar(value=next(n for n, c in LANGS.items() if c == self.s["lang"]))
        cb = ttk.Combobox(sf, textvariable=self.lang_var, values=list(LANGS), state="readonly", width=14)
        cb.grid(row=1, column=1, columnspan=2, sticky="w", padx=8, pady=8)
        cb.bind("<<ComboboxSelected>>", self.change_lang)
        self.sound_var = tk.BooleanVar(value=self.s["sound"])
        ttk.Checkbutton(sf, text=self.t("sound"), variable=self.sound_var,
                        command=self.change_sound).grid(row=2, column=0, columnspan=3, sticky="w", pady=4)
        try:
            self.nb.select(old_tab)
        except tk.TclError:
            pass

        of = ttk.Frame(m)
        of.grid(row=2, column=0, sticky="nsew")
        self.out = tk.Text(of, wrap="word", height=12, state="disabled", relief="flat",
                           font=("Consolas", 10), padx=8, pady=6)
        sb = ttk.Scrollbar(of, command=self.out.yview)
        self.out.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.out.pack(side="left", fill="both", expand=True)

        bar = ttk.Frame(m)
        bar.grid(row=3, column=0, sticky="ew", pady=(8, 0))
        self.progress = ttk.Progressbar(bar, mode="indeterminate", length=110)
        self.progress.pack(side="left")
        self.status_var = tk.StringVar(value=self.status_text or self.t("ready"))
        ttk.Label(bar, textvariable=self.status_var).pack(side="left", padx=10)
        self.clear_btn = ttk.Button(bar, text=self.t("clear"), command=self.clear)
        self.clear_btn.pack(side="right")
        self.cancel_btn = ttk.Button(bar, text=self.t("cancel"), command=self.cancel, state="disabled")
        self.cancel_btn.pack(side="right", padx=6)
        self.time_var = tk.StringVar()
        ttk.Label(bar, textvariable=self.time_var, style="Dim.TLabel").pack(side="right", padx=8)
        self.help_var = tk.StringVar(value=self.t("h_default"))
        ttk.Label(m, textvariable=self.help_var, style="Dim.TLabel").grid(row=4, column=0, sticky="w", pady=(6, 0))
        self.help(self.cancel_btn, "h_cancel")
        self.help(self.clear_btn, "h_clear")

        self.apply_theme()
        if old_out:
            self.put(old_out + "\n")
        self.set_busy_ui(self.busy)

    def button(self, parent, key, cmd):
        b = ttk.Button(parent, text=self.t(key), command=cmd)
        self.help(b, "h_" + key)
        self.action_btns.append(b)
        return b

    def help(self, widget, key):
        widget.bind("<Enter>", lambda e: self.help_var.set(self.t(key)))
        widget.bind("<Leave>", lambda e: self.help_var.set(self.t("h_default")))

    def apply_theme(self):
        p = PALETTES[self.s["theme"]]
        st = self.style
        st.theme_use("clam")
        self.root.configure(bg=p["bg"])
        st.configure(".", background=p["bg"], foreground=p["fg"], fieldbackground=p["field"],
                     bordercolor=p["btn"], lightcolor=p["btn"], darkcolor=p["btn"],
                     troughcolor=p["field"], focuscolor=p["accent"])
        st.configure("TButton", background=p["btn"], foreground=p["fg"], padding=(10, 5))
        st.map("TButton", background=[("active", p["btn_hi"]), ("disabled", p["bg"])],
               foreground=[("disabled", p["dim"])])
        st.configure("TNotebook", background=p["bg"], borderwidth=0)
        st.configure("TNotebook.Tab", background=p["btn"], foreground=p["fg"], padding=(14, 6))
        st.map("TNotebook.Tab", background=[("selected", p["accent"])], foreground=[("selected", "#ffffff")])
        st.configure("Dim.TLabel", foreground=p["dim"])
        st.configure("TEntry", fieldbackground=p["field"], foreground=p["fg"], insertcolor=p["fg"])
        st.configure("TCombobox", fieldbackground=p["field"], background=p["btn"],
                     foreground=p["fg"], arrowcolor=p["fg"])
        st.map("TCombobox", fieldbackground=[("readonly", p["field"])], foreground=[("readonly", p["fg"])])
        st.map("TRadiobutton", background=[("active", p["bg"])])
        st.map("TCheckbutton", background=[("active", p["bg"])])
        st.configure("Horizontal.TProgressbar", background=p["accent"], troughcolor=p["field"])
        st.configure("Vertical.TScrollbar", background=p["btn"], troughcolor=p["field"],
                     arrowcolor=p["fg"], bordercolor=p["bg"])
        self.root.option_add("*TCombobox*Listbox.background", p["field"])
        self.root.option_add("*TCombobox*Listbox.foreground", p["fg"])
        self.root.option_add("*TCombobox*Listbox.selectBackground", p["accent"])
        self.out.configure(bg=p["out"], fg=p["fg"], insertbackground=p["fg"])
        self.out.tag_configure("cmd", foreground=p["accent"])
        self.out.tag_configure("good", foreground=p["good"])
        self.out.tag_configure("bad", foreground=p["bad"])

    def put(self, text, tag=None):
        self.out.configure(state="normal")
        self.out.insert("end", text, *([tag] if tag else []))
        self.out.see("end")
        self.out.configure(state="disabled")

    def set_status(self, text):
        self.status_text = text
        self.status_var.set(text)

    def clear(self):
        self.out.configure(state="normal")
        self.out.delete("1.0", "end")
        self.out.configure(state="disabled")

    # ---------- busy state, timer, cancel ----------
    def begin(self):
        self.busy = True
        self.cancelled = False
        self.t0 = time.time()
        self.set_busy_ui(True)
        self.tick()

    def end(self):
        self.busy = False
        self.proc = None
        self.set_busy_ui(False)

    def set_busy_ui(self, flag):
        for b in self.action_btns:
            b.configure(state="disabled" if flag else "normal")
        self.cancel_btn.configure(state="normal" if flag else "disabled")
        if flag:
            self.progress.start(12)
        else:
            self.progress.stop()

    def tick(self):
        if self.busy:
            self.time_var.set(f"{time.time() - self.t0:.1f}s")
            self.root.after(100, self.tick)

    def cancel(self):
        if not self.busy:
            return
        self.cancelled = True
        p = self.proc
        if p and p.poll() is None:
            try:
                p.terminate()
            except OSError:
                pass
        self.set_status(self.t("cancelled"))

    def notify(self):
        if not self.s["sound"]:
            return
        try:
            import winsound
            winsound.MessageBeep()
        except ImportError:
            self.root.bell()

    # ---------- queue from worker threads ----------
    def poll(self):
        try:
            while True:
                item = self.q.get_nowait()
                kind = item[0]
                if kind == "out":
                    self.put(item[1], item[2])
                elif kind == "status":
                    self.set_status(item[1])
                elif kind == "done":
                    self.finish(*item[1:])
                elif kind == "call":
                    item[1]()
        except queue.Empty:
            pass
        self.root.after(50, self.poll)

    def finish(self, title, results, total):
        self.end()
        fails = sum(1 for r in results if r[1] == "fail")
        if len(results) > 1:
            self.put(f"\n==== {self.t('summary')}: {title} ====\n")
            width = max(len(r[0]) for r in results)
            words = {"ok": self.t("ok"), "fail": self.t("failed"), "skip": self.t("skipped")}
            tags = {"ok": "good", "fail": "bad", "skip": None}
            for name, status, secs in results:
                self.put(f"  {name.ljust(width)}  {words[status]}  ({secs:.1f}s)\n", tags[status])
            self.put(f"{self.t('total')}: {total:.1f}s\n")
        s = f"{total:.1f}"
        if self.cancelled:
            msg = self.t("cancelled")
        elif fails:
            msg = self.t("done_fail").format(s=s)
        else:
            msg = self.t("done_ok").format(s=s)
        self.set_status(msg)
        self.time_var.set(f"{total:.1f}s")
        self.notify()
        self.refresh_installed()

    # ---------- running pip ----------
    def pip(self, *args, capture=None):
        """Run pip with the same Python as this script (called from a worker thread)."""
        extra = ["--no-warn-script-location"] if args and args[0] == "install" else []
        cmd = [sys.executable, "-m", "pip", *args, *extra]
        self.q.put(("out", "\n> " + " ".join(cmd) + "\n", "cmd"))
        try:
            self.proc = subprocess.Popen(
                cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                stderr=subprocess.PIPE if capture is not None else subprocess.STDOUT,
                text=True, encoding="utf-8", errors="replace", bufsize=1, **NO_WINDOW)
        except OSError as e:
            self.q.put(("out", f"{e}\n", "bad"))
            return False
        for line in self.proc.stdout:
            if capture is None:
                self.q.put(("out", line, None))
            else:
                capture.append(line.rstrip("\n"))
        if capture is not None:
            err = self.proc.stderr.read()
            if err:
                self.q.put(("out", err, None))
        code = self.proc.wait()
        return code == 0 and not self.cancelled

    def run_job(self, title, steps):
        """steps: list of (name, pip-args-list or callable returning True/False)."""
        if self.busy:
            return
        self.begin()
        threading.Thread(target=self.worker, args=(title, steps), daemon=True).start()

    def worker(self, title, steps):
        start = time.time()
        results = []
        n = len(steps)
        for i, (name, action) in enumerate(steps, 1):
            if self.cancelled:
                results.append((name, "skip", 0.0))
                continue
            self.q.put(("status", self.t("step").format(i=i, n=n, name=name)))
            t0 = time.time()
            try:
                ok = action() if callable(action) else self.pip(*action)
            except Exception as e:  # keep the window alive whatever happens
                self.q.put(("out", f"{e}\n", "bad"))
                ok = False
            status = "ok" if ok else ("skip" if self.cancelled else "fail")
            results.append((name, status, time.time() - t0))
        self.q.put(("done", title, results, time.time() - start))

    def refresh_installed(self):
        def work():
            try:
                r = subprocess.run([sys.executable, "-m", "pip", "list", "--format=json"],
                                   stdin=subprocess.DEVNULL, capture_output=True, text=True,
                                   encoding="utf-8", errors="replace", **NO_WINDOW)
                self.installed = {canon(p["name"]) for p in json.loads(r.stdout)}
            except (ValueError, OSError, KeyError):
                pass
        threading.Thread(target=work, daemon=True).start()

    # ---------- reading the module box + "did you mean" ----------
    def suggest(self, spec):
        """Return the (possibly corrected) spec, or None if the user cancelled."""
        m = re.match(r"[A-Za-z0-9][A-Za-z0-9._-]*", spec)
        if not m or re.search(r"[/\\:@]", spec):
            return spec  # URLs, paths, etc.
        base = m.group(0)
        rest = spec[len(base):]
        known = self.installed | POPULAR
        if canon(base) in known:
            return spec
        close = difflib.get_close_matches(canon(base), list(known), n=1, cutoff=0.8)
        if not close:
            return spec
        answer = messagebox.askyesnocancel(self.t("title"), self.t("did_you_mean").format(a=base, b=close[0]))
        if answer is None:
            return None
        return close[0] + rest if answer else spec

    def get_mods(self):
        if self.busy:
            return None
        mods = self.entry.get().split()
        if not mods:
            self.set_status(self.t("need_modules"))
            self.root.bell()
            return None
        fixed = []
        for spec in mods:
            new = self.suggest(spec)
            if new is None:
                self.set_status(self.t("cancelled"))
                return None
            fixed.append(new)
        self.entry.delete(0, "end")
        self.entry.insert(0, " ".join(fixed))
        return fixed

    # ---------- actions ----------
    def do_install(self):
        mods = self.get_mods()
        if mods:
            self.run_job(self.t("install"), [(m, ["install", m]) for m in mods])

    def do_update(self):
        mods = self.get_mods()
        if mods:
            self.run_job(self.t("update"), [(m, ["install", "--upgrade", m]) for m in mods])

    def do_reinstall(self):
        mods = self.get_mods()
        if not mods:
            return

        def again(m):
            self.pip("uninstall", "-y", m)
            return self.pip("install", m)

        self.run_job(self.t("reinstall"), [(m, lambda m=m: again(m)) for m in mods])

    def do_uninstall(self):
        mods = self.get_mods()
        if not mods:
            return
        if messagebox.askyesno(self.t("title"), self.t("confirm_uninstall").format(m=", ".join(mods))):
            self.run_job(self.t("uninstall"), [(m, ["uninstall", "-y", m]) for m in mods])
        else:
            self.set_status(self.t("cancelled"))

    def do_show(self):
        mods = self.get_mods()
        if mods:
            self.run_job(self.t("show"), [(", ".join(mods), ["show", *mods])])

    def do_list(self):
        self.run_job(self.t("list"), [("pip list", ["list"])])

    def do_check(self):
        self.run_job(self.t("check"), [("pip check", ["check"])])

    def do_upgrade_pip(self):
        self.run_job(self.t("upgrade_pip"), [("pip", ["install", "--upgrade", "pip"])])

    def do_update_all(self):
        if self.busy:
            return
        self.begin()
        self.set_status(self.t("checking"))

        def work():
            names = []
            try:
                r = subprocess.run([sys.executable, "-m", "pip", "list", "--outdated", "--format=json"],
                                   stdin=subprocess.DEVNULL, capture_output=True, text=True,
                                   encoding="utf-8", errors="replace", **NO_WINDOW)
                names = [p["name"] for p in json.loads(r.stdout)]
            except (ValueError, OSError, KeyError):
                pass
            self.q.put(("call", lambda: self.after_outdated(names)))

        threading.Thread(target=work, daemon=True).start()

    def after_outdated(self, names):
        was_cancelled = self.cancelled
        self.end()
        if was_cancelled:
            self.set_status(self.t("cancelled"))
            return
        if not names:
            self.put(self.t("all_up_to_date") + "\n", "good")
            self.set_status(self.t("all_up_to_date"))
            return
        shown = ", ".join(names[:15]) + ("…" if len(names) > 15 else "")
        if messagebox.askyesno(self.t("title"), self.t("confirm_update_all").format(n=len(names), m=shown)):
            self.run_job(self.t("update_all"), [(n, ["install", "--upgrade", n]) for n in names])
        else:
            self.set_status(self.t("cancelled"))

    def do_req_export(self):
        if self.busy:
            return
        path = filedialog.asksaveasfilename(title=self.t("save_req"), defaultextension=".txt",
                                            initialfile="requirements.txt",
                                            filetypes=[("Text", "*.txt"), ("All", "*.*")])
        if not path:
            self.set_status(self.t("cancelled"))
            return
        self.run_job(self.t("req_export"), [(os.path.basename(path), lambda: self.export_req(path))])

    def export_req(self, path):
        lines = []
        if not self.pip("freeze", capture=lines):
            return False
        try:
            with open(path, "w", encoding="utf-8") as f:
                f.write("\n".join(lines) + "\n")
        except OSError as e:
            self.q.put(("out", f"{e}\n", "bad"))
            return False
        self.q.put(("out", self.t("saved").format(n=len(lines), p=os.path.abspath(path)) + "\n", "good"))
        return True

    def do_req_install(self):
        if self.busy:
            return
        path = filedialog.askopenfilename(title=self.t("pick_req"),
                                          filetypes=[("Requirements", "*.txt"), ("All", "*.*")])
        if not path:
            self.set_status(self.t("cancelled"))
            return
        self.run_job(self.t("req_install"), [(os.path.basename(path), ["install", "-r", path])])

    def find_missing(self, path):
        """Return import names used by the script that aren't installed."""
        with open(path, encoding="utf-8", errors="replace") as f:
            tree = ast.parse(f.read())
        names = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                names.update(a.name.split(".")[0] for a in node.names)
            elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                names.add(node.module.split(".")[0])
        folder = os.path.dirname(path) or "."
        local = {os.path.splitext(x)[0] for x in os.listdir(folder)}
        stdlib = getattr(sys, "stdlib_module_names", ())
        missing = []
        for n in sorted(names):
            if n in stdlib or n in local:
                continue
            try:
                if importlib.util.find_spec(n) is None:
                    missing.append(n)
            except (ImportError, ValueError):
                continue
        return missing

    def do_scan(self):
        if self.busy:
            return
        path = filedialog.askopenfilename(title=self.t("pick_script"),
                                          filetypes=[("Python", "*.py *.pyw"), ("All", "*.*")])
        if not path:
            self.set_status(self.t("cancelled"))
            return
        try:
            missing = self.find_missing(path)
        except (OSError, SyntaxError, ValueError) as e:
            self.put(self.t("read_error").format(e=e) + "\n", "bad")
            return
        if not missing:
            self.put(self.t("scan_none") + "\n", "good")
            self.set_status(self.t("scan_none"))
            return
        pairs = [(IMPORT_TO_PYPI.get(n, n), n) for n in missing]
        text = "\n".join(p if p == n else f"{p}  (import {n})" for p, n in pairs)
        if messagebox.askyesno(self.t("title"), self.t("scan_confirm").format(m=text)):
            self.run_job(self.t("scan").rstrip("…"), [(p, ["install", p]) for p, _ in pairs])
        else:
            self.set_status(self.t("cancelled"))


def main():
    if sys.platform == "win32":
        try:
            import ctypes
            ctypes.windll.shcore.SetProcessDpiAwareness(1)  # crisp text on high-DPI screens
        except Exception:
            pass
    root = tk.Tk()
    App(root)
    root.mainloop()


if __name__ == "__main__":
    main()
