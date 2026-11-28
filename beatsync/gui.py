"""BeatSync – interfaccia grafica (tkinter, incluso in Python).

Avvio:  py -m beatsync.gui     (oppure doppio clic su "Avvia BeatSync.bat")
"""
import os
import queue
import shutil
import sys
import threading
import time
import traceback

import tkinter as tk
from tkinter import filedialog, messagebox, ttk

import numpy as np

from .audio_io import AUDIO_EXT, find_tool
from .player import Player
from .session import DEFAULT_MAX_BPM, DEFAULT_MIN_BPM, Settings, Track
from .warp import resolve_engine, rubberband_available
from .waveform import Peaks

# ------------------------------------------------------------------ aspetto
C = dict(
    bg="#121419", panel="#1b1e25", panel2="#252a33", line="#2e3440",
    fg="#e8eaed", dim="#8a93a3", accent="#ff8a3d", accent2="#ffb37a",
    wave="#4d8dff", wave_low="#ff8a3d", beat="#4a5363", down="#ffd166",
    play="#ffffff", red="#ff5c5c", green="#3ddc97", sel="#2d5fd3",
)
WIN = sys.platform.startswith("win")
FAMILY = "Segoe UI" if WIN else ("Helvetica" if sys.platform == "darwin" else "DejaVu Sans")
F = (FAMILY, 10)
F_SMALL = (FAMILY, 9)
F_BOLD = (FAMILY, 10, "bold")
F_BIG = (FAMILY, 24, "bold")
F_MONO = ("Consolas" if WIN else "DejaVu Sans Mono", 9)

ROUND_OPTS = [("1 BPM", 1.0), ("0,5 BPM", 0.5), ("0,1 BPM", 0.1), ("nessuno", 0.0)]
INTRO_OPTS = [("automatico", "auto"), ("completa la battuta", "pad"), ("taglia", "cut")]
BITS_OPTS = [("16 bit", 16), ("24 bit", 24), ("32 bit float", 32)]
FORMAT_OPTS = [("WAV", "wav"), ("AIFF", "aiff"), ("FLAC", "flac"), ("MP3 320k", "mp3")]
PITCH_OPTS = [("mantieni intonazione", True), ("come un giradischi", False)]
ENGINE_OPTS = [("Trasparente (consigliato)", "auto"), ("Rubber Band", "rubberband"),
               ("WSOLA", "wsola")]


def _label_of(opts, value):
    for lab, v in opts:
        if v == value:
            return lab
    return opts[0][0]


def _value_of(opts, label):
    for lab, v in opts:
        if lab == label:
            return v
    return opts[0][1]


def fmt_time(t):
    sign = "-" if t < 0 else ""
    t = abs(t)
    return f"{sign}{int(t // 60)}:{t % 60:04.1f}"


# ------------------------------------------------------------------ app
class App:
    def __init__(self, root):
        self.root = root
        root.title("BeatSync – griglia e sincronizzazione")
        root.configure(bg=C["bg"])
        root.report_callback_exception = self._on_tk_error

        self.tracks = []
        self.cur = None
        self.defaults = Settings()
        self.view = [0.0, 10.0]
        self.cursor = 0.0
        self.follow = True
        self.player = Player()
        self.play_track = None
        self.play_synced = False

        self.jobs = queue.Queue()
        self.ui_q = queue.Queue()
        self._pending_keys = set()
        self._active = 0
        self._batch = None              # (fatti, totale) per la barra di avanzamento
        self._drag = None               # battito che si sta trascinando
        self._an_done = self._an_total = 0
        self._loading_vars = False
        self._settings_after = None
        self._redraw_after = None
        self._drag_overview = False
        self._job_label, self._job_t0 = "", None

        try:
            self.k = max(1.0, float(root.winfo_fpixels("1i")) / 96.0)  # 1.25, 1.5 con zoom Windows
        except Exception:
            self.k = 1.0
        try:
            sw, sh = root.winfo_screenwidth(), root.winfo_screenheight()
        except Exception:
            sw, sh = 1920, 1080
        w, h = self.px(1360), self.px(840)
        root.minsize(min(self.px(1000), sw - 40), min(self.px(640), sh - 80))
        if w > sw - 40 or h > sh - 80:
            root.geometry(f"{sw - 40}x{sh - 80}+10+10")
            if WIN:
                try:
                    root.state("zoomed")       # schermo piccolo: finestra massimizzata
                except tk.TclError:
                    pass
        else:
            root.geometry(f"{w}x{h}")
        self._style()
        self._build()
        self._bind()
        threading.Thread(target=self._worker, daemon=True).start()
        self.root.after(40, self._tick)
        self.schedule_redraw()
        self._log("Pronto. Apri uno o più brani per iniziare.")
        if not find_tool("ffmpeg"):
            self._log("⚠ ffmpeg non trovato: posso aprire solo file WAV. "
                      "Per MP3/FLAC: winget install ffmpeg (poi riavvia).")
        if not self.player.available:
            self._log("⚠ Nessun motore audio per l'ascolto trovato.")

    # ============================================================ stile
    def _style(self):
        st = ttk.Style(self.root)
        try:
            st.theme_use("clam")
        except tk.TclError:
            pass
        st.configure(".", background=C["panel"], foreground=C["fg"], font=F,
                     fieldbackground=C["panel2"], bordercolor=C["line"],
                     lightcolor=C["panel2"], darkcolor=C["panel"],
                     troughcolor=C["panel2"], focuscolor=C["accent"])
        st.configure("TFrame", background=C["panel"])
        st.configure("Bg.TFrame", background=C["bg"])
        st.configure("TLabel", background=C["panel"], foreground=C["fg"])
        st.configure("Dim.TLabel", foreground=C["dim"], font=F_SMALL)
        st.configure("Big.TLabel", foreground=C["accent"], font=F_BIG, background=C["bg"])
        st.configure("Title.TLabel", font=(FAMILY, 13, "bold"), background=C["bg"])
        st.configure("Sub.TLabel", foreground=C["dim"], background=C["bg"])
        st.configure("Warn.TLabel", foreground=C["red"], font=F_SMALL)
        st.configure("Val.TLabel", font=F_BOLD)
        st.configure("TLabelframe", background=C["panel"], bordercolor=C["line"])
        st.configure("TLabelframe.Label", background=C["panel"], foreground=C["accent2"],
                     font=F_BOLD)
        st.configure("TButton", background=C["panel2"], foreground=C["fg"], padding=(10, 5),
                     borderwidth=1)
        st.map("TButton", background=[("active", C["line"]), ("disabled", C["panel"])],
               foreground=[("disabled", C["dim"])])
        st.configure("Accent.TButton", background=C["accent"], foreground="#1a1a1a",
                     font=F_BOLD)
        st.map("Accent.TButton", background=[("active", C["accent2"])])
        st.configure("TCheckbutton", background=C["panel"], foreground=C["fg"])
        st.map("TCheckbutton", background=[("active", C["panel"])])
        st.configure("TRadiobutton", background=C["panel"], foreground=C["fg"])
        st.map("TRadiobutton", background=[("active", C["panel"])])
        st.configure("Toolbutton", background=C["panel2"], foreground=C["fg"],
                     padding=(12, 5), anchor="center")
        st.map("Toolbutton", background=[("selected", C["sel"]), ("active", C["line"])],
               foreground=[("selected", "#ffffff")])
        st.configure("TCombobox", fieldbackground=C["panel2"], background=C["panel2"],
                     foreground=C["fg"], arrowcolor=C["fg"])
        st.map("TCombobox", fieldbackground=[("readonly", C["panel2"])],
               foreground=[("readonly", C["fg"])])
        st.configure("TSpinbox", fieldbackground=C["panel2"], foreground=C["fg"],
                     arrowcolor=C["fg"], background=C["panel2"])
        st.configure("TEntry", fieldbackground=C["panel2"], foreground=C["fg"],
                     insertcolor=C["fg"])
        st.configure("TNotebook", background=C["panel"], borderwidth=0)
        st.configure("TNotebook.Tab", background=C["panel2"], foreground=C["dim"],
                     padding=(14, 5))
        st.map("TNotebook.Tab", background=[("selected", C["panel"])],
               foreground=[("selected", C["accent2"])])
        st.configure("Horizontal.TScale", background=C["panel"], troughcolor=C["panel2"])
        st.configure("Horizontal.TProgressbar", background=C["accent"],
                     troughcolor=C["panel2"])
        self.root.option_add("*TCombobox*Listbox.background", C["panel2"])
        self.root.option_add("*TCombobox*Listbox.foreground", C["fg"])
        self.root.option_add("*TCombobox*Listbox.selectBackground", C["sel"])
        self.root.option_add("*TCombobox*Listbox.font", F)

    # ============================================================ layout
    def _build(self):
        r = self.root
        # ---------------- barra strumenti
        tb = ttk.Frame(r, padding=(8, 6))
        tb.pack(side="top", fill="x")
        ttk.Button(tb, text="📂  Apri brani", command=self.open_files,
                   style="Accent.TButton").pack(side="left")
        ttk.Button(tb, text="Apri cartella", command=self.open_folder).pack(side="left", padx=(6, 0))
        ttk.Button(tb, text="Rimuovi", command=self.remove_track).pack(side="left", padx=(6, 0))
        self._sep(tb)
        self.btn_play = ttk.Button(tb, text="▶  Ascolta", width=11, command=self.toggle_play)
        self.btn_play.pack(side="left")
        self.v_fx = tk.BooleanVar(value=False)
        self.v_metro = tk.BooleanVar(value=False)
        ttk.Checkbutton(tb, text="✨ Effetti", variable=self.v_fx,
                        style="Toolbutton").pack(side="left", padx=(8, 0))
        ttk.Checkbutton(tb, text="Metronomo", variable=self.v_metro,
                        command=self._metro_changed).pack(side="left", padx=(8, 0))
        self.v_follow = tk.BooleanVar(value=True)
        ttk.Checkbutton(tb, text="Segui", variable=self.v_follow).pack(side="left", padx=(6, 0))
        self._sep(tb)
        self.v_synced = tk.BooleanVar(value=False)
        ttk.Radiobutton(tb, text="Originale", value=False, variable=self.v_synced,
                        style="Toolbutton", command=self._view_changed).pack(side="left")
        ttk.Radiobutton(tb, text="Sincronizzato", value=True, variable=self.v_synced,
                        style="Toolbutton", command=self._view_changed).pack(side="left")
        self._sep(tb)
        ttk.Button(tb, text="－", width=3, command=lambda: self.zoom(1.6)).pack(side="left")
        ttk.Button(tb, text="＋", width=3, command=lambda: self.zoom(1 / 1.6)).pack(side="left", padx=(4, 0))
        ttk.Button(tb, text="8 battute", command=self.zoom_bars).pack(side="left", padx=(4, 0))
        ttk.Button(tb, text="Tutto", command=self.zoom_all).pack(side="left", padx=(4, 0))
        self._sep(tb)
        ttk.Button(tb, text="💾  Esporta", command=self.export_current,
                   style="Accent.TButton").pack(side="left")
        ttk.Button(tb, text="Esporta tutti", command=self.export_all).pack(side="left", padx=(6, 0))
        ttk.Button(tb, text="?", width=3, command=self.show_help).pack(side="right")
        self.btn_update = ttk.Button(tb, text="", style="Accent.TButton")   # nuova versione
        self.v_status = tk.StringVar(value="")
        ttk.Label(tb, textvariable=self.v_status, style="Dim.TLabel").pack(side="right", padx=8)
        self.progress = ttk.Progressbar(tb, mode="indeterminate", length=120)
        self.progress.pack(side="right")

        # ---------------- corpo: lista | centro | impostazioni
        body = ttk.Frame(r, style="Bg.TFrame")
        body.pack(side="top", fill="both", expand=True)

        left = ttk.Frame(body, padding=(8, 4, 4, 8), width=self.px(240))
        left.pack(side="left", fill="y")
        left.pack_propagate(False)
        ttk.Label(left, text="BRANI", style="Dim.TLabel").pack(anchor="w", pady=(0, 4))
        self.lst = tk.Listbox(left, bg=C["panel2"], fg=C["fg"], selectbackground=C["sel"],
                              selectforeground="#ffffff", highlightthickness=0, bd=0,
                              activestyle="none", font=F, exportselection=False)
        self.lst.pack(fill="both", expand=True)
        self.lst.bind("<<ListboxSelect>>", lambda e: self._on_select())
        ttk.Label(left, text="● pronto   ⚠ avvisi   ✓ esportato\n✗ errore   … in analisi",
                  style="Dim.TLabel", justify="left").pack(anchor="w", pady=(6, 0))

        right = ttk.Frame(body, padding=(4, 4, 8, 8))
        right.pack(side="right", fill="y")
        self._build_settings(right)
        # larghezza = quella richiesta dal contenuto (con margine), poi bloccata
        r.update_idletasks()
        need = max(self.px(310), right.winfo_reqwidth() + self.px(12))
        right.configure(width=need)
        right.pack_propagate(False)

        center = ttk.Frame(body, style="Bg.TFrame", padding=(4, 4))
        center.pack(side="left", fill="both", expand=True)
        head = ttk.Frame(center, style="Bg.TFrame")
        head.pack(fill="x")
        hl = ttk.Frame(head, style="Bg.TFrame")
        hl.pack(side="left", fill="x", expand=True)
        self.v_title = tk.StringVar(value="Nessun brano")
        self.v_sub = tk.StringVar(value="Apri un brano per vedere forma d'onda e griglia")
        ttk.Label(hl, textvariable=self.v_title, style="Title.TLabel").pack(anchor="w")
        ttk.Label(hl, textvariable=self.v_sub, style="Sub.TLabel").pack(anchor="w")
        self.v_bpm_big = tk.StringVar(value="--- BPM")
        ttk.Label(head, textvariable=self.v_bpm_big, style="Big.TLabel").pack(side="right")

        self.ov = tk.Canvas(center, height=self.px(54), bg=C["panel"], highlightthickness=0)
        self.ov.pack(fill="x", pady=(6, 4))
        self.wave = tk.Canvas(center, bg=C["panel"], highlightthickness=0, cursor="crosshair")
        self.wave.pack(fill="both", expand=True)
        ttk.Label(center, text="STRETCH PER BATTUTA  (clic su una barra per andarci · rosso = oltre il limite)",
                  style="Sub.TLabel", font=F_SMALL).pack(anchor="w", pady=(6, 2))
        self.sc = tk.Canvas(center, height=self.px(110), bg=C["panel"], highlightthickness=0)
        self.sc.pack(fill="x")
        self.log = tk.Text(center, height=5, bg=C["panel"], fg=C["dim"], bd=0,
                           highlightthickness=0, font=F_MONO, wrap="word", state="disabled")
        self.log.pack(fill="x", pady=(6, 0))

    def px(self, n):
        """Pixel adattati al ridimensionamento dello schermo di Windows."""
        return int(round(n * self.k))

    def _sep(self, parent):
        ttk.Separator(parent, orient="vertical").pack(side="left", fill="y", padx=10, pady=2)

    def _build_settings(self, p):
        self.v_mode = tk.StringVar(value="bar")
        self.v_bpb = tk.StringVar(value="4")
        self.v_bpm = tk.StringVar(value="auto")
        self.v_round = tk.StringVar(value=ROUND_OPTS[0][0])
        self.v_target = tk.StringVar(value="median")
        self.v_maxs = tk.StringVar(value="4")
        self.v_intro = tk.StringVar(value=INTRO_OPTS[0][0])
        self.v_bits = tk.StringVar(value=_label_of(BITS_OPTS, 24))
        self.v_engine = tk.StringVar(value=ENGINE_OPTS[0][0])
        self.v_markers = tk.BooleanVar(value=True)
        self.v_clickcopy = tk.BooleanVar(value=False)
        self.v_report = tk.BooleanVar(value=True)
        self.v_djgrid = tk.BooleanVar(value=True)
        self.v_format = tk.StringVar(value=FORMAT_OPTS[0][0])
        self.v_pitch = tk.StringVar(value=PITCH_OPTS[0][0])
        self.v_sections = tk.BooleanVar(value=True)
        self.v_width = tk.DoubleVar(value=130.0)
        self.v_warm = tk.DoubleVar(value=40.0)

        nb = ttk.Notebook(p)
        nb.pack(fill="both", expand=True)
        tab_grid = ttk.Frame(nb, padding=(0, 6, 0, 0))
        tab_sound = ttk.Frame(nb, padding=(0, 6, 0, 0))
        tab_info = ttk.Frame(nb, padding=(0, 6, 0, 0))
        nb.add(tab_grid, text="Griglia")
        nb.add(tab_sound, text="Suono")
        nb.add(tab_info, text="Analisi")
        self.nb = nb

        g = ttk.Labelframe(tab_grid, text="Griglia", padding=8)
        g.pack(fill="x")
        ttk.Radiobutton(g, text="Per battuta – conserva il groove", value="bar",
                        variable=self.v_mode).grid(row=0, column=0, columnspan=2, sticky="w")
        ttk.Radiobutton(g, text="Per battito – tutto quantizzato", value="beat",
                        variable=self.v_mode).grid(row=1, column=0, columnspan=2, sticky="w", pady=(0, 6))
        rows = [
            ("Battiti per battuta", ttk.Spinbox(g, from_=2, to=12, width=8, textvariable=self.v_bpb)),
            ("BPM finale", ttk.Combobox(g, width=9, textvariable=self.v_bpm,
                                        values=["auto"])),
            ("Arrotonda a", ttk.Combobox(g, width=12, state="readonly", textvariable=self.v_round,
                                         values=[o[0] for o in ROUND_OPTS])),
            ("Limite stretch %", ttk.Spinbox(g, from_=0.5, to=25, increment=0.5, width=8,
                                             textvariable=self.v_maxs)),
            ("Intro", ttk.Combobox(g, width=17, state="readonly", textvariable=self.v_intro,
                                   values=[o[0] for o in INTRO_OPTS])),
            ("BPM diverso dal brano", ttk.Combobox(g, width=17, state="readonly",
                                                   textvariable=self.v_pitch,
                                                   values=[o[0] for o in PITCH_OPTS])),
        ]
        for i, (lab, w) in enumerate(rows, start=2):
            ttk.Label(g, text=lab).grid(row=i, column=0, sticky="w", pady=2)
            w.grid(row=i, column=1, sticky="e", pady=2)
        self.cb_bpm = rows[1][1]
        ttk.Label(g, text="Tempo di riferimento").grid(row=8, column=0, columnspan=2,
                                                       sticky="w", pady=(6, 0))
        rf = ttk.Frame(g)
        rf.grid(row=9, column=0, columnspan=2, sticky="w", pady=(2, 0))
        ttk.Checkbutton(g, text="Rileva i cambi di tempo voluti", variable=self.v_sections).grid(
            row=10, column=0, columnspan=2, sticky="w", pady=(6, 0))
        ttk.Radiobutton(rf, text="Mediana", value="median", variable=self.v_target).pack(side="left")
        ttk.Radiobutton(rf, text="Media", value="mean", variable=self.v_target).pack(side="left", padx=(12, 0))
        g.columnconfigure(1, weight=1)

        c = ttk.Labelframe(tab_grid, text="Correzioni", padding=8)
        c.pack(fill="x", pady=(8, 0))
        r1 = ttk.Frame(c)
        r1.pack(fill="x")
        ttk.Label(r1, text="Sposta «1»").pack(side="left")
        ttk.Button(r1, text="▶", width=3, command=lambda: self.shift_one(1)).pack(side="right")
        ttk.Button(r1, text="◀", width=3, command=lambda: self.shift_one(-1)).pack(side="right", padx=(0, 4))
        ttk.Label(c, text="oppure tasto destro sulla forma d'onda (vista Originale)",
                  style="Dim.TLabel").pack(anchor="w", pady=(2, 6))
        rb2 = ttk.Frame(c)
        rb2.pack(fill="x")
        ttk.Label(rb2, text="Battiti spostati a mano").pack(side="left")
        ttk.Button(rb2, text="Annulla", command=self.reset_beats).pack(side="right")
        ttk.Label(c, text="Trascina una linea della griglia per spostare un battito;\n"
                          "con Maiusc sposti anche tutti quelli dopo.",
                  style="Dim.TLabel", justify="left").pack(anchor="w", pady=(2, 6))
        r2 = ttk.Frame(c)
        r2.pack(fill="x")
        ttk.Label(r2, text="BPM letto").pack(side="left")
        ttk.Button(r2, text="↺", width=3, command=self.reset_range).pack(side="right")
        ttk.Button(r2, text="×2", width=3, command=lambda: self.scale_tempo(2.0)).pack(side="right", padx=(0, 4))
        ttk.Button(r2, text="÷2", width=3, command=lambda: self.scale_tempo(0.5)).pack(side="right", padx=(0, 4))
        self.v_range = tk.StringVar(value=f"ricerca BPM {DEFAULT_MIN_BPM:g}–{DEFAULT_MAX_BPM:g}")
        ttk.Label(c, textvariable=self.v_range, style="Dim.TLabel").pack(anchor="w", pady=(2, 0))

        fx = ttk.Labelframe(tab_sound, text="Effetti: Stereo + Calore", padding=8)
        fx.pack(fill="x")
        ttk.Checkbutton(fx, text="Effetti attivi", variable=self.v_fx,
                        style="Toolbutton").pack(fill="x", pady=(0, 8))
        ttk.Label(fx, text="Ampiezza stereo").pack(anchor="w")
        rw = ttk.Frame(fx)
        rw.pack(fill="x")
        ttk.Scale(rw, from_=100, to=160, variable=self.v_width,
                  orient="horizontal").pack(side="left", fill="x", expand=True)
        self.v_width_lbl = tk.StringVar(value="130%")
        ttk.Label(rw, textvariable=self.v_width_lbl, width=5, anchor="e").pack(side="right")
        ttk.Label(fx, text="Calore").pack(anchor="w", pady=(6, 0))
        rc = ttk.Frame(fx)
        rc.pack(fill="x")
        ttk.Scale(rc, from_=0, to=100, variable=self.v_warm,
                  orient="horizontal").pack(side="left", fill="x", expand=True)
        self.v_warm_lbl = tk.StringVar(value="40%")
        ttk.Label(rc, textvariable=self.v_warm_lbl, width=5, anchor="e").pack(side="right")
        self.v_fx_note = tk.StringVar(value="")
        ttk.Label(fx, text="Solo filtri a fase zero: niente distorsione né artefatti. "
                           "I bassi restano al centro, compatibile in mono.",
                  style="Dim.TLabel", wraplength=self.px(270), justify="left").pack(anchor="w", pady=(6, 0))
        ttk.Label(fx, textvariable=self.v_fx_note, style="Warn.TLabel",
                  wraplength=self.px(270), justify="left").pack(anchor="w")

        e = ttk.Labelframe(tab_sound, text="Export", padding=8)
        e.pack(fill="x", pady=(8, 0))
        ttk.Label(e, text="File").grid(row=0, column=0, sticky="w", pady=2)
        ff = ttk.Frame(e)
        ff.grid(row=0, column=1, sticky="e", pady=2)
        ttk.Combobox(ff, width=9, state="readonly", textvariable=self.v_format,
                     values=[o[0] for o in FORMAT_OPTS]).pack(side="left")
        ttk.Combobox(ff, width=11, state="readonly", textvariable=self.v_bits,
                     values=[o[0] for o in BITS_OPTS]).pack(side="left", padx=(4, 0))
        ttk.Label(e, text="Motore stretch").grid(row=1, column=0, sticky="w", pady=2)
        ttk.Combobox(e, width=17, state="readonly", textvariable=self.v_engine,
                     values=[o[0] for o in ENGINE_OPTS]).grid(row=1, column=1, sticky="e", pady=2)
        rb = ("Rubber Band trovato ✓ (facoltativo)" if rubberband_available()
              else "Trasparente: il 98% del brano resta identico all'originale")
        ttk.Label(e, text=rb, style="Dim.TLabel").grid(row=2, column=0, columnspan=2, sticky="w")
        ttk.Checkbutton(e, text="Marker per ogni battuta", variable=self.v_markers).grid(
            row=3, column=0, columnspan=2, sticky="w", pady=(4, 0))
        ttk.Checkbutton(e, text="Copia con metronomo", variable=self.v_clickcopy).grid(
            row=4, column=0, columnspan=2, sticky="w")
        ttk.Checkbutton(e, text="Report e grafico", variable=self.v_report).grid(
            row=5, column=0, columnspan=2, sticky="w")
        ttk.Checkbutton(e, text="Griglia per Serato e Rekordbox", variable=self.v_djgrid).grid(
            row=6, column=0, columnspan=2, sticky="w")
        e.columnconfigure(1, weight=1)

        a = ttk.Labelframe(tab_info, text="Analisi", padding=8)
        a.pack(fill="both", expand=True, pady=(8, 0))
        self.info_rows = []
        for i in range(12):
            k = tk.StringVar()
            v = tk.StringVar()
            ttk.Label(a, textvariable=k, style="Dim.TLabel").grid(row=i, column=0, sticky="w")
            ttk.Label(a, textvariable=v, style="Val.TLabel").grid(row=i, column=1, sticky="e")
            self.info_rows.append((k, v))
        a.columnconfigure(1, weight=1)
        self.v_warn = tk.StringVar()
        ttk.Label(a, textvariable=self.v_warn, style="Warn.TLabel", wraplength=self.px(270),
                  justify="left").grid(row=13, column=0, columnspan=2, sticky="w", pady=(6, 0))

        for v in (self.v_mode, self.v_bpb, self.v_bpm, self.v_round, self.v_target,
                  self.v_maxs, self.v_intro, self.v_bits, self.v_engine,
                  self.v_markers, self.v_clickcopy, self.v_report, self.v_djgrid,
                  self.v_format, self.v_pitch, self.v_sections,
                  self.v_fx, self.v_width, self.v_warm):
            v.trace_add("write", lambda *a: self._on_var_change())

    # ============================================================ eventi
    def _bind(self):
        w = self.wave
        w.bind("<Configure>", lambda e: self.schedule_redraw())
        self.ov.bind("<Configure>", lambda e: self.schedule_redraw())
        self.sc.bind("<Configure>", lambda e: self.schedule_redraw())
        w.bind("<Button-1>", self._wave_click)
        w.bind("<Shift-Button-1>", lambda e: self._wave_click(e, shift=True))
        w.bind("<B1-Motion>", self._wave_drag)
        w.bind("<ButtonRelease-1>", self._wave_release)
        w.bind("<Motion>", self._wave_hover)
        w.bind("<Button-3>", self._wave_right)
        w.bind("<Button-2>", self._wave_right)          # Mac: tasto destro
        w.bind("<MouseWheel>", self._wheel)
        w.bind("<Button-4>", lambda e: self._wheel(e, 120))
        w.bind("<Button-5>", lambda e: self._wheel(e, -120))
        self.ov.bind("<Button-1>", self._ov_click)
        self.ov.bind("<B1-Motion>", self._ov_click)
        self.sc.bind("<Button-1>", self._sc_click)
        r = self.root
        r.bind("<space>", self._key(self.toggle_play))
        # la barra spaziatrice è sempre play/pausa, anche se l'ultimo clic è stato su un
        # pulsante o una casella (che altrimenti si "premerebbero" di nuovo)
        for cls in ("TButton", "TCheckbutton", "TRadiobutton"):
            r.bind_class(cls, "<Key-space>", self._key(self.toggle_play), add=False)
        r.bind("<Left>", self._key(lambda: self.scroll(-0.25)))
        r.bind("<Right>", self._key(lambda: self.scroll(0.25)))
        for k in ("<plus>", "<equal>", "<KP_Add>"):
            r.bind(k, self._key(lambda: self.zoom(1 / 1.6)))
        for k in ("<minus>", "<KP_Subtract>"):
            r.bind(k, self._key(lambda: self.zoom(1.6)))
        r.bind("<Home>", self._key(lambda: self._goto(0.0)))
        r.bind("<Tab>", self._key(self._toggle_view))
        r.bind("<Control-o>", lambda e: self.open_files())
        r.bind("<Control-s>", lambda e: self.export_current())
        r.protocol("WM_DELETE_WINDOW", self._quit)

    def _typing(self):
        """True se il cursore è in un campo dove si scrive (lì la tastiera serve al testo)."""
        w = self.root.focus_get()
        try:
            if isinstance(w, (ttk.Combobox, ttk.Entry, ttk.Spinbox, tk.Entry)):
                return "readonly" not in str(w.cget("state"))
            if isinstance(w, tk.Text):
                return str(w.cget("state")) == "normal"
        except tk.TclError:
            pass
        return False

    def _key(self, fn):
        def handler(event):
            if self._typing():
                return None
            fn()
            return "break"
        return handler

    def _on_tk_error(self, exc, val, tb):
        msg = "".join(traceback.format_exception(exc, val, tb))
        self._log("ERRORE: " + str(val))
        print(msg, file=sys.stderr)

    def _quit(self):
        self.player.stop()
        self.root.destroy()

    # ============================================================ lavori in background
    def submit(self, label, fn, on_done=None, key=None):
        if key is not None:
            if key in self._pending_keys:
                return
            self._pending_keys.add(key)
        self._active += 1
        self._busy_ui()
        self.jobs.put((label, fn, on_done, key))

    def _worker(self):
        while True:
            label, fn, on_done, key = self.jobs.get()
            self.ui_q.put(("status", label))
            try:
                res = fn()
                self.ui_q.put(("done", on_done, res, key))
            except Exception as e:  # noqa: BLE001
                self.ui_q.put(("error", label, e, traceback.format_exc(), key))

    def _post(self, kind, *args):
        """Dal thread di lavoro: messaggi per l'interfaccia."""
        self.ui_q.put((kind, *args))

    def _busy_ui(self):
        if self._active > 0:
            if self._batch is None:
                self.progress.config(mode="indeterminate")
                self.progress.start(12)
        else:
            self.progress.stop()
            self.progress.config(mode="indeterminate", value=0)
            self._batch = None
            self._an_done = self._an_total = 0
            self.v_status.set("")
            self._job_t0 = None

    def check_updates(self):
        """In sottofondo: se su GitHub c'è una versione più nuova compare un pulsante."""
        def work():
            from . import update
            r = update.check()
            if r:
                self._post("update", *r)
        threading.Thread(target=work, daemon=True).start()

    def _show_update(self, tag, url):
        import webbrowser
        self.btn_update.config(text=f"⬆ Nuova versione {tag}",
                               command=lambda: webbrowser.open(url))
        self.btn_update.pack(side="right", padx=(0, 6))
        self._log(f"È disponibile BeatSync {tag}: {url}")

    def _set_batch(self, done, total):
        """Barra di avanzamento a passi (brani analizzati o esportati su totale)."""
        if total <= 1:
            return
        self._batch = (done, total)
        self.progress.stop()
        self.progress.config(mode="determinate", maximum=total, value=done)

    def _tick(self):
        try:
            while True:
                msg = self.ui_q.get_nowait()
                kind = msg[0]
                if kind == "status":
                    self._job_label, self._job_t0 = msg[1], time.monotonic()
                    self.v_status.set(msg[1])
                elif kind == "log":
                    self._log(msg[1])
                elif kind == "progress":
                    self._set_batch(msg[1], msg[2])
                elif kind == "update":
                    self._show_update(msg[1], msg[2])
                elif kind == "refresh":
                    self.refresh_all()
                elif kind in ("done", "error"):
                    key = msg[-1]
                    self._pending_keys.discard(key)
                    self._active = max(0, self._active - 1)
                    if kind == "done" and msg[1]:
                        msg[1](msg[2])
                    elif kind == "error":
                        self._log(f"✗ {msg[1]}: {msg[2]}")
                        print(msg[3], file=sys.stderr)
                        self.refresh_all()
                    self._busy_ui()
        except queue.Empty:
            pass
        if self._active > 0 and self._job_t0 is not None:
            el = int(time.monotonic() - self._job_t0)
            if el >= 2:
                self.v_status.set(f"{self._job_label}  {el // 60}:{el % 60:02d}")
        self._update_playhead()
        self.root.after(40, self._tick)

    # ============================================================ brani
    def open_files(self):
        exts = " ".join("*" + e for e in AUDIO_EXT)
        paths = filedialog.askopenfilenames(
            title="Scegli i brani",
            filetypes=[("Audio", exts), ("Tutti i file", "*.*")])
        if paths:
            self.add_paths(list(paths))

    def open_folder(self):
        folder = filedialog.askdirectory(title="Scegli la cartella con i brani")
        if not folder:
            return
        paths = []
        for d, _dirs, files in os.walk(folder):
            for f in sorted(files):
                low = f.lower()
                stem = os.path.splitext(low)[0]
                if low.endswith(AUDIO_EXT) and not stem.endswith(("_sync", "_click")) \
                        and not low.startswith("._"):
                    paths.append(os.path.join(d, f))
        if not paths:
            messagebox.showinfo("Apri cartella", "Nella cartella non ci sono brani audio.")
            return
        if len(paths) > 200 and not messagebox.askyesno(
                "Apri cartella", f"La cartella contiene {len(paths)} brani. Aprirli tutti?"):
            return
        self._log(f"Cartella {folder}: {len(paths)} brani")
        self.add_paths(paths)

    def add_paths(self, paths):
        if not find_tool("ffmpeg") and any(
                not p.lower().endswith((".wav", ".wave")) for p in paths):
            messagebox.showwarning(
                "ffmpeg mancante",
                "Senza ffmpeg posso aprire solo file WAV.\n\n"
                "Installa ffmpeg dal Prompt dei comandi con:\n  winget install ffmpeg\n"
                "e poi riapri BeatSync.")
            paths = [p for p in paths if p.lower().endswith((".wav", ".wave"))]
            if not paths:
                return
        new = []
        for p in paths:
            if any(t.path == p for t in self.tracks):
                continue
            s = self.defaults.copy()
            s.bpm, s.min_bpm, s.max_bpm = 0.0, DEFAULT_MIN_BPM, DEFAULT_MAX_BPM
            t = Track(p, s)
            self.tracks.append(t)
            new.append(t)
        if not new:
            return
        self.refresh_list()
        self.select(new[0])
        self._an_total += len(new)
        for t in new:
            self._analyze(t, first_time=True)

    def _analyze(self, t, first_time=False):
        def job():
            if not t.loaded:
                self._post("status", f"Carico {t.name}…")
                t.load()
                t.peaks_orig = Peaks(t.audio, t.sr)
                self._post("refresh")
            n = f" {self._an_done + 1}/{self._an_total}" if self._an_total > 1 else ""
            self._post("status", f"Analizzo{n} {t.name}…")
            try:
                t.analyze()
            except Exception as e:
                t.error = str(e)
                self._an_done += 1
                self._post("progress", self._an_done, self._an_total)
                raise
            self._an_done += 1
            self._post("progress", self._an_done, self._an_total)
            return t

        def done(tr):
            p = tr.plan
            self._log(f"{tr.name}: {p.bpm_raw_median:.2f} BPM → {p.bpm_target:g} BPM, "
                      f"{len(p.bar_src_durations)} battute, stretch "
                      f"{p.bar_stretch_pct.min():+.2f}…{p.bar_stretch_pct.max():+.2f}%")
            for w in p.warnings:
                self._log("  ⚠ " + w)
            if tr is self.cur and first_time:
                self.zoom_bars(at_start=True)
            self.refresh_all()
            if tr is self.cur and self.v_synced.get():
                self.ensure_preview(tr)
        self.submit(f"Analizzo {t.name}…", job, done, key=("analyze", id(t)))

    def remove_track(self):
        t = self.cur
        if not t:
            return
        if self.play_track is t:
            self.stop_play()
        i = self.tracks.index(t)
        self.tracks.remove(t)
        self.cur = None
        self.refresh_list()
        if self.tracks:
            self.select(self.tracks[min(i, len(self.tracks) - 1)])
        else:
            self.refresh_all()

    def refresh_list(self):
        self.lst.delete(0, "end")
        for t in self.tracks:
            bpm = f"   {t.plan.bpm_target:g}" if t.plan is not None else ""
            self.lst.insert("end", f" {t.status_icon()}  {t.name}{bpm}")
        if self.cur in self.tracks:
            i = self.tracks.index(self.cur)
            self.lst.selection_clear(0, "end")
            self.lst.selection_set(i)
            self.lst.see(i)

    def _on_select(self):
        sel = self.lst.curselection()
        if sel and sel[0] < len(self.tracks):
            t = self.tracks[sel[0]]
            if t is not self.cur:
                self.select(t)

    def select(self, t):
        if self.player.playing:
            self.stop_play()
        self.cur = t
        self._load_vars(t.settings)
        self.cursor = 0.0
        if t.analyzed:
            self.zoom_bars(at_start=True)
        else:
            self.view = [0.0, max(10.0, t.duration or 10.0)]
        self.refresh_all()
        if self.v_synced.get():
            self.ensure_preview(t)

    # ============================================================ impostazioni
    def _load_vars(self, s):
        self._loading_vars = True
        try:
            self.v_mode.set(s.mode)
            self.v_bpb.set(str(s.bpb))
            self.v_bpm.set("auto" if not s.bpm else f"{s.bpm:g}")
            self.v_round.set(_label_of(ROUND_OPTS, s.round_to))
            self.v_target.set(s.target)
            self.v_maxs.set(f"{s.max_stretch:g}")
            self.v_intro.set(_label_of(INTRO_OPTS, s.intro))
            self.v_bits.set(_label_of(BITS_OPTS, s.bits))
            self.v_engine.set(_label_of(ENGINE_OPTS, s.engine))
            self.v_markers.set(s.markers)
            self.v_clickcopy.set(s.click_copy)
            self.v_report.set(s.report)
            self.v_djgrid.set(getattr(s, "dj_grid", True))
            self.v_format.set(_label_of(FORMAT_OPTS, getattr(s, "out_format", "wav")))
            self.v_pitch.set(_label_of(PITCH_OPTS, getattr(s, "keep_pitch", True)))
            self.v_sections.set(getattr(s, "sections", True))
            self.v_fx.set(s.fx_enabled)
            self.v_width.set(round(s.fx_width * 100))
            self.v_warm.set(round(s.fx_warmth * 100))
            self._fx_labels()
            self.v_range.set(f"ricerca BPM {s.min_bpm:g}–{s.max_bpm:g}")
        finally:
            self._loading_vars = False

    def _read_vars(self, base):
        s = base.copy()
        s.mode = self.v_mode.get()
        s.target = self.v_target.get()
        try:
            s.bpb = int(min(12, max(2, int(float(self.v_bpb.get())))))
        except ValueError:
            pass
        b = self.v_bpm.get().strip().lower().replace(",", ".")
        if b in ("", "auto"):
            s.bpm = 0.0
        else:
            try:
                v = float(b)
                if 40.0 <= v <= 300.0:
                    s.bpm = v
            except ValueError:
                pass
        s.round_to = _value_of(ROUND_OPTS, self.v_round.get())
        try:
            s.max_stretch = min(50.0, max(0.1, float(self.v_maxs.get().replace(",", "."))))
        except ValueError:
            pass
        s.intro = _value_of(INTRO_OPTS, self.v_intro.get())
        s.bits = _value_of(BITS_OPTS, self.v_bits.get())
        s.engine = _value_of(ENGINE_OPTS, self.v_engine.get())
        s.markers = bool(self.v_markers.get())
        s.click_copy = bool(self.v_clickcopy.get())
        s.report = bool(self.v_report.get())
        s.dj_grid = bool(self.v_djgrid.get())
        s.out_format = _value_of(FORMAT_OPTS, self.v_format.get())
        s.keep_pitch = bool(_value_of(PITCH_OPTS, self.v_pitch.get()))
        s.sections = bool(self.v_sections.get())
        s.fx_enabled = bool(self.v_fx.get())
        try:
            s.fx_width = round(min(160.0, max(100.0, float(self.v_width.get())))) / 100.0
            s.fx_warmth = round(min(100.0, max(0.0, float(self.v_warm.get())))) / 100.0
        except (ValueError, tk.TclError):
            pass
        return s

    def _fx_labels(self):
        try:
            self.v_width_lbl.set(f"{round(float(self.v_width.get()))}%")
            self.v_warm_lbl.set(f"{round(float(self.v_warm.get()))}%")
        except (ValueError, tk.TclError, AttributeError):
            pass

    def _on_var_change(self):
        self._fx_labels()
        if self._loading_vars:
            return
        if self._settings_after:
            self.root.after_cancel(self._settings_after)
        self._settings_after = self.root.after(400, self._apply_settings)

    def _apply_settings(self):
        self._settings_after = None
        t = self.cur
        s = self._read_vars(t.settings if t else self.defaults)
        self.defaults = s.copy()
        if not t:
            return
        if t.only_fx_changed(s):
            t.settings = s.copy()
            t.exported_to = None
            self._log("Effetti " + (f"attivi: stereo {round(s.fx_width * 100)}%, calore "
                                    f"{round(s.fx_warmth * 100)}%" if s.fx_enabled else "disattivati"))
            self._restart_if_playing()
            self.refresh_info()
            return
        try:
            need = t.apply_settings(s)
        except Exception as e:  # es. troppo poche battute
            self._log(f"✗ {e}")
            return
        if need:
            self._analyze(t)
        self.after_plan_change()

    def after_plan_change(self):
        if self.player.playing and self.play_track is self.cur:
            self.stop_play()
        self.refresh_all()
        if self.cur and self.v_synced.get():
            self.ensure_preview(self.cur)

    # ============================================================ correzioni
    def shift_one(self, n):
        if self.cur and self.cur.analyzed:
            self.cur.shift_downbeat(n)
            self._log(f"«1» spostato di {n:+d} battito")
            self.after_plan_change()

    def reset_beats(self):
        t = self.cur
        if t and t.analyzed and t.beats_edited:
            t.reset_beats()
            self._log("Spostamenti dei battiti annullati")
            self.after_plan_change()

    def scale_tempo(self, f):
        t = self.cur
        if not (t and t.analyzed):
            return
        target = t.analysis.tempo_estimate * f
        t.settings.min_bpm = round(target * 0.8, 1)
        t.settings.max_bpm = round(target * 1.25, 1)
        self.v_range.set(f"ricerca BPM {t.settings.min_bpm:g}–{t.settings.max_bpm:g}")
        self._log(f"Rianalizzo cercando circa {target:.1f} BPM")
        self._analyze(t)

    def reset_range(self):
        t = self.cur
        if not t:
            return
        t.settings.min_bpm, t.settings.max_bpm = DEFAULT_MIN_BPM, DEFAULT_MAX_BPM
        self.v_range.set(f"ricerca BPM {DEFAULT_MIN_BPM:g}–{DEFAULT_MAX_BPM:g}")
        if t.loaded:
            self._analyze(t)

    # ============================================================ anteprima / viste
    def ensure_preview(self, t):
        if not (t and t.analyzed):
            return
        if t.preview_fresh(True) and getattr(t, "peaks_sync_key", None) == t.preview_key:
            return
        t.preview_error = None

        def job():
            try:
                t.render_preview(fast=True)
            except Exception as e:
                t.preview_error = str(e)
                raise
            t.peaks_sync = Peaks(t.preview, t.sr)
            t.peaks_sync_key = t.preview_key
            return t

        def done(tr):
            if not tr.preview_fresh(True):  # impostazioni cambiate nel frattempo
                self.ensure_preview(tr)
            self.refresh_all()
        self.submit(f"Creo l'anteprima di {t.name}…", job, done, key=("render", id(t)))

    def _peaks(self, t, synced):
        if synced:
            if (t.analyzed and t.preview_fresh(True)
                    and getattr(t, "peaks_sync_key", None) == t.preview_key):
                return t.peaks_sync
            return None
        return getattr(t, "peaks_orig", None)

    def _map_time(self, t, x, to_synced):
        p = t.plan
        if p is None:
            return x
        if to_synced:
            y = np.interp(x * t.sr, p.src_anchor, p.tgt_anchor) / t.sr
        else:
            y = np.interp(x * t.sr, p.tgt_anchor, p.src_anchor) / t.sr
        return float(max(0.0, y))

    def _view_changed(self):
        t = self.cur
        synced = self.v_synced.get()
        if self.player.playing:
            self.stop_play()
        if t and t.analyzed:
            span = self.view[1] - self.view[0]
            c = self._map_time(t, (self.view[0] + self.view[1]) / 2, synced)
            self.view = [c - span / 2, c + span / 2]
            self.cursor = self._map_time(t, self.cursor, synced)
            self._clamp_view()
            if synced:
                self.ensure_preview(t)
        self.refresh_all()

    def _toggle_view(self):
        self.v_synced.set(not self.v_synced.get())
        self._view_changed()

    # ============================================================ zoom / scorrimento
    def _dur(self):
        t = self.cur
        if not (t and t.loaded):
            return 10.0
        if self.v_synced.get() and t.plan is not None:
            return t.plan.out_len / t.sr
        return t.duration

    def _clamp_view(self):
        dur = self._dur()
        span = min(max(self.view[1] - self.view[0], 0.05), dur * 1.1 + 1)
        t0 = min(max(self.view[0], -span * 0.05), dur - span * 0.95)
        self.view = [t0, t0 + span]

    def zoom(self, factor, center=None):
        t0, t1 = self.view
        c = (t0 + t1) / 2 if center is None else center
        self.view = [c - (c - t0) * factor, c + (t1 - c) * factor]
        self._clamp_view()
        self.redraw()

    def zoom_all(self):
        self.view = [0.0, self._dur()]
        self._clamp_view()
        self.redraw()

    def zoom_bars(self, n=8, at_start=False):
        t = self.cur
        if not (t and t.analyzed):
            return self.zoom_all()
        bar = t.plan.bar_len if self.v_synced.get() else float(np.median(t.plan.bar_src_durations))
        if self.v_synced.get():
            start = t.plan.first_downbeat_out / t.sr
        else:
            start = float(t.analysis.downbeats[0])
        beat = bar / t.settings.bpb
        c0 = max(-beat * 0.5, start - beat)
        cur_c = (self.view[0] + self.view[1]) / 2
        if at_start or cur_c < start + n * bar / 2:
            self.view = [c0, c0 + n * bar + beat]
        else:
            self.view = [cur_c - n * bar / 2, cur_c + n * bar / 2]
        self._clamp_view()
        self.redraw()

    def scroll(self, frac):
        span = self.view[1] - self.view[0]
        self.view = [self.view[0] + span * frac, self.view[1] + span * frac]
        self._clamp_view()
        self.redraw()

    def _goto(self, t):
        span = self.view[1] - self.view[0]
        self.view = [t - span * 0.1, t + span * 0.9]
        self._clamp_view()
        self.cursor = max(0.0, t)
        self.redraw()

    def _x2t(self, x):
        w = max(1, self.wave.winfo_width())
        return self.view[0] + (self.view[1] - self.view[0]) * x / w

    def _t2x(self, t, w):
        return (t - self.view[0]) / (self.view[1] - self.view[0]) * w

    def _wheel(self, e, delta=None):
        d = delta if delta is not None else e.delta
        if d == 0:
            return
        if e.state & 0x0004:        # Ctrl: zoom attorno al mouse
            self.zoom(1 / 1.25 if d > 0 else 1.25, center=self._x2t(e.x))
        else:
            self.scroll(-0.12 if d > 0 else 0.12)

    def _beat_near(self, x, px=6):
        """Indice del battito (vista Originale) entro px pixel da x, oppure None."""
        t = self.cur
        if not (t and t.analyzed) or self.v_synced.get():
            return None
        w = max(1, self.wave.winfo_width())
        xs = self._t2x(t.analysis.beats, w)
        i = int(np.argmin(np.abs(xs - x)))
        return i if abs(xs[i] - x) <= px else None

    def _wave_hover(self, e):
        self.wave.config(cursor="sb_h_double_arrow" if self._beat_near(e.x) is not None else "")

    def _wave_drag(self, e):
        if not self._drag:
            return
        h = max(1, self.wave.winfo_height())
        self.wave.delete("dragline")
        self.wave.create_line(e.x, 0, e.x, h, fill="#ff8c1a", width=2, dash=(4, 2), tags="dragline")
        self._drag["x"] = e.x

    def _wave_release(self, e):
        d, self._drag = self._drag, None
        self.wave.delete("dragline")
        if not d or abs(d.get("x", d["x0"]) - d["x0"]) < 2:
            return
        t = self.cur
        new_t = self._x2t(d["x"])
        old_t = float(t.analysis.beats[d["i"]])
        if d["shift"]:
            t.shift_beats_from(d["i"], new_t - old_t)
            self._log(f"Battiti dal n. {d['i'] + 1} in poi spostati di {1000 * (new_t - old_t):+.0f} ms")
        else:
            t.move_beat(d["i"], new_t)
            self._log(f"Battito a {fmt_time(old_t)} spostato di {1000 * (new_t - old_t):+.0f} ms")
        self.after_plan_change()

    def _wave_click(self, e, shift=False):
        t = self.cur
        if not (t and t.loaded):
            return
        i = self._beat_near(e.x)
        if i is not None:
            # trascinando una linea della griglia si sposta quel battito
            # (con Maiusc: quel battito e tutti quelli dopo)
            self._drag = {"i": i, "x0": e.x, "x": e.x, "shift": shift}
            return
        self.cursor = max(0.0, self._x2t(e.x))
        if self.player.playing:
            self.start_play()
        self.redraw()

    def _wave_right(self, e):
        t = self.cur
        if not (t and t.analyzed):
            return
        if self.v_synced.get():
            self.v_status.set("Per correggere l'«1» passa alla vista Originale")
            return
        tm = self._x2t(e.x)
        t.set_downbeat_near(tm)
        self._log(f"«1» impostato a mano vicino a {fmt_time(tm)}")
        self.after_plan_change()

    def _ov_click(self, e):
        w = max(1, self.ov.winfo_width())
        dur = self._dur()
        c = dur * e.x / w
        span = self.view[1] - self.view[0]
        self.view = [c - span / 2, c + span / 2]
        self._clamp_view()
        self.redraw()

    def _sc_click(self, e):
        t = self.cur
        if not (t and t.analyzed):
            return
        n = len(t.plan.bar_src_durations)
        w = max(1, self.sc.winfo_width())
        x_left = self.px(40)
        i = int(min(n - 1, max(0, (e.x - x_left) / max(1, w - 6 - x_left) * n)))
        tm = t.bar_time_synced(i) if self.v_synced.get() else t.bar_time_original(i)
        self._goto(tm)
        self.v_status.set(f"Battuta {i + 1}: stretch {t.plan.bar_stretch_pct[i]:+.2f}%")

    # ============================================================ ascolto
    def toggle_play(self):
        """Play / pausa: in pausa la posizione resta dov'era, e si riparte da lì."""
        if self.player.playing:
            pos = self.player.position()
            same = self.play_track is self.cur and self.play_synced == bool(self.v_synced.get())
            self.stop_play()
            if pos is not None and same:
                self.cursor = pos
                self.redraw()
        else:
            self.start_play()

    def start_play(self):
        t = self.cur
        if not (t and t.loaded):
            return
        if not self.player.available:
            messagebox.showinfo("Ascolto", "Nessun motore audio disponibile.")
            return
        synced = bool(self.v_synced.get())
        if synced and not t.analyzed:
            return
        metro = bool(self.v_metro.get())
        start = self.cursor

        def job():
            return t.playback_audio(synced, metro)

        def done(y):
            if self.cur is not t or bool(self.v_synced.get()) != synced:
                return
            self.player.play(y, t.sr, start)
            self.play_track, self.play_synced = t, synced
            self.btn_play.configure(text="■  Stop")
        self.player.stop()
        self.submit("Preparo l'ascolto…", job, done, key=("play",))

    def stop_play(self):
        self.player.stop()
        self.btn_play.configure(text="▶  Ascolta")

    def _metro_changed(self):
        self._restart_if_playing()

    def _restart_if_playing(self):
        if self.player.playing:
            pos = self.player.position()
            if pos is not None:
                self.cursor = pos
            self.start_play()

    # ============================================================ export
    def export_current(self):
        t = self.cur
        if not (t and t.analyzed):
            messagebox.showinfo("Esporta", "Apri e analizza un brano prima di esportare.")
            return
        out = filedialog.asksaveasfilename(
            title="Salva il brano sincronizzato",
            initialdir=os.path.dirname(t.path) or ".",
            initialfile=os.path.basename(t.default_output()),
            defaultextension=os.path.splitext(t.default_output())[1],
            filetypes=[("WAV", "*.wav"), ("AIFF", "*.aiff *.aif"), ("FLAC", "*.flac"),
                       ("MP3", "*.mp3")])
        if not out:
            return
        self._export([(t, out)])

    def export_all(self):
        if not self.tracks:
            return
        same = messagebox.askyesnocancel(
            "Esporta tutti",
            "Salvare ogni file nella stessa cartella del brano originale?\n\n"
            "Sì = stessa cartella   ·   No = scegli una cartella")
        if same is None:
            return
        folder = None
        if not same:
            folder = filedialog.askdirectory(title="Cartella di destinazione")
            if not folder:
                return
        items, used = [], set()
        for t in self.tracks:
            if t.error:
                continue
            out = t.default_output(folder)
            if out.lower() in used:      # es. brano.wav e brano.mp3 nella stessa cartella
                stem, ext = os.path.splitext(t.name)
                oext = os.path.splitext(out)[1]
                out = os.path.join(os.path.dirname(out), f"{stem}_{ext.lstrip('.')}_sync{oext}")
            n = 2
            while out.lower() in used:
                base, oext = os.path.splitext(out)
                out = base + f"_{n}{oext}"
                n += 1
            used.add(out.lower())
            items.append((t, out))
        self._export(items)

    def _export(self, items):
        def job():
            done_list = []
            for i, (t, out) in enumerate(items, 1):
                self._post("status", f"Esporto {i}/{len(items)}: {t.name}…")
                self._post("progress", i - 1, len(items))
                try:
                    if not t.analyzed:
                        t.analyze()
                    if t.settings.engine != "wsola" and rubberband_available():
                        self._post("status", f"Esporto {i}/{len(items)}: {t.name} con Rubber Band "
                                             "(qualità alta, può richiedere qualche minuto)…")
                    path, extra = t.export(out)
                    done_list.append(path)
                    self._post("log", f"✓ {t.name} → {path}  [motore: {t.preview_engine}]")
                    for x in extra:
                        if x.endswith("_rekordbox.xml"):
                            self._post("log", f"   griglia DJ: Serato nel WAV, Rekordbox in {x}")
                        elif x.startswith("("):
                            self._post("log", f"   {x}")
                except Exception as e:  # noqa: BLE001
                    t.error = str(e)
                    self._post("log", f"✗ {t.name}: {e}")
                self._post("refresh")
            return done_list

        def done(lst):
            self.refresh_all()
            if lst:
                messagebox.showinfo("Esporta", f"Esportati {len(lst)} file.\n\n" +
                                    "\n".join(lst[:8]) + ("\n…" if len(lst) > 8 else ""))
        self.submit("Esporto…", job, done, key=("export",))

    # ============================================================ disegno
    def schedule_redraw(self):
        if self._redraw_after:
            self.root.after_cancel(self._redraw_after)
        self._redraw_after = self.root.after(30, self.redraw)

    def refresh_all(self):
        self.refresh_list()
        self.refresh_info()
        self.redraw()

    def refresh_info(self):
        t = self.cur
        if not t:
            self.v_title.set("Nessun brano")
            self.v_sub.set("Apri un brano per vedere forma d'onda e griglia")
            self.v_bpm_big.set("--- BPM")
            for k, v in self.info_rows:
                k.set("")
                v.set("")
            self.v_warn.set("")
            return
        self.v_title.set(t.name)
        if t.error:
            self.v_sub.set("Errore: " + t.error)
        elif t.plan is not None:
            p = t.plan
            mode = "per battuta" if p.mode == "bar" else "per battito"
            self.v_sub.set(f"{fmt_time(t.duration)} · {t.sr} Hz · allineamento {mode}"
                           + (" · «1» corretto a mano" if t.manual_downbeat else ""))
        else:
            self.v_sub.set("Analisi in corso…" if t.loaded else "Caricamento…")
        if t.plan is not None:
            p = t.plan
            self.v_bpm_big.set(f"{p.bpm_target:.2f} BPM")
        else:
            self.v_bpm_big.set("--- BPM")
        lines = t.summary_lines()
        for i, (k, v) in enumerate(self.info_rows):
            if i < len(lines):
                k.set(lines[i][0])
                v.set(lines[i][1])
            else:
                k.set("")
                v.set("")
        self.v_warn.set("\n".join("⚠ " + w for w in t.plan.warnings) if t.plan is not None else "")
        self.v_range.set(f"ricerca BPM {t.settings.min_bpm:g}–{t.settings.max_bpm:g}")
        mono = t.loaded and t.audio.shape[1] < 2
        self.v_fx_note.set("File mono: l'ampiezza stereo non ha effetto." if mono else "")

    def redraw(self):
        self._redraw_after = None
        self.draw_wave()
        self.draw_overview()
        self.draw_stretch()

    def draw_wave(self):
        c = self.wave
        c.delete("all")
        w, h = c.winfo_width(), c.winfo_height()
        if w < 20 or h < 40:
            return
        t = self.cur
        if not (t and t.loaded):
            c.create_text(w / 2, h / 2, fill=C["dim"], font=(FAMILY, 13),
                          text="Apri un brano con «📂 Apri brani»  (Ctrl+O)")
            return
        synced = bool(self.v_synced.get())
        pk = self._peaks(t, synced)
        if pk is None:
            if synced and getattr(t, "preview_error", None):
                msg = "Anteprima non riuscita: " + t.preview_error
            else:
                msg = "Creo l'anteprima sincronizzata…" if synced else "Carico…"
            c.create_text(w / 2, h / 2, fill=C["dim"], font=(FAMILY, 13), text=msg)
            return
        t0, t1 = self.view
        top, bot = self.px(22), h - self.px(20)
        mid = (top + bot) / 2
        amp = (bot - top) / 2 * 0.96

        # battute oltre il limite (sfondo rosso tratteggiato)
        if t.plan is not None and t.plan.flagged_bars:
            for i in t.plan.flagged_bars:
                if synced:
                    a, b = t.bar_time_synced(i), t.bar_time_synced(i + 1)
                else:
                    d = t.analysis.downbeats
                    if i + 1 >= len(d):
                        continue
                    a, b = float(d[i]), float(d[i + 1])
                if b < t0 or a > t1:
                    continue
                c.create_rectangle(self._t2x(a, w), top, self._t2x(b, w), bot,
                                   fill=C["red"], stipple="gray25", outline="")

        # griglia
        if t.analyzed:
            times, down, bars = t.grid_synced() if synced else t.grid_original()
            px_beat = w / max(1e-9, (t1 - t0)) * (t.plan.bar_len / t.settings.bpb)
            vis = (times >= t0 - 1) & (times <= t1 + 1)
            label_every = 1
            px_bar = px_beat * t.settings.bpb
            while px_bar * label_every < 34:
                label_every *= 2
            for tm, dn, bn in zip(times[vis], down[vis], bars[vis]):
                x = self._t2x(tm, w)
                if dn:
                    c.create_line(x, top - 4, x, bot, fill=C["down"], width=2)
                    if (bn - 1) % label_every == 0:
                        c.create_text(x + 3, 4, anchor="nw", fill=C["down"],
                                      font=F_SMALL, text=str(int(bn)))
                elif px_beat >= 6:
                    c.create_line(x, top, x, bot, fill=C["beat"], width=1)

        # forma d'onda: completa (blu) + bassi/cassa (arancio)
        mn, mx, lmn, lmx = pk.columns(t0, t1, w)
        xs = np.arange(w, dtype=float)
        for lo_arr, hi_arr, col in ((mn, mx, C["wave"]), (lmn, lmx, C["wave_low"])):
            if not np.any(hi_arr - lo_arr):
                continue
            up = np.column_stack([xs, mid - hi_arr * amp]).ravel()
            dn = np.column_stack([xs[::-1], mid - lo_arr[::-1] * amp]).ravel()
            c.create_polygon(*np.concatenate([up, dn]).tolist(), fill=col, outline="")
        c.create_line(0, mid, w, mid, fill=C["line"])

        # righello del tempo
        span = t1 - t0
        step = next((s for s in (0.05, 0.1, 0.25, 0.5, 1, 2, 5, 10, 15, 30, 60, 120)
                     if s / span * w >= 90), 300)
        k = np.ceil(t0 / step)
        while k * step <= t1:
            tm = k * step
            x = self._t2x(tm, w)
            c.create_line(x, bot, x, bot + 5, fill=C["dim"])
            c.create_text(x + 2, bot + 3, anchor="nw", fill=C["dim"], font=F_SMALL,
                          text=fmt_time(tm))
            k += 1

        # cursore di partenza + testina
        xc = self._t2x(self.cursor, w)
        c.create_line(xc, top - 6, xc, bot, fill=C["accent"], dash=(3, 3), tags="cursor")
        c.create_line(-10, top - 6, -10, bot, fill=C["play"], width=2, tags="playhead")
        label = "SINCRONIZZATO · griglia fissa" if synced else "ORIGINALE · battiti rilevati"
        if synced and t.preview_engine == "splice" and resolve_engine(t.settings.engine) == "rubberband":
            label += " · anteprima veloce, l'export userà Rubber Band"
        c.create_text(w - 8, bot - 6, anchor="se", fill=C["dim"], font=F_SMALL, text=label)

    def draw_overview(self):
        c = self.ov
        c.delete("all")
        w, h = c.winfo_width(), c.winfo_height()
        t = self.cur
        if w < 20 or not (t and t.loaded):
            return
        synced = bool(self.v_synced.get())
        pk = self._peaks(t, synced)
        if pk is None:
            return
        dur = self._dur()
        mn, mx, lmn, lmx = pk.columns(0, dur, w)
        mid, amp = h / 2, h / 2 * 0.9
        xs = np.arange(w, dtype=float)
        up = np.column_stack([xs, mid - mx * amp]).ravel()
        dn = np.column_stack([xs[::-1], mid - mn[::-1] * amp]).ravel()
        c.create_polygon(*np.concatenate([up, dn]).tolist(), fill=C["beat"], outline="")
        if t.plan is not None:
            for i in t.plan.flagged_bars:
                tm = t.bar_time_synced(i) if synced else t.bar_time_original(i)
                x = tm / dur * w
                c.create_line(x, 0, x, h, fill=C["red"])
        x0, x1 = self.view[0] / dur * w, self.view[1] / dur * w
        c.create_rectangle(x0, 1, x1, h - 1, outline=C["accent"], width=2)
        c.create_line(-10, 0, -10, h, fill=C["play"], tags="playhead")

    def draw_stretch(self):
        c = self.sc
        c.delete("all")
        w, h = c.winfo_width(), c.winfo_height()
        t = self.cur
        if w < 60 or not (t and t.plan is not None):
            c.create_text(w / 2, h / 2, fill=C["dim"], font=F_SMALL,
                          text="Il grafico compare dopo l'analisi")
            return
        p = t.plan
        s = p.bar_stretch_pct
        scale = max(float(np.abs(s).max()), t.settings.max_stretch) * 1.15
        x_left, x_right = self.px(40), w - 6
        mid = h / 2
        k = (h / 2 - 8) / scale
        for v in (t.settings.max_stretch, -t.settings.max_stretch):
            y = mid - v * k
            c.create_line(x_left, y, x_right, y, fill=C["red"], dash=(2, 4))
            c.create_text(x_left - 4, y, anchor="e", fill=C["red"], font=F_SMALL,
                          text=f"{v:+g}%")
        c.create_line(x_left, mid, x_right, mid, fill=C["dim"])
        c.create_text(x_left - 4, mid, anchor="e", fill=C["dim"], font=F_SMALL, text="0")
        n = len(s)
        bw = (x_right - x_left) / n
        synced = bool(self.v_synced.get())
        nd = len(t.analysis.downbeats)
        for i, v in enumerate(s):
            a = t.bar_time_synced(i) if synced else t.bar_time_original(min(i, nd - 1))
            visible = self.view[0] <= a <= self.view[1]
            col = C["red"] if i in p.flagged_bars else (C["accent"] if visible else C["wave"])
            x = x_left + i * bw
            c.create_rectangle(x + bw * 0.12, mid, x + bw * 0.88, mid - v * k,
                               fill=col, outline="")

    def _update_playhead(self):
        pos = self.player.position()
        if pos is None:
            if self.btn_play.cget("text").startswith("■") and not self.player.playing:
                self.btn_play.configure(text="▶  Ascolta")
            return
        if self.play_track is not self.cur or self.play_synced != bool(self.v_synced.get()):
            return
        w = self.wave.winfo_width()
        x = self._t2x(pos, w)
        if self.v_follow.get() and (x > w * 0.92 or x < 0):
            span = self.view[1] - self.view[0]
            self.view = [pos - span * 0.08, pos + span * 0.92]
            self._clamp_view()
            self.redraw()
            x = self._t2x(pos, w)
        self.wave.coords("playhead", x, self.px(16), x, self.wave.winfo_height() - self.px(20))
        ow = self.ov.winfo_width()
        xo = pos / max(1e-9, self._dur()) * ow
        self.ov.coords("playhead", xo, 0, xo, self.ov.winfo_height())

    # ============================================================ varie
    def _log(self, text):
        self.log.configure(state="normal")
        self.log.insert("end", time.strftime("%H:%M:%S  ") + text + "\n")
        self.log.see("end")
        self.log.configure(state="disabled")

    def show_help(self):
        messagebox.showinfo("Guida rapida", (
            "1. «Apri brani»: scegli uno o più file (MP3, WAV, FLAC…).\n"
            "2. Controlla la griglia: le linee gialle sono gli «1» di ogni battuta.\n"
            "   Se l'«1» è sbagliato: tasto destro sul colpo giusto, oppure ◀ ▶.\n"
            "   Se il BPM è doppio o dimezzato: ÷2 / ×2.\n"
            "3. Passa a «Sincronizzato» per vedere e ascoltare il risultato.\n"
            "   Attiva «Metronomo» per verificare a orecchio.\n"
            "4. «Esporta»: salva il WAV a tempo fisso con BPM e marker.\n\n"
            "Mouse: clic = punto di ascolto · rotellina = scorri · Ctrl+rotellina = zoom\n"
            "Tastiera: Spazio = play/stop · ←/→ = scorri · +/− = zoom · Tab = cambia vista\n"
            "Ctrl+O = apri · Ctrl+S = esporta"))


def _log_file():
    base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
    folder = os.path.join(base, "BeatSync")
    os.makedirs(folder, exist_ok=True)
    return os.path.join(folder, "beatsync.log")


def main():
    # nell'exe senza console stdout/stderr non esistono: li mando su un file di log
    if sys.stderr is None or sys.stdout is None:
        try:
            f = open(_log_file(), "a", encoding="utf-8", buffering=1)
        except OSError:
            f = open(os.devnull, "w")
        if sys.stderr is None:
            sys.stderr = f
        if sys.stdout is None:
            sys.stdout = f
    try:
        _run()
    except Exception:
        msg = traceback.format_exc()
        print(msg, file=sys.stderr)
        try:
            r = tk.Tk()
            r.withdraw()
            messagebox.showerror("BeatSync – errore all'avvio",
                                 msg[-1500:] + "\n\nLog: " + _log_file())
            r.destroy()
        except Exception:
            pass
        raise


def _run():
    if WIN:
        try:
            import ctypes
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:
            pass
    root = tk.Tk()
    app = App(root)
    root.after(3000, app.check_updates)
    root.mainloop()


if __name__ == "__main__":
    main()
