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

from . import __build__, __version__, config, i18n
from .i18n import T
from .audio_io import AUDIO_EXT, find_tool
from .djgrid import CUE_COLORS, MAX_CUES, cue_hex
from .key import KEY_IDS, camelot, key_label
from .effects import EQ_BANDS, EQ_MAX_DB, active_effects
from .player import Player
from .session import DEFAULT_MAX_BPM, DEFAULT_MIN_BPM, FX_FIELDS, MIN_BEAT_GAP, Settings, Track
from .warp import resolve_engine, rubberband_available
from .waveform import Peaks

# ------------------------------------------------------------------ aspetto
THEMES = {
    # scuro (quello di sempre)
    "scuro": dict(
        bg="#121419", panel="#1b1e25", panel2="#252a33", line="#2e3440",
        fg="#e8eaed", dim="#8a93a3", accent="#ff8a3d", accent2="#ffb37a",
        wave="#4d8dff", wave_low="#ff8a3d", beat="#4a5363", down="#ffd166",
        play="#ffffff", red="#ff5c5c", green="#3ddc97", yellow="#ffd166", sel="#2d5fd3",
        btn="#252a33", btn_active="#2e3440", btn_disabled="#1b1e25", field="#252a33",
        canvas="#1b1e25", logbg="#1b1e25", bevel_l="#252a33", bevel_d="#1b1e25",
        border="#2e3440", trough="#252a33", accent_btn="#ff8a3d", accent_fg="#1a1a1a",
        accent_active="#ffb37a", tab="#252a33", tab_fg="#8a93a3", tab_sel_fg="#ffb37a",
        sel_fg="#ffffff", frame_label="#ffb37a", big="#ff8a3d", bar="#ff8a3d",
        # slider: cursore arancio su barra più chiara (prima cursore e barra erano uguali)
        scale_handle="#ff8a3d", scale_handle_hl="#ffb37a", scale_trough="#3a4150",
        scale_handle_off="#5a6272"),
    # chiaro, grigio "Windows 98": pulsanti in rilievo, campi bianchi, selezioni blu scuro
    "chiaro": dict(
        bg="#c0c0c0", panel="#c0c0c0", panel2="#ffffff", line="#808080",
        fg="#000000", dim="#404040", accent="#000080", accent2="#000080",
        wave="#2050c0", wave_low="#d06010", beat="#a8a8a8", down="#c00000",
        play="#000000", red="#c00000", green="#008000", yellow="#b08800", sel="#000080",
        btn="#c0c0c0", btn_active="#d4d0c8", btn_disabled="#c0c0c0", field="#ffffff",
        canvas="#ffffff", logbg="#ffffff", bevel_l="#ffffff", bevel_d="#808080",
        border="#404040", trough="#dcdcdc", accent_btn="#c0c0c0", accent_fg="#000080",
        accent_active="#d4d0c8", tab="#c0c0c0", tab_fg="#000000", tab_sel_fg="#000080",
        sel_fg="#ffffff", frame_label="#000080", big="#000080", bar="#000080"),
}
C = dict(THEMES["scuro"])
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
NORM_OPTS = [("−14 LUFS (consigliato)", ("lufs", -14.0)), ("−12 LUFS", ("lufs", -12.0)),
             ("−10 LUFS", ("lufs", -10.0)), ("solo picco a −0,3 dB", ("peak", -14.0))]
MARKS_OPTS = [("ogni battuta", False), ("ogni battito", True)]   # griglia elastica
ENGINE_OPTS = [("Trasparente (consigliato)", "auto"), ("Rubber Band", "rubberband"),
               ("WSOLA", "wsola")]


# copie in italiano: in inglese gli elenchi qui sopra vengono tradotti all'avvio
ROUND_OPTS_IT, INTRO_OPTS_IT, BITS_OPTS_IT, FORMAT_OPTS_IT = ROUND_OPTS, INTRO_OPTS, BITS_OPTS, FORMAT_OPTS
PITCH_OPTS_IT, NORM_OPTS_IT, ENGINE_OPTS_IT = PITCH_OPTS, NORM_OPTS, ENGINE_OPTS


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


SEL_MIN_PX = 6      # trascinamento minimo (px) per una selezione: sotto è un clic


class _Same:
    """Confronto per identità dentro una chiave (un oggetto è uguale solo a sé stesso)."""
    __slots__ = ("obj",)

    def __init__(self, obj):
        self.obj = obj

    def __eq__(self, other):
        return isinstance(other, _Same) and other.obj is self.obj

    def __hash__(self):
        return id(self.obj)


def fmt_time(t):
    sign = "-" if t < 0 else ""
    t = abs(t)
    return f"{sign}{int(t // 60)}:{t % 60:04.1f}"


class FlowBar(ttk.Frame):
    """Barra strumenti che va a capo: con la finestra stretta i pulsanti passano
    sulla riga sotto invece di sparire fuori dal bordo.

    I pulsanti tra due separatori formano un gruppo (es. Originale | Sincronizzato)
    e vanno a capo tutti insieme; un gruppo si divide solo se da solo non sta in una
    riga. I pulsanti di una riga hanno tutti la stessa altezza."""

    def __init__(self, parent, pad=(8, 6), gap=6, **kw):
        super().__init__(parent, **kw)
        self.pad, self.gap = pad, gap
        self.items = []            # (widget, spazio prima, è_separatore)
        self._last = None
        self.bind("<Configure>", lambda e: self.relayout())

    def add(self, w, before=None, sep=False):
        self.items.append((w, self.gap if before is None else before, sep))
        return w

    def separator(self):
        s = ttk.Separator(self, orient="vertical")
        return self.add(s, before=10, sep=True)

    def _groups(self):
        """[(separatore prima o None, [(widget, spazio prima, larghezza)])] dei visibili."""
        groups, cur, sep_w = [], [], None
        for w, before, sep in self.items:
            if sep:
                if cur:
                    groups.append((sep_w, cur))
                cur, sep_w = [], w
                continue
            if getattr(w, "_flow_hidden", False):
                continue
            cur.append((w, before, w.winfo_reqwidth()))
        if cur:
            groups.append((sep_w, cur))
        return groups

    def _rows(self, width):
        """Divide i pulsanti in righe per la larghezza data. → (righe, altezze, altezza totale).
        Ogni riga: [(widget, x, è_separatore, larghezza)]."""
        px, py = self.pad
        right = width - px
        rows, row, x = [], [], px
        for sep_w, items in self._groups():
            gw = sum(ww for _, _, ww in items) + sum(b for _, b, _ in items[1:])
            # 10 px + separatore + 10 px tra un gruppo e l'altro sulla stessa riga
            if row and x + 21 + gw > right:
                rows.append(row)
                row, x = [], px
            if row:
                row.append((sep_w, x + 10, True, 1))
                x += 21
            for k, (w, before, ww) in enumerate(items):
                space = before if (k and row) else 0
                if row and x + space + ww > right:          # gruppo troppo largo: si divide
                    rows.append(row)
                    row, x, space = [], px, 0
                row.append((w, x + space, False, ww))
                x += space + ww
        if row:
            rows.append(row)
        y = py
        heights = []
        for row in rows:
            h = max([w.winfo_reqheight() for w, _, sep, _ in row if not sep] or [24])
            heights.append(h)
            y += h + 4
        return rows, heights, max(y - 4 + py, 10)

    def height_for(self, width):
        return self._rows(width)[2]

    @staticmethod
    def _stretch(w):
        """Pulsanti veri (non le caselle di spunta): stessa altezza di tutta la riga."""
        try:
            return w.winfo_class() == "TButton" or str(w.cget("style")) == "Toolbutton"
        except tk.TclError:
            return False

    def relayout(self, force=False):
        width = self.winfo_width()
        if width <= 1:
            width = self.winfo_reqwidth()
        if not force and self._last == width:
            return
        self._last = width
        rows, heights, total = self._rows(width)
        y = self.pad[1]
        shown = set()
        for row, h in zip(rows, heights):
            for w, xx, sep, ww in row:
                if sep:
                    w.place(x=xx, y=y + 3, width=1, height=h - 6)
                elif self._stretch(w):
                    w.place(x=xx, y=y, height=h)
                else:
                    w.place(x=xx, y=y + (h - w.winfo_reqheight()) // 2)
                shown.add(w)
            y += h + 4
        for w, _, _ in self.items:
            if w not in shown:
                w.place_forget()
        if int(self.cget("height") or 0) != total:
            self.configure(height=total)

    def show(self, w, visible=True):
        w._flow_hidden = not visible
        self.relayout(force=True)


class TabFrame(ttk.Frame):
    """Scheda delle impostazioni: un riquadro semplice, come nella 0.6. La finestra ha
    una misura minima calcolata in modo che ogni scheda stia intera."""

    def __init__(self, parent, **kw):
        super().__init__(parent, **kw)
        self.inner = self
        self.view = self

    def repaint(self):
        """Tk sul Mac non ridisegna una scheda riaperta dopo che la finestra ha cambiato
        misura (resta vuota). Cambiare i margini di un pixel e rimetterli la ridisegna."""
        try:
            pad = self.cget("padding")
            self.configure(padding=(1, 7, 4, 0))
            self.update_idletasks()
            self.configure(padding=pad)
        except tk.TclError:
            pass

    @property
    def needs_scroll(self):
        """True se il contenuto non sta nello spazio della scheda (non deve succedere)."""
        return self.winfo_reqheight() > self.winfo_height() + 1


# ------------------------------------------------------------------ app
def _setup_language():
    """Lingua scelta nella finestra Info (vale dall'avvio): testi delle opzioni tradotti e
    Tk agganciato alla traduzione. In italiano non cambia niente."""
    global ROUND_OPTS, INTRO_OPTS, BITS_OPTS, FORMAT_OPTS, PITCH_OPTS, NORM_OPTS, ENGINE_OPTS
    i18n.set_language(config.load_value("lingua", "it"))
    if i18n.LANG != "it":
        i18n.install_tk()
    ROUND_OPTS, INTRO_OPTS, BITS_OPTS, FORMAT_OPTS, PITCH_OPTS, NORM_OPTS, ENGINE_OPTS = (
        i18n.opts(o) for o in (ROUND_OPTS_IT, INTRO_OPTS_IT, BITS_OPTS_IT, FORMAT_OPTS_IT,
                               PITCH_OPTS_IT, NORM_OPTS_IT, ENGINE_OPTS_IT))


class App:
    def __init__(self, root):
        _setup_language()
        self.root = root
        root.title(f"BeatSync {__version__} – Griglia e Sincronizzazione")
        root.configure(bg=C["bg"])
        root.report_callback_exception = self._on_tk_error

        self.tracks = []
        self.cur = None
        self.defaults = config.load_defaults(Settings)   # ricordate dall'ultima volta
        self._save_after = None
        self.view = [0.0, 10.0]
        self.cursor = 0.0
        self.follow = True
        self.player = Player()
        self.play_track = None
        self.play_synced = False
        self._pcache = {}          # audio pronto per l'ascolto: {vista: (chiave, audio)}

        self.jobs = queue.Queue()
        self.ui_q = queue.Queue()
        self._pending_keys = set()
        self._active = 0
        self._batch = None              # (fatti, totale) per la barra di avanzamento
        self._drag = None               # battito che si sta trascinando, o selezione
        self.sel = None                 # tratto selezionato (inizio, fine) in s, nella vista
        self.sel_synced = False         # la selezione è nella vista Sincronizzato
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
        # finestra ridimensionabile; la misura minima si calcola dal contenuto (_fit_minsize)
        root.resizable(True, True)
        root.minsize(min(self.px(780), sw - 40), min(self.px(540), sh - 80))
        if w > sw - 40 or h > sh - 80:
            root.geometry(f"{sw - 40}x{sh - 80}+10+10")
            if WIN:
                try:
                    root.state("zoomed")       # schermo piccolo: finestra massimizzata
                except tk.TclError:
                    pass
        else:
            root.geometry(f"{w}x{h}")
        self.theme = config.load_value("tema", "scuro")
        if self.theme not in THEMES:
            self.theme = "scuro"
        C.clear()
        C.update(THEMES[self.theme])
        root.configure(bg=C["bg"])
        self._style()
        self._build()
        self._load_vars(self.defaults)            # il pannello parte dalle impostazioni salvate
        self._fit_minsize(sw, sh)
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
                     fieldbackground=C["field"], bordercolor=C["border"],
                     lightcolor=C["bevel_l"], darkcolor=C["bevel_d"],
                     troughcolor=C["trough"], focuscolor=C["accent"])
        st.configure("TFrame", background=C["panel"])
        st.configure("Bg.TFrame", background=C["bg"])
        st.configure("TLabel", background=C["panel"], foreground=C["fg"])
        st.configure("Dim.TLabel", foreground=C["dim"], font=F_SMALL)
        st.configure("Big.TLabel", foreground=C["big"], font=F_BIG, background=C["bg"])
        st.configure("Title.TLabel", font=(FAMILY, 13, "bold"), background=C["bg"],
                     foreground=C["fg"])
        st.configure("Sub.TLabel", foreground=C["dim"], background=C["bg"])
        st.configure("Warn.TLabel", foreground=C["red"], font=F_SMALL)
        st.configure("Val.TLabel", font=F_BOLD)
        st.configure("TLabelframe", background=C["panel"], bordercolor=C["border"])
        st.configure("TLabelframe.Label", background=C["panel"], foreground=C["frame_label"],
                     font=F_BOLD)
        # larghezza minima 6 caratteri (il tema ne impone 11): pulsanti larghi quanto il testo
        st.configure("TButton", background=C["btn"], foreground=C["fg"], padding=(10, 5),
                     borderwidth=1, width=-6)
        # premuto: rilievo invertito (in chiaro sembra un pulsante di Windows 98 che si abbassa)
        st.map("TButton", background=[("active", C["btn_active"]), ("disabled", C["btn_disabled"])],
               foreground=[("disabled", C["dim"])],
               lightcolor=[("pressed", C["bevel_d"])], darkcolor=[("pressed", C["bevel_l"])])
        st.configure("Accent.TButton", background=C["accent_btn"], foreground=C["accent_fg"],
                     font=F_BOLD)
        st.map("Accent.TButton", background=[("active", C["accent_active"])])
        # comandi spenti (es. con «Solo griglia elastica»): nel tema scuro i colori di serie
        # di Tk danno pallini bianchi e menu che sembrano accesi; qui si scuriscono. Nel tema
        # chiaro restano quelli di serie (si ripristinano dopo essere passati dallo scuro).
        dark = C["bg"] == THEMES["scuro"]["bg"]
        if not hasattr(self, "_tk_maps"):
            self._tk_maps = {(w, o): st.map(w, o) for w in ("TCheckbutton", "TRadiobutton",
                                                            "TCombobox", "TSpinbox")
                             for o in ("indicatorbackground", "indicatorforeground",
                                       "foreground", "fieldbackground", "arrowcolor")}

        def off(widget, opt, value, rest=()):
            """Mappa dell'opzione: con il comando spento `value` (solo tema scuro)."""
            if dark:
                return [("disabled", value)] + list(rest)
            return list(rest) or self._tk_maps.get((widget, opt), [])
        dis_fg, dis_bg = C["dim"], C["btn_disabled"]
        st.configure("TCheckbutton", background=C["panel"], foreground=C["fg"],
                     indicatorbackground=C["field"], indicatorforeground=C["fg"])
        st.map("TCheckbutton", background=[("active", C["panel"])],
               foreground=off("TCheckbutton", "foreground", dis_fg),
               indicatorbackground=off("TCheckbutton", "indicatorbackground", dis_bg),
               indicatorforeground=off("TCheckbutton", "indicatorforeground", dis_fg))
        st.configure("TRadiobutton", background=C["panel"], foreground=C["fg"],
                     indicatorbackground=C["field"], indicatorforeground=C["fg"])
        st.map("TRadiobutton", background=[("active", C["panel"])],
               foreground=off("TRadiobutton", "foreground", dis_fg),
               indicatorbackground=off("TRadiobutton", "indicatorbackground", dis_bg),
               indicatorforeground=off("TRadiobutton", "indicatorforeground", dis_fg))
        st.configure("About.TRadiobutton", background=C["bg"], foreground=C["fg"])
        st.map("About.TRadiobutton", background=[("active", C["bg"])])
        st.configure("Toolbutton", background=C["btn"], foreground=C["fg"],
                     padding=(12, 5), anchor="center")
        st.map("Toolbutton", background=([("disabled", dis_bg)] if dark else [])
               + [("selected", C["sel"]), ("active", C["btn_active"])],
               foreground=([("disabled", dis_fg)] if dark else []) + [("selected", C["sel_fg"])])
        st.configure("TCombobox", fieldbackground=C["field"], background=C["btn"],
                     foreground=C["fg"], arrowcolor=C["fg"])
        st.map("TCombobox",
               fieldbackground=off("TCombobox", "fieldbackground", dis_bg, [("readonly", C["field"])]),
               foreground=off("TCombobox", "foreground", dis_fg, [("readonly", C["fg"])]),
               arrowcolor=off("TCombobox", "arrowcolor", dis_fg))
        st.configure("TSpinbox", fieldbackground=C["field"], foreground=C["fg"],
                     arrowcolor=C["fg"], background=C["btn"])
        st.map("TSpinbox", fieldbackground=off("TSpinbox", "fieldbackground", dis_bg),
               foreground=off("TSpinbox", "foreground", dis_fg),
               arrowcolor=off("TSpinbox", "arrowcolor", dis_fg))
        st.configure("TEntry", fieldbackground=C["field"], foreground=C["fg"],
                     insertcolor=C["fg"])
        st.configure("TNotebook", background=C["panel"], borderwidth=0)
        st.configure("TNotebook.Tab", background=C["tab"], foreground=C["tab_fg"],
                     padding=(6, 4))
        st.map("TNotebook.Tab", background=[("selected", C["panel"])],
               foreground=[("selected", C["tab_sel_fg"])])
        st.configure("Horizontal.TScale", background=C.get("scale_handle", C["btn"]),
                     troughcolor=C.get("scale_trough", C["trough"]))
        hl = C.get("scale_handle_hl", C["btn_active"])
        # spento (es. con «Solo griglia elastica») diventa grigio; riacceso torna arancio
        st.map("Horizontal.TScale", background=[("disabled", C.get("scale_handle_off", C["border"])),
                                                ("pressed", hl), ("active", hl)])
        st.configure("Horizontal.TProgressbar", background=C["bar"],
                     troughcolor=C["trough"])
        self.root.option_add("*TCombobox*Listbox.background", C["field"])
        self.root.option_add("*TCombobox*Listbox.foreground", C["fg"])
        self.root.option_add("*TCombobox*Listbox.selectBackground", C["sel"])
        self.root.option_add("*TCombobox*Listbox.font", F)

    # ============================================================ layout
    def _build(self):
        r = self.root
        # ---------------- barra strumenti (va a capo se la finestra è stretta)
        tb = FlowBar(r, height=self.px(40))
        tb.pack(side="top", fill="x")
        self.toolbar = tb
        A = tb.add
        A(ttk.Button(tb, text="📂  Apri brani", command=self.open_files,
                     style="Accent.TButton"))
        A(ttk.Button(tb, text="Apri cartella", command=self.open_folder))
        A(ttk.Button(tb, text="Rimuovi", command=self.remove_track))
        tb.separator()
        self.btn_play = A(ttk.Button(tb, text="▶  Ascolta", width=11, command=self.toggle_play))
        self.v_fx = tk.BooleanVar(value=False)
        self.v_metro = tk.BooleanVar(value=False)
        self.cb_fx_bar = A(ttk.Checkbutton(tb, text="✨ Effetti", variable=self.v_fx,
                                           style="Toolbutton"), before=8)
        A(ttk.Checkbutton(tb, text="Metronomo", variable=self.v_metro,
                          command=self._metro_changed), before=8)
        self.v_follow = tk.BooleanVar(value=True)
        A(ttk.Checkbutton(tb, text="Segui", variable=self.v_follow))
        tb.separator()
        self.v_synced = tk.BooleanVar(value=False)
        self.rb_orig = A(ttk.Radiobutton(tb, text="Originale", value=False, variable=self.v_synced,
                                         style="Toolbutton", command=self._view_changed))
        self.rb_sync = A(ttk.Radiobutton(tb, text="Sincronizzato", value=True,
                                         variable=self.v_synced, style="Toolbutton",
                                         command=self._view_changed), before=0)
        self.btn_ab = A(ttk.Button(tb, text="⇄ A/B", command=self._toggle_view), before=4)
        tb.separator()
        A(ttk.Button(tb, text="−", width=3, command=lambda: self.zoom(1.6)))
        A(ttk.Button(tb, text="+", width=3, command=lambda: self.zoom(1 / 1.6)), before=4)
        A(ttk.Button(tb, text="8 battute", command=self.zoom_bars), before=4)
        A(ttk.Button(tb, text="Tutto", command=self.zoom_all), before=4)
        tb.separator()
        self.btn_cut = A(ttk.Button(tb, text="✂  Taglia", command=self.cut_selection))
        self.btn_undo = A(ttk.Button(tb, text="↶  Annulla", command=self.undo_cut), before=4)
        self.btn_undo.state(["disabled"])              # si attiva quando c'è un taglio
        tb.separator()
        A(ttk.Button(tb, text="◆  Cue", command=lambda: self.add_cue()))
        A(ttk.Button(tb, text="💾  Esporta", command=self.export_current,
                     style="Accent.TButton"))
        A(ttk.Button(tb, text="Esporta tutti", command=self.export_all), before=4)
        tb.separator()
        A(ttk.Button(tb, text="?", width=3, command=self.show_help))
        A(ttk.Button(tb, text="◐  Tema", command=self.toggle_theme), before=4)
        A(ttk.Button(tb, text="ⓘ  Info", command=self.show_about), before=4)
        tb.separator()
        self.btn_update = A(ttk.Button(tb, text="", style="Accent.TButton"))   # nuova versione
        self.btn_update._flow_hidden = True
        st = ttk.Frame(tb)
        self.progress = ttk.Progressbar(st, mode="indeterminate", length=self.px(120))
        self.progress.pack(side="left")
        self.v_status = tk.StringVar(value="")
        ttk.Label(st, textvariable=self.v_status, style="Dim.TLabel", width=34,
                  anchor="w").pack(side="left", padx=(8, 0))
        A(st, before=12)       # nello stesso gruppo del pulsante «Nuova versione»

        # ---------------- corpo: lista | centro | impostazioni
        body = ttk.Frame(r, style="Bg.TFrame")
        body.pack(side="top", fill="both", expand=True)
        self.body = body

        left = ttk.Frame(body, padding=(8, 4, 4, 8), width=self.px(240))
        left.pack(side="left", fill="y")
        left.pack_propagate(False)
        self.left = left
        ttk.Label(left, text="BRANI", style="Dim.TLabel").pack(anchor="w", pady=(0, 4))
        lf = tk.Frame(left, bg=C["field"])
        lf.pack(fill="both", expand=True)
        self.lst_frame = lf
        # semaforo: un pallino colorato accanto a ogni brano, allineato alle righe
        self.dots = tk.Canvas(lf, width=self.px(16), bg=C["field"], highlightthickness=0, bd=0)
        self.dots.pack(side="left", fill="y")
        self.lst = tk.Listbox(lf, bg=C["field"], fg=C["fg"], selectbackground=C["sel"],
                              selectforeground="#ffffff", highlightthickness=0, bd=0,
                              activestyle="none", font=F, exportselection=False,
                              yscrollcommand=lambda *a: self._draw_dots())
        self.lst.pack(side="left", fill="both", expand=True)
        self.lst.bind("<<ListboxSelect>>", lambda e: self._on_select())
        self.lst.bind("<Configure>", lambda e: self._draw_dots(), add="+")
        self.lst.bind("<Button-3>", self._list_menu)
        self.lst.bind("<Button-2>", self._list_menu)        # Mac: tasto destro
        self.dots.bind("<Button-1>", self._dot_click)
        ttk.Label(left, text="● pronto   ⚠ avvisi\n✓ esportato   ✗ errore\n… in analisi\n"
                  "pallino: verde ok,\n  giallo controlla,\n  rosso correggi",
                  style="Dim.TLabel", justify="left").pack(anchor="w", pady=(6, 0))

        right = ttk.Frame(body, padding=(4, 4, 8, 8))
        right.pack(side="right", fill="y")
        self._build_settings(right)
        # larghezza = quella richiesta dal contenuto (con margine e barra di
        # scorrimento), poi bloccata; l'altezza segue la finestra e i pannelli scorrono
        r.update_idletasks()
        inner_w = max(t.inner.winfo_reqwidth() for t in self.tabs)
        need = max(self.px(300), inner_w + self.px(26), self.nb.winfo_reqwidth() + self.px(16))
        right.configure(width=need)
        right.pack_propagate(False)
        self.right = right

        center = ttk.Frame(body, style="Bg.TFrame", padding=(4, 4))
        center.pack(side="left", fill="both", expand=True)
        head = ttk.Frame(center, style="Bg.TFrame")
        head.pack(fill="x")
        # il BPM grande si sistema per primo: con la finestra stretta si accorcia il titolo
        self.v_bpm_big = tk.StringVar(value="--- BPM")
        self.lbl_bpm = ttk.Label(head, textvariable=self.v_bpm_big, style="Big.TLabel")
        self.lbl_bpm.pack(side="right")
        # accanto al BPM: LED del battito (rosso sul «1», verde sugli altri) e volume del
        # metronomo (qui e non nella barra: la barra non deve andare a capo prima)
        mf = ttk.Frame(head, style="Bg.TFrame")
        ttk.Label(mf, text="Metronomo", style="Sub.TLabel").pack(side="left", padx=(0, 6))
        d = self.px(18)
        self.led = tk.Canvas(mf, width=d, height=d, bg=C["bg"], highlightthickness=0, bd=0)
        self.led.create_oval(2, 2, d - 2, d - 2, fill=C["trough"], outline="", tags="led")
        self.led.pack(side="left")
        self._led_state = None
        self._led_grid = None
        try:
            vol = float(config.load_value("volume_metronomo", 100))
        except (TypeError, ValueError):
            vol = 100.0
        self.v_metro_vol = tk.DoubleVar(value=min(200.0, max(0.0, vol)))
        self._metro_save_after = None
        ttk.Scale(mf, from_=0, to=200, variable=self.v_metro_vol, length=self.px(70),
                  command=lambda v: self._metro_vol_changed()).pack(side="left", padx=(4, 0))
        mf.pack(side="right", padx=(0, self.px(12)))
        hl = ttk.Frame(head, style="Bg.TFrame", width=10)
        hl.pack(side="left", fill="x", expand=True)
        self.v_title = tk.StringVar(value="Nessun brano")
        self.v_sub = tk.StringVar(value="Apri un brano per vedere forma d'onda e griglia")
        ttk.Label(hl, textvariable=self.v_title, style="Title.TLabel").pack(anchor="w")
        ttk.Label(hl, textvariable=self.v_sub, style="Sub.TLabel").pack(anchor="w")

        self.ov = tk.Canvas(center, height=self.px(54), bg=C["canvas"], highlightthickness=0)
        self.ov.pack(fill="x", pady=(6, 4))
        # dal basso: registro, stretch per battuta, poi la forma d'onda prende il resto
        # (così con la finestra bassa si accorcia la forma d'onda, non spariscono i pannelli)
        self.log = tk.Text(center, height=5, bg=C["logbg"], fg=C["dim"], bd=0,
                           highlightthickness=0, font=F_MONO, wrap="word", state="disabled")
        self.log.pack(side="bottom", fill="x", pady=(6, 0))
        self.sc = tk.Canvas(center, height=self.px(110), bg=C["canvas"], highlightthickness=0)
        self.sc.pack(side="bottom", fill="x")
        self.sc_lbl = ttk.Label(center, text="STRETCH PER BATTUTA  (clic su una barra per andarci "
                                             "· rosso = oltre il limite)",
                                style="Sub.TLabel", font=F_SMALL)
        self.sc_lbl.pack(side="bottom", anchor="w", pady=(6, 2))
        self.wave = tk.Canvas(center, bg=C["canvas"], highlightthickness=0, cursor="crosshair",
                              height=self.px(80))
        self.wave.pack(fill="both", expand=True)
        self._compact = None
        r.bind("<Configure>", self._on_resize, add=True)

    def _fit_minsize(self, sw, sh):
        """Misura minima calcolata dal contenuto: alla misura minima ogni scheda delle
        impostazioni sta intera (niente da scorrere) e tutti i pulsanti sono a vista."""
        r = self.root
        r.update_idletasks()
        left_min = self.px(150)
        right_w = int(self.right.cget("width"))
        min_w = max(self.px(780), left_min + right_w + self.px(260))
        tabs_h = max(t.winfo_reqheight() for t in self.tabs)
        # intestazione delle schede e bordi del Notebook, margini del pannello
        header = max(self.px(24), self.nb.winfo_reqheight() - tabs_h)
        body_h = max(tabs_h + header + 12 + self.px(6), self.px(380))
        min_h = self.toolbar.height_for(min_w) + body_h
        min_w, min_h = min(min_w, sw - 40), min(min_h, sh - 80)
        r.minsize(min_w, min_h)
        self.min_size = (min_w, min_h)
        self._sw, self._sh = sw, sh
        self._refine_tries = 0
        r.after(100, self._refine_minsize)
        self.size_info = dict(right=right_w, tabs_h=tabs_h, header=header,
                              toolbar=self.toolbar.height_for(min_w), nb_w=self.nb.winfo_reqwidth(),
                              inner_w=[t.inner.winfo_reqwidth() for t in self.tabs],
                              inner_h=[t.inner.winfo_reqheight() for t in self.tabs])

    def _repaint_tab(self):
        try:
            tab = self.tabs[self.nb.index(self.nb.select())]
        except (tk.TclError, IndexError):
            return
        self.root.after_idle(tab.repaint)

    def _refine_minsize(self):
        """Quando la finestra è a schermo si misura lo spazio vero delle schede e si
        corregge l'altezza minima: la scheda più alta deve stare intera."""
        r = self.root
        self._refine_pending = False
        try:
            sel = self.nb.index(self.nb.select())
            tab = self.tabs[sel]
            if not r.winfo_ismapped() or tab.view.winfo_height() <= 1:
                self._refine_tries += 1
                if self._refine_tries < 50:
                    r.after(100, self._refine_minsize)
                return
            # le misure valgono solo se la disposizione è già assestata (durante un
            # ridimensionamento la finestra cambia prima dei riquadri interni)
            rh, th, bh = r.winfo_height(), self.toolbar.winfo_height(), self.body.winfo_height()
            nh, ph = self.nb.winfo_height(), self.right.winfo_height()
            if abs(rh - th - bh) > 2 or abs(bh - ph) > 2 or tab.view.winfo_height() >= nh:
                self._refine_tries += 1
                if self._refine_tries < 200:
                    r.after(100, self._refine_minsize)
                return
            min_w, min_h = self.min_size
            overhead = r.winfo_height() - tab.view.winfo_height()
            overhead += self.toolbar.height_for(min_w) - self.toolbar.winfo_height()
            tabs_h = max(t.winfo_reqheight() for t in self.tabs)
            need = min(max(tabs_h + 1 + overhead, self.px(380)), self._sh - 80)
            if need != min_h:
                self.min_size = (min_w, need)
                r.minsize(min_w, need)
            self.size_info["min_h_corretta"] = need
        except tk.TclError:
            pass

    def _on_resize(self, e=None):
        """Finestra ridimensionata: lista brani più stretta e pannelli bassi più corti
        quando lo spazio è poco, così tutto resta a vista."""
        if e is not None and e.widget is not self.root:
            return
        w, h = self.root.winfo_width(), self.root.winfo_height()
        if w <= 1:
            return
        lw = int(min(self.px(240), max(self.px(150), w * 0.19)))
        if abs(int(self.left.cget("width")) - lw) > 2:
            self.left.configure(width=lw)
        compact = h < self.px(700)
        if compact != self._compact:
            self._compact = compact
            self.sc.configure(height=self.px(64 if compact else 110))
            self.log.configure(height=3 if compact else 5)
        if getattr(self, "min_size", None) and not getattr(self, "_refine_pending", False):
            self._refine_pending = True
            self.root.after_idle(self._refine_minsize)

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
        self.v_enginedj = tk.BooleanVar(value=False)    # BETA, spenta di base
        self.v_format = tk.StringVar(value=FORMAT_OPTS[0][0])
        self.v_pitch = tk.StringVar(value=PITCH_OPTS[0][0])
        self.v_sections = tk.BooleanVar(value=True)
        self.v_ai = tk.BooleanVar(value=False)
        self.v_ai_beats = tk.BooleanVar(value=True)     # l'AI corregge i battiti fuori tempo
        self.v_elastic = tk.BooleanVar(value=False)     # solo griglia elastica
        self.v_marks = tk.StringVar(value=MARKS_OPTS[0][0])   # marcatori: battuta / battito
        self.v_width = tk.DoubleVar(value=130.0)
        self.v_warm = tk.DoubleVar(value=40.0)
        self.v_comp = tk.DoubleVar(value=30.0)
        self.v_comp_on = tk.BooleanVar(value=False)
        self.v_norm = tk.BooleanVar(value=False)
        self.v_norm_how = tk.StringVar(value=NORM_OPTS[0][0])
        self.v_width_on = tk.BooleanVar(value=True)
        self.v_warm_on = tk.BooleanVar(value=True)
        self.v_eq_on = tk.BooleanVar(value=False)
        self.v_eq = [tk.DoubleVar(value=0.0) for _ in EQ_BANDS]

        nb = ttk.Notebook(p)
        nb.pack(fill="both", expand=True)
        # schede corte, così ognuna sta intera nella finestra anche alla misura minima
        # (e se lo schermo è davvero piccolo, scorrono)
        names = ("Griglia", "Correzioni", "Effetti", "Export", "Analisi")
        self.tabs = [TabFrame(nb, padding=(0, 6, 4, 0)) for _ in names]
        for t, name in zip(self.tabs, names):
            nb.add(t, text=name)
        tab_grid, tab_fix, tab_sound, tab_export, tab_info = (t.inner for t in self.tabs)
        self.nb = nb
        if sys.platform == "darwin":
            nb.bind("<<NotebookTabChanged>>", lambda e: self._repaint_tab(), add=True)

        # solo griglia elastica: l'audio resta l'originale e si spengono i comandi che
        # servono a cambiarlo (elenco in self._elastic_off)
        # accanto, i marcatori della griglia elastica: uno per battuta o uno per battito
        # (stessa riga, così la scheda non si allunga oltre 800x600)
        er = ttk.Frame(tab_grid)
        er.pack(fill="x", pady=(0, 6))
        self.cb_elastic = ttk.Checkbutton(er, text="Solo griglia elastica",
                                          variable=self.v_elastic, style="Toolbutton")
        self.cb_elastic.pack(side="left", fill="x", expand=True)
        self.cb_marks = ttk.Combobox(er, textvariable=self.v_marks, width=11, state="readonly",
                                     values=[o[0] for o in MARKS_OPTS])
        self.cb_marks.pack(side="left", padx=(6, 0))
        self.cb_marks.state(["disabled"])            # si accende con la griglia elastica
        off = []
        g = ttk.Labelframe(tab_grid, text="Griglia", padding=8)
        g.pack(fill="x")
        w = ttk.Radiobutton(g, text="Per battuta – conserva il groove", value="bar",
                            variable=self.v_mode)
        w.grid(row=0, column=0, columnspan=2, sticky="w")
        off.append(w)
        w = ttk.Radiobutton(g, text="Per battito – tutto quantizzato", value="beat",
                            variable=self.v_mode)
        w.grid(row=1, column=0, columnspan=2, sticky="w", pady=(0, 6))
        off.append(w)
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
            ("Cambio di BPM", ttk.Combobox(g, width=17, state="readonly",
                                                   textvariable=self.v_pitch,
                                                   values=[o[0] for o in PITCH_OPTS])),
        ]
        for i, (lab, w) in enumerate(rows, start=2):
            ttk.Label(g, text=lab).grid(row=i, column=0, sticky="w", pady=2)
            w.grid(row=i, column=1, sticky="e", pady=2)
        off += [w for _lab, w in rows[1:]]       # «Battiti per battuta» serve anche all'elastica
        self.cb_bpm = rows[1][1]
        # «Riferimento» e Mediana/Media sulla stessa riga (lascia posto a «Solo griglia
        # elastica» senza allungare la scheda oltre 800x600)
        ttk.Label(g, text="Riferimento").grid(row=8, column=0, sticky="w", pady=(4, 0))
        rf = ttk.Frame(g)
        rf.grid(row=8, column=1, sticky="e", pady=(4, 0))
        w = ttk.Checkbutton(g, text="Rileva i cambi di tempo voluti", variable=self.v_sections)
        w.grid(row=10, column=0, columnspan=2, sticky="w", pady=(6, 0))
        off.append(w)
        from . import ai
        ai_ok, ai_why = ai.available()
        aif = ttk.Frame(g)
        aif.grid(row=11, column=0, columnspan=2, sticky="w", pady=(2, 0))
        self.cb_ai_beats = ttk.Checkbutton(aif, text="Battiti con l'AI", variable=self.v_ai_beats)
        self.cb_ai_beats.pack(side="left")
        self.cb_ai = ttk.Checkbutton(aif, text="«1» con l'AI", variable=self.v_ai)
        self.cb_ai.pack(side="left", padx=(self.px(10), 0))
        if not ai_ok:
            self.cb_ai.state(["disabled"])
            self.cb_ai_beats.state(["disabled"])
            self.v_ai.set(False)
            self.v_ai_beats.set(False)
        ttk.Label(g, text=("corregge battiti e «1»; più lento" if ai_ok else ai_why),
                  style="Dim.TLabel", wraplength=self.px(250), justify="left").grid(
            row=12, column=0, columnspan=2, sticky="w")
        self.ai_ok = ai_ok
        w = ttk.Radiobutton(rf, text="Mediana", value="median", variable=self.v_target)
        w.pack(side="left")
        off.append(w)
        w = ttk.Radiobutton(rf, text="Media", value="mean", variable=self.v_target)
        w.pack(side="left", padx=(12, 0))
        off.append(w)
        g.columnconfigure(1, weight=1)

        c = ttk.Labelframe(tab_fix, text="Correzioni", padding=8)
        c.pack(fill="x")
        r1 = ttk.Frame(c)
        r1.pack(fill="x")
        ttk.Label(r1, text="Sposta «1»").pack(side="left")
        ttk.Button(r1, text="▶", width=3, command=lambda: self.shift_one(1)).pack(side="right")
        ttk.Button(r1, text="◀", width=3, command=lambda: self.shift_one(-1)).pack(side="right", padx=(0, 4))
        ttk.Label(c, text="oppure tasto destro sulla forma d'onda (vista Originale)",
                  style="Dim.TLabel", wraplength=self.px(250), justify="left").pack(anchor="w", pady=(2, 6))
        rb2 = ttk.Frame(c)
        rb2.pack(fill="x")
        ttk.Label(rb2, text="Battiti spostati a mano").pack(side="left")
        ttk.Button(rb2, text="Annulla", command=self.reset_beats).pack(side="right")
        ttk.Label(c, text="Trascina una linea della griglia per spostare un battito; "
                          "con Maiusc sposti anche tutti quelli dopo.",
                  style="Dim.TLabel", wraplength=self.px(250), justify="left").pack(anchor="w", pady=(2, 6))
        r2 = ttk.Frame(c)
        r2.pack(fill="x")
        ttk.Label(r2, text="BPM letto").pack(side="left")
        ttk.Button(r2, text="↺", width=3, command=self.reset_range).pack(side="right")
        ttk.Button(r2, text="×2", width=3, command=lambda: self.scale_tempo(2.0)).pack(side="right", padx=(0, 4))
        ttk.Button(r2, text="÷2", width=3, command=lambda: self.scale_tempo(0.5)).pack(side="right", padx=(0, 4))
        self.v_range = tk.StringVar(value=f"ricerca BPM {DEFAULT_MIN_BPM:g}–{DEFAULT_MAX_BPM:g}")
        ttk.Label(c, textvariable=self.v_range, style="Dim.TLabel").pack(anchor="w", pady=(2, 6))
        r3 = ttk.Frame(c)
        r3.pack(fill="x")
        ttk.Label(r3, text="Tagli").pack(side="left")
        ttk.Button(r3, text="Annulla tutti", command=lambda: self.undo_cut(True)).pack(side="right")
        ttk.Button(r3, text="↶", width=3, command=self.undo_cut).pack(side="right", padx=(0, 4))
        self.v_cuts = tk.StringVar(value="nessun taglio")
        ttk.Label(c, textvariable=self.v_cuts, style="Dim.TLabel").pack(anchor="w", pady=(2, 0))
        ttk.Label(c, text="Seleziona trascinando sulla forma d'onda, poi «✂ Taglia» o Canc; "
                          "Ctrl+Z annulla.",
                  style="Dim.TLabel", wraplength=self.px(250), justify="left").pack(anchor="w", pady=(2, 4))
        r4 = ttk.Frame(c)
        r4.pack(fill="x")
        ttk.Label(r4, text="Tonalità").pack(side="left")
        self.KEY_OPTS = [T("automatica")] + [T(key_label(k)) for k in KEY_IDS]
        self.v_key = tk.StringVar(value="automatica")
        cb = ttk.Combobox(r4, textvariable=self.v_key, values=self.KEY_OPTS, state="readonly",
                          width=24, height=14)
        cb.pack(side="right")
        cb.bind("<<ComboboxSelected>>", lambda e: self._key_changed())
        self.cb_key = cb

        fx = ttk.Labelframe(tab_sound, text="Effetti", padding=8)
        fx.pack(fill="x")
        ttk.Checkbutton(fx, text="Effetti attivi", variable=self.v_fx,
                        style="Toolbutton").pack(fill="x", pady=(0, 2))
        ttk.Label(fx, text="Accende tutti quelli abilitati qui sotto.", style="Dim.TLabel"
                  ).pack(anchor="w", pady=(0, 4))

        # una riga per effetto: casella, cursore, valore
        rows = ttk.Frame(fx)
        rows.pack(fill="x")
        rows.columnconfigure(1, weight=1)
        self.v_width_lbl = tk.StringVar(value="130%")
        self.v_warm_lbl = tk.StringVar(value="40%")
        self.v_comp_lbl = tk.StringVar(value="30%")
        for i, (txt, on, var, lo, hi, lv) in enumerate([
                ("Ampiezza stereo", self.v_width_on, self.v_width, 100, 160, self.v_width_lbl),
                ("Calore", self.v_warm_on, self.v_warm, 0, 100, self.v_warm_lbl),
                ("Compressore", self.v_comp_on, self.v_comp, 0, 100, self.v_comp_lbl)]):
            ttk.Checkbutton(rows, text=txt, variable=on).grid(row=i, column=0, sticky="w",
                                                              padx=(0, 6), pady=2)
            ttk.Scale(rows, from_=lo, to=hi, variable=var, orient="horizontal").grid(
                row=i, column=1, sticky="ew")
            ttk.Label(rows, textvariable=lv, width=5, anchor="e").grid(row=i, column=2, sticky="e")

        req = ttk.Frame(fx)
        req.pack(fill="x", pady=(8, 0))
        ttk.Checkbutton(req, text="Equalizzazione", variable=self.v_eq_on).pack(side="left")
        ttk.Button(req, text="Azzera", command=self.reset_eq).pack(side="right")
        self.v_eq_lbl = [tk.StringVar(value="0,0 dB") for _ in EQ_BANDS]
        self.sc_eq = []
        grid = ttk.Frame(fx)
        grid.pack(fill="x", pady=(2, 0))
        grid.columnconfigure(1, weight=1)
        for i, ((_f0, _k, lab), var, lv) in enumerate(zip(EQ_BANDS, self.v_eq, self.v_eq_lbl)):
            ttk.Label(grid, text=lab, style="Dim.TLabel").grid(row=i, column=0, sticky="w",
                                                               padx=(0, 6))
            sc = ttk.Scale(grid, from_=-EQ_MAX_DB, to=EQ_MAX_DB, variable=var,
                           orient="horizontal")
            sc.grid(row=i, column=1, sticky="ew", pady=1)
            sc.bind("<Double-Button-1>", lambda e, v=var: v.set(0.0))   # doppio clic = 0 dB
            ttk.Label(grid, textvariable=lv, width=8, anchor="e").grid(row=i, column=2, sticky="e")
            self.sc_eq.append(sc)

        self.v_fx_note = tk.StringVar(value="")
        ttk.Label(fx, text="Filtri a fase zero, senza distorsione; bassi al centro. "
                           "Doppio clic su un cursore EQ = 0 dB.",
                  style="Dim.TLabel", wraplength=self.px(270), justify="left").pack(anchor="w", pady=(6, 0))
        ttk.Label(fx, textvariable=self.v_fx_note, style="Warn.TLabel",
                  wraplength=self.px(270), justify="left").pack(anchor="w")

        self._fx_frame = fx
        e = ttk.Labelframe(tab_export, text="Export", padding=8)
        e.pack(fill="x")
        ttk.Label(e, text="Formato").grid(row=0, column=0, sticky="w", pady=2)
        ttk.Combobox(e, width=11, state="readonly", textvariable=self.v_format,
                     values=[o[0] for o in FORMAT_OPTS]).grid(row=0, column=1, sticky="e", pady=2)
        ttk.Label(e, text="Bit").grid(row=1, column=0, sticky="w", pady=2)
        ttk.Combobox(e, width=11, state="readonly", textvariable=self.v_bits,
                     values=[o[0] for o in BITS_OPTS]).grid(row=1, column=1, sticky="e", pady=2)
        ttk.Label(e, text="Motore stretch").grid(row=2, column=0, sticky="w", pady=2)
        ttk.Combobox(e, width=17, state="readonly", textvariable=self.v_engine,
                     values=[o[0] for o in ENGINE_OPTS]).grid(row=2, column=1, sticky="e", pady=2)
        rb = ("Rubber Band trovato ✓ (facoltativo)" if rubberband_available()
              else "Trasparente: il 98% del brano resta identico all'originale")
        ttk.Label(e, text=rb, style="Dim.TLabel", wraplength=self.px(250), justify="left").grid(
            row=3, column=0, columnspan=2, sticky="w")
        ttk.Checkbutton(e, text="Marker per ogni battuta", variable=self.v_markers).grid(
            row=4, column=0, columnspan=2, sticky="w", pady=(4, 0))
        ttk.Checkbutton(e, text="Copia con metronomo", variable=self.v_clickcopy).grid(
            row=5, column=0, columnspan=2, sticky="w")
        ttk.Checkbutton(e, text="Report e grafico", variable=self.v_report).grid(
            row=6, column=0, columnspan=2, sticky="w")
        self.cb_djgrid = ttk.Checkbutton(e, text="Griglia e cue per i software DJ",
                                         variable=self.v_djgrid)
        self.cb_djgrid.grid(
            row=7, column=0, columnspan=2, sticky="w")
        ttk.Checkbutton(e, text="Volume finale", variable=self.v_norm).grid(
            row=8, column=0, sticky="w", pady=(6, 0))
        ttk.Combobox(e, textvariable=self.v_norm_how, values=[o[0] for o in NORM_OPTS],
                     state="readonly", width=19).grid(row=8, column=1, sticky="e", pady=(6, 0))
        ttk.Label(e, text="Tutti i brani alla stessa forza (LUFS), alzando o abbassando il "
                          "volume senza limiter; il picco resta sotto −0,3 dB.", style="Dim.TLabel",
                  wraplength=self.px(250), justify="left").grid(row=9, column=0, columnspan=2,
                                                               sticky="w")
        # BETA: griglia scritta nel database di Engine DJ (spenta, con avviso all'accensione)
        # (il pulsante sulla riga sotto: sulla stessa riga la scheda si allargava oltre 800x600)
        # «Griglia e cue per i software DJ» resta attiva: con la griglia elastica scrive
        # il file per Traktor Pro 4
        off += [w for w in e.winfo_children()
                if isinstance(w, (ttk.Combobox, ttk.Checkbutton, ttk.Button))
                and w is not self.cb_djgrid]
        ttk.Checkbutton(e, text="Griglia in Engine DJ (BETA)", variable=self.v_enginedj,
                        command=self._engine_toggled).grid(row=10, column=0, columnspan=2,
                                                           sticky="w", pady=(6, 0))
        ttk.Button(e, text="Aggiorna", command=self.engine_update_all).grid(
            row=11, column=1, sticky="e")
        e.columnconfigure(1, weight=1)
        off += self._controls_in(self._fx_frame)
        self._elastic_off = off + [self.cb_fx_bar, self.rb_sync, self.btn_ab, self.btn_cut]

        a = ttk.Labelframe(tab_info, text="Analisi", padding=8)
        a.pack(fill="both", expand=True)
        self.info_rows = []
        for i in range(13):
            k = tk.StringVar()
            v = tk.StringVar()
            ttk.Label(a, textvariable=k, style="Dim.TLabel").grid(row=i, column=0, sticky="w")
            ttk.Label(a, textvariable=v, style="Val.TLabel", wraplength=self.px(170),
                      justify="right").grid(row=i, column=1, sticky="e", padx=(6, 0))
            self.info_rows.append((k, v))
        a.columnconfigure(1, weight=1)
        self.v_warn = tk.StringVar()
        ttk.Label(a, textvariable=self.v_warn, style="Warn.TLabel", wraplength=self.px(270),
                  justify="left").grid(row=14, column=0, columnspan=2, sticky="w", pady=(6, 0))

        for v in (self.v_mode, self.v_bpb, self.v_bpm, self.v_round, self.v_target,
                  self.v_maxs, self.v_intro, self.v_bits, self.v_engine,
                  self.v_markers, self.v_clickcopy, self.v_report, self.v_djgrid,
                  self.v_enginedj, self.v_format, self.v_pitch, self.v_sections, self.v_ai, self.v_ai_beats,
                  self.v_fx, self.v_width, self.v_warm, self.v_width_on, self.v_warm_on,
                  self.v_eq_on, *self.v_eq, self.v_comp, self.v_comp_on, self.v_norm,
                  self.v_norm_how, self.v_elastic, self.v_marks):
            v.trace_add("write", lambda *a: self._on_var_change())
        self.v_elastic.trace_add("write", lambda *a: self._elastic_ui())

    @staticmethod
    def _controls_in(w):
        """Tutti i comandi (pulsanti, caselle, cursori, menu) dentro un riquadro."""
        out = []
        for c in w.winfo_children():
            if isinstance(c, (ttk.Button, ttk.Checkbutton, ttk.Radiobutton, ttk.Scale,
                              ttk.Combobox, ttk.Spinbox)):
                out.append(c)
            out += App._controls_in(c)
        return out

    def elastic_on(self):
        try:
            return bool(self.v_elastic.get())
        except (AttributeError, tk.TclError):
            return False

    def _elastic_ui(self):
        """«Solo griglia elastica»: spegne i comandi che cambiano l'audio (riaccesi quando
        la si toglie) e porta la vista sull'originale."""
        on = self.elastic_on()
        for w in getattr(self, "_elastic_off", ()):
            try:
                w.state(["disabled"] if on else ["!disabled"])
            except tk.TclError:
                pass
        if hasattr(self, "cb_marks"):                # i marcatori servono solo all'elastica
            self.cb_marks.state(["!disabled"] if on else ["disabled"])
        if on and self.v_synced.get():
            self.v_synced.set(False)
            self._view_changed()
        if on and not self._loading_vars:
            self.v_status.set("Griglia elastica: audio originale, la griglia segue i battiti")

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
        for k in ("<b>", "<B>"):
            r.bind(k, self._key(self._toggle_view))
        for n in range(MAX_CUES):                          # 1–8: hot cue in quel posto
            r.bind(f"<Key-{n + 1}>", self._key(lambda n=n: self.add_cue(n)))
        r.bind("<Control-o>", lambda e: self.open_files())
        r.bind("<Control-s>", lambda e: self.export_current())
        for k in ("<Delete>", "<BackSpace>", "<KP_Delete>"):
            r.bind(k, self._key(self.cut_selection))
        r.bind("<Control-z>", self._key(self.undo_cut))
        if sys.platform == "darwin":
            r.bind("<Command-z>", self._key(self.undo_cut))
        r.bind("<Escape>", self._key(self.clear_selection))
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

    def toggle_theme(self):
        self.set_theme("chiaro" if self.theme == "scuro" else "scuro")

    def set_theme(self, name):
        """Chiaro (grigio Windows 98) o scuro, al volo, senza riavviare; la scelta resta."""
        if name not in THEMES:
            return
        self.theme = name
        C.clear()
        C.update(THEMES[name])
        self.root.configure(bg=C["bg"])
        self._style()
        self.lst.configure(bg=C["field"], fg=C["fg"], selectbackground=C["sel"])
        self.lst_frame.configure(bg=C["field"])
        self.dots.configure(bg=C["field"])
        self._draw_dots()
        self.led.configure(bg=C["bg"])
        self._led_state = "ridisegna"             # colori del tema nuovo al prossimo giro
        for cv in (self.ov, self.sc, self.wave):
            cv.configure(bg=C["canvas"])
        self.log.configure(bg=C["logbg"], fg=C["dim"])
        self.redraw()
        config.save_value("tema", name)
        self._log("Tema " + ("chiaro" if name == "chiaro" else "scuro"))

    def _schedule_save_defaults(self):
        """Salva le impostazioni generali poco dopo l'ultima modifica (non a ogni scatto)."""
        if self._save_after:
            self.root.after_cancel(self._save_after)
        self._save_after = self.root.after(1500, self._save_defaults)

    def _save_defaults(self):
        self._save_after = None
        config.save_defaults(self.defaults)

    def _quit(self):
        self.player.stop()
        if self._save_after:
            self.root.after_cancel(self._save_after)
            self._save_defaults()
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
            light = update.check_light()
            if light:
                self._post("update_light", light)
                return
            r = update.check(with_assets=True)
            if r:
                self._post("update", *r)
        threading.Thread(target=work, daemon=True).start()

    def check_updates_now(self, parent=None):
        """Pulsante «Cerca aggiornamenti» (finestra Info): controlla subito su GitHub."""
        from . import update
        self._log("Cerco aggiornamenti…")

        def job():
            light = update.check_light(force=True)
            if light:
                return "light", light
            r = update.check(force=True, with_assets=True)
            return ("full", r) if r else ("none", None)

        def done(res):
            kind, info = res
            if kind == "light":
                self._show_update_light(info)
            elif kind == "full":
                self._show_update(*info)
            else:
                self._log(f"Nessun aggiornamento: hai già l'ultima versione ({__version__}, "
                          f"build {__build__})")
            if kind != "none":
                msg = "È disponibile un aggiornamento: premi il pulsante «⬆» nella barra in alto."
            else:
                msg = f"Hai già l'ultima versione ({__version__}, build {__build__})."
            messagebox.showinfo("Aggiorna BeatSync", msg, parent=parent or self.root)
        self.submit("Cerco aggiornamenti…", job, done, key=("update_check",))

    def _show_update_light(self, info):
        self.btn_update.config(text=f"⬆ Aggiorna a {info['versione']}",
                               command=lambda: self.install_update_light(info))
        self.toolbar.show(self.btn_update)
        self.root.after_idle(self._refine_minsize)
        self._log(f"È disponibile BeatSync {info['versione']} (build {info['build']}): "
                  "aggiornamento leggero, pochi KB")

    def install_update_light(self, info):
        """Aggiornamento leggero: scarica solo il codice (pochi KB), lo controlla, lo mette
        nella cartella app e riapre BeatSync. Quella di prima resta in app_precedente."""
        import webbrowser
        from . import update
        if not messagebox.askyesno(
                "Aggiorna BeatSync",
                f"Scaricare BeatSync {info['versione']} (build {info['build']})?\n\n"
                "Si scarica solo il programma (pochi KB): al termine BeatSync si riapre da "
                "solo. Le impostazioni restano."):
            return
        self.btn_update.state(["disabled"])

        def job():
            try:
                return True, update.download_light(info)
            except Exception as e:  # noqa: BLE001
                return False, e

        def done(res):
            ok, det = res
            self.btn_update.state(["!disabled"])
            if not ok:
                self._log(f"Aggiornamento non riuscito ({det}): apro la pagina della versione")
                if info.get("pagina"):
                    webbrowser.open(info["pagina"])
                return
            self._log(f"Aggiornamento {det['versione']} (build {det['build']}) installato: "
                      "riapro BeatSync")
            try:
                update.restart()
            except Exception as e:  # noqa: BLE001
                messagebox.showinfo("Aggiorna BeatSync", "Aggiornamento installato: chiudi e "
                                    f"riapri BeatSync per usarlo.\n({e})")
                return
            self.root.after(600, self.root.destroy)
        self.submit("Scarico l'aggiornamento…", job, done, key=("update",))

    def _show_update(self, tag, url, assets=None):
        self.btn_update.config(text=f"⬆ Nuova versione {tag}",
                               command=lambda: self.install_update(tag, url, assets or {}))
        self.toolbar.show(self.btn_update)
        self.root.after_idle(self._refine_minsize)     # la barra può avere una riga in più
        self._log(f"È disponibile BeatSync {tag}: {url}")

    def install_update(self, tag, url, assets):
        """Aggiornamento in un clic: scarica il pacchetto giusto e lo apre. Se non si può
        (programma avviato dal codice, pacchetto mancante, errore) apre la pagina."""
        import webbrowser
        from . import update
        name = update.asset_for_this_computer(assets)
        if not (update.can_self_update() and name):
            webbrowser.open(url)
            return
        mac = sys.platform == "darwin"
        if not messagebox.askyesno(
                "Aggiorna BeatSync",
                f"Scaricare BeatSync {tag} ({name})?\n\n" +
                ("Al termine si apre il Finder con la nuova app: trascinala in Applicazioni "
                 "al posto della vecchia." if mac else
                 "Al termine parte l'installer e BeatSync si chiude: le impostazioni restano.")):
            return
        dest = os.path.join(update.download_folder(), name)
        self.btn_update.state(["disabled"])

        def progress(done, total):
            if total:
                self.ui_q.put(("status", f"Scarico l'aggiornamento… {done * 100 // total}%"))

        def job():
            try:
                update.download(assets[name], dest, progress)
                return True, update.prepare(dest, tag)
            except Exception as e:  # noqa: BLE001  qualsiasi errore: si apre la pagina
                return False, e

        def done(res):
            ok, info = res
            self.btn_update.state(["!disabled"])
            if not ok:
                self._log(f"Aggiornamento non riuscito ({info}): apro la pagina della versione")
                webbrowser.open(url)
                return
            self._log(f"Aggiornamento {tag}: {info}")
            if not mac:
                self.root.after(800, self.root.destroy)    # l'installer sostituisce i file
        self.submit("Scarico l'aggiornamento…", job, done, key=("update",))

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
                    self._show_update(*msg[1:])
                elif kind == "update_light":
                    self._show_update_light(msg[1])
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
        self._update_led()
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
            restored = first_time and t.restore()
            if t.cuts:                     # tagli ripresi dalla memoria: forma d'onda nuova
                t.peaks_orig = Peaks(t.audio, t.sr)
                self._post("refresh")
            if restored:
                # già analizzato in passato e il file non è cambiato: niente nuova analisi
                self._an_done += 1
                self._post("progress", self._an_done, self._an_total)
                return t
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
            if tr.from_memory and tr is self.cur:
                self._load_vars(tr.settings)      # impostazioni e correzioni salvate
            src = " (dalla memoria, senza rianalizzare)" if tr.from_memory else ""
            self._log(f"{tr.name}{src}: {p.bpm_raw_median:.2f} BPM → {p.bpm_target:g} BPM, "
                      f"{len(p.bar_src_durations)} battute, stretch "
                      f"{p.bar_stretch_pct.min():+.2f}…{p.bar_stretch_pct.max():+.2f}%")
            if getattr(tr, "ai_message", None):
                self._log("  " + tr.ai_message)
            if not tr.from_memory and tr.timings_text():
                self._log("  " + tr.timings_text())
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
            if t.plan is not None and t.key is not None:
                bpm += f"  {camelot(t.key)}"
            self.lst.insert("end", f" {t.status_icon()}  {t.name}{bpm}")
        if self.cur in self.tracks:
            i = self.tracks.index(self.cur)
            self.lst.selection_clear(0, "end")
            self.lst.selection_set(i)
            self.lst.see(i)
        self.root.after_idle(self._draw_dots)

    def _key_changed(self):
        t = self.cur
        if not (t and t.analyzed):
            self.v_key.set("automatica")
            return
        i = self.KEY_OPTS.index(self.v_key.get()) if self.v_key.get() in self.KEY_OPTS[1:] else 0
        t.set_key_manual(None if i == 0 else KEY_IDS[i - 1])
        self._log("Tonalità " + ("automatica" if i == 0 else "a mano: " + self.v_key.get()))
        self.refresh_list()
        self.refresh_info()

    def _draw_dots(self):
        """Pallini del semaforo, uno per riga visibile della lista."""
        c = getattr(self, "dots", None)
        if c is None:
            return
        c.delete("all")
        cols = {"verde": C["green"], "giallo": C["yellow"], "rosso": C["red"]}
        r = self.px(4)
        x = self.px(9)
        for i, t in enumerate(self.tracks):
            bb = self.lst.bbox(i)
            if not bb:
                continue
            lev, _why = t.reliability()
            if lev is None:
                continue
            y = bb[1] + bb[3] / 2
            c.create_oval(x - r, y - r, x + r, y + r, fill=cols[lev], outline="")

    def _list_menu(self, e):
        """Tasto destro su un brano della lista: Rianalizza, Rimuovi."""
        i = self.lst.nearest(e.y)
        if not (0 <= i < len(self.tracks)):
            return
        bb = self.lst.bbox(i)
        if bb and not (bb[1] <= e.y <= bb[1] + bb[3]):
            return                                       # sotto l'ultimo brano
        t = self.tracks[i]
        if t is not self.cur:
            self.select(t)
        m = tk.Menu(self.root, tearoff=0)
        m.add_command(label=T("Rianalizza"), command=lambda: self.reanalyze(t))
        m.add_separator()
        m.add_command(label=T("Rimuovi"), command=self.remove_track)
        try:
            m.tk_popup(e.x_root, e.y_root)
        finally:
            m.grab_release()

    def reanalyze(self, t):
        """Analisi da capo con le impostazioni attuali: le correzioni a mano dei battiti
        e dell'«1» si perdono (i tagli e i cue restano)."""
        if self.play_track is t:
            self.stop_play()
        if t is self.cur:
            t.settings = self._read_vars(t.settings)
        t.from_memory = False
        t.error = None
        self._pcache = {}
        self._log(f"Rianalizzo {t.name} da capo")
        self._analyze(t)
        self.refresh_list()

    def _dot_click(self, e):
        i = self.lst.nearest(e.y)
        if 0 <= i < len(self.tracks):
            self.select(self.tracks[i])

    def _on_select(self):
        sel = self.lst.curselection()
        if sel and sel[0] < len(self.tracks):
            t = self.tracks[sel[0]]
            if t is not self.cur:
                self.select(t)

    def select(self, t):
        if self.player.playing:
            self.stop_play()
        if t is not self.cur:
            self._pcache = {}
        self.cur = t
        self.sel = None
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
            self.v_enginedj.set(getattr(s, "engine_dj", False))
            self.v_format.set(_label_of(FORMAT_OPTS, getattr(s, "out_format", "wav")))
            self.v_pitch.set(_label_of(PITCH_OPTS, getattr(s, "keep_pitch", True)))
            self.v_sections.set(getattr(s, "sections", True))
            self.v_elastic.set(bool(getattr(s, "elastic", False)))
            self.v_ai.set(bool(getattr(s, "ai_downbeat", False)) and getattr(self, "ai_ok", False))
            self.v_ai_beats.set(bool(getattr(s, "ai_beats", True)) and getattr(self, "ai_ok", False))
            self.v_fx.set(s.fx_enabled)
            self.v_width.set(round(s.fx_width * 100))
            self.v_warm.set(round(s.fx_warmth * 100))
            self.v_width_on.set(s.fx_width_on)
            self.v_warm_on.set(s.fx_warmth_on)
            self.v_eq_on.set(s.fx_eq_on)
            self.v_comp_on.set(getattr(s, "fx_comp_on", False))
            self.v_comp.set(round(getattr(s, "fx_comp", 0.3) * 100))
            self.v_norm.set(getattr(s, "normalize", False))
            how = (getattr(s, "norm_mode", "lufs"), float(getattr(s, "lufs_target", -14.0)))
            lab = next((o[0] for o in NORM_OPTS if o[1] == how or
                        (how[0] == "peak" and o[1][0] == "peak")), None)
            if lab is None:                          # obiettivo fuori elenco (da impostazioni.json)
                lab = f"{how[1]:g} LUFS".replace("-", "−")
            self.v_norm_how.set(lab)
            self.v_marks.set(_label_of(MARKS_OPTS, bool(getattr(s, "elastic_beats", False))))
            for var, g in zip(self.v_eq, s.fx_eq):
                var.set(float(g))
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
        s.engine_dj = bool(self.v_enginedj.get())
        s.out_format = _value_of(FORMAT_OPTS, self.v_format.get())
        s.keep_pitch = bool(_value_of(PITCH_OPTS, self.v_pitch.get()))
        s.sections = bool(self.v_sections.get())
        s.elastic = bool(self.v_elastic.get())
        s.ai_downbeat = bool(self.v_ai.get()) and getattr(self, "ai_ok", False)
        s.ai_beats = bool(self.v_ai_beats.get()) and getattr(self, "ai_ok", False)
        s.fx_enabled = bool(self.v_fx.get())
        try:
            s.fx_width = round(min(160.0, max(100.0, float(self.v_width.get())))) / 100.0
            s.fx_warmth = round(min(100.0, max(0.0, float(self.v_warm.get())))) / 100.0
        except (ValueError, tk.TclError):
            pass
        s.fx_width_on = bool(self.v_width_on.get())
        s.fx_warmth_on = bool(self.v_warm_on.get())
        s.fx_eq_on = bool(self.v_eq_on.get())
        s.fx_comp_on = bool(self.v_comp_on.get())
        s.normalize = bool(self.v_norm.get())
        s.elastic_beats = bool(_value_of(MARKS_OPTS, self.v_marks.get()))
        how = dict(NORM_OPTS).get(self.v_norm_how.get())
        if how is not None:
            s.norm_mode = how[0]
            if how[0] == "lufs":
                s.lufs_target = how[1]
        try:
            s.fx_comp = round(min(100.0, max(0.0, float(self.v_comp.get())))) / 100.0
        except (ValueError, tk.TclError):
            pass
        try:
            # passi di 0,5 dB, da −6 a +6
            s.fx_eq = tuple(round(min(EQ_MAX_DB, max(-EQ_MAX_DB, float(v.get()))) * 2) / 2
                            for v in self.v_eq)
        except (ValueError, tk.TclError):
            pass
        return s

    def _fx_labels(self):
        try:
            self.v_width_lbl.set(f"{round(float(self.v_width.get()))}%")
            self.v_warm_lbl.set(f"{round(float(self.v_warm.get()))}%")
            self.v_comp_lbl.set(f"{round(float(self.v_comp.get()))}%")
            for var, lv in zip(self.v_eq, self.v_eq_lbl):
                g = round(float(var.get()) * 2) / 2
                lv.set(("+" if g > 0 else "") + f"{g:.1f} dB".replace(".", ","))
        except (ValueError, tk.TclError, AttributeError):
            pass

    def reset_eq(self):
        for var in self.v_eq:
            var.set(0.0)

    def fx_description(self, s):
        act = active_effects(s)
        if not act:
            base = ("Effetti disattivati" if not s.fx_enabled else
                    "Effetti attivi ma nessuno abilitato (o tutti a zero)")
            return base + self._norm_text(s)
        parts = []
        if "stereo" in act:
            parts.append(f"stereo {round(s.fx_width * 100)}%")
        if "calore" in act:
            parts.append(f"calore {round(s.fx_warmth * 100)}%")
        if "comp" in act:
            parts.append(f"compressore {round(s.fx_comp * 100)}%")
        if "eq" in act:
            parts.append("EQ " + " ".join((f"{g:+.1f}" if g else "0").replace(".", ",")
                                          for g in s.fx_eq) + " dB")
        txt = "Effetti attivi: " + ", ".join(parts)
        return txt + self._norm_text(s)

    @staticmethod
    def _norm_text(s):
        if not s.normalize:
            return ""
        if getattr(s, "norm_mode", "lufs") == "peak":
            return "; volume finale: picco a −0,3 dB"
        return f"; volume finale a {s.lufs_target:g} LUFS".replace("-", "−")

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
        self._schedule_save_defaults()
        if not t:
            return
        if t.only_fx_changed(s):
            t.set_fx(s)
            self._log(self.fx_description(s))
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
        """Cambio tra Originale e Sincronizzato. Se si sta ascoltando, l'ascolto continua
        nell'altra versione dallo stesso punto del brano (confronto A/B)."""
        if self.v_synced.get() and self.elastic_on():     # griglia elastica: solo originale
            self.v_synced.set(False)
            return
        t = self.cur
        synced = self.v_synced.get()
        resume = False
        if self.player.playing:
            pos = self.player.position()
            same = self.play_track is t and self.play_synced != bool(synced)
            if pos is not None and same and t is not None and t.analyzed:
                self.cursor = pos                 # posizione nella versione di prima
                if not self._ab_switch(t, bool(synced), self._map_time(t, pos, synced)):
                    self.stop_play()
                    resume = True
            else:
                self.stop_play()
        if t and t.analyzed:
            span = self.view[1] - self.view[0]
            c = self._map_time(t, (self.view[0] + self.view[1]) / 2, synced)
            self.view = [c - span / 2, c + span / 2]
            self.cursor = self._map_time(t, self.cursor, synced)
            if self.sel and self.sel_synced != synced:
                self.sel = (self._map_time(t, self.sel[0], synced),
                            self._map_time(t, self.sel[1], synced))
                self.sel_synced = synced
            self._clamp_view()
            if synced:
                self.ensure_preview(t)
        self.refresh_all()
        if resume:
            self.start_play()

    def _ab_switch(self, t, synced, pos):
        """A/B senza interruzioni: se l'altra versione è già pronta, il lettore cambia
        audio senza fermare l'uscita (dissolvenza di 10 ms). → True se fatto."""
        hit = self._pcache.get(synced)
        switch = getattr(self.player, "switch", None)
        if hit is None or hit[0] != self._play_key(t, synced) or switch is None:
            return False
        if not switch(hit[1], t.sr, pos, prepared=True, click=hit[2]):
            return False
        self.play_synced = synced
        times, down, _ = t.grid_synced() if synced else t.grid_original()
        self._led_grid = (np.asarray(times, float), np.asarray(down, bool))
        return True

    def _prepare_other(self, t, synced):
        """Mentre si ascolta una versione, l'altra si prepara in sottofondo per A/B."""
        other = not synced
        if not t.analyzed or (other and self.elastic_on()):
            return
        key = self._play_key(t, other)
        hit = self._pcache.get(other)
        if hit is not None and hit[0] == key:
            return

        def job():
            y, click = t.playback_parts(other)
            return Player.prepare(y), click

        def done(res):
            if self.cur is t:
                self._pcache[other] = (key, res[0], res[1])
        self.submit("Preparo l'altra versione per A/B…", job, done, key=("play_other",))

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
        if not (t and t.analyzed and t.plan is not None):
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
        xs = self._t2x(t.grid_beats(), w)
        i = int(np.argmin(np.abs(xs - x)))
        return i if abs(xs[i] - x) <= px else None

    def _wave_hover(self, e):
        if self._cue_hit(e.x, e.y) is not None:
            cur = "hand2"
        elif self._beat_near(e.x) is not None:
            cur = "sb_h_double_arrow"
        else:
            cur = ""
        self.wave.config(cursor=cur)
        self._hover_limit(e.x)

    def _flagged_bar_at(self, x):
        """Battuta oltre il limite di stretch sotto il mouse (indice), o None."""
        t = self.cur
        if not (t and t.plan is not None and t.plan.flagged_bars):
            return None
        tm = self._x2t(x)
        synced = bool(self.v_synced.get())
        for i in t.plan.flagged_bars:
            if synced:
                a, b = t.bar_time_synced(i), t.bar_time_synced(i + 1)
            else:
                d = t.analysis.downbeats
                if i + 1 >= len(d):
                    continue
                a, b = float(d[i]), float(d[i + 1])
            if a <= tm < b:
                return i
        return None

    def _hover_limit(self, x):
        """Passando sopra una zona rossa tratteggiata: spiega che cos'è nella barra di
        stato (non è una selezione e non si toglie con un clic)."""
        if self.sel:                        # la barra di stato mostra la selezione
            return
        i = self._flagged_bar_at(x)
        if i is None:
            if getattr(self, "_limit_msg", None) and self.v_status.get() == self._limit_msg:
                self.v_status.set("")
            self._limit_msg = None
            return
        t = self.cur
        msg = (f"Battuta {i + 1}: stretch {t.plan.bar_stretch_pct[i]:+.1f}%, oltre il limite di "
               f"±{t.settings.max_stretch:g}% · controlla la griglia qui (vista Originale) "
               f"o alza «Limite stretch %»").replace(".", ",")
        self._limit_msg = msg
        self.v_status.set(msg)

    @staticmethod
    def _alt_down(e):
        """Alt (Option sul Mac) premuto durante l'evento del mouse."""
        mask = 0x20000 if sys.platform.startswith("win") else (
            0x0010 if sys.platform == "darwin" else 0x0008)
        return bool(getattr(e, "state", 0) & mask)

    def _wave_drag(self, e):
        if not self._drag:
            return
        if self._drag.get("cue") is not None:
            h = max(1, self.wave.winfo_height())
            self.wave.delete("dragline")
            self.wave.create_line(e.x, 0, e.x, h, fill=self._drag["col"], width=2, dash=(4, 2),
                                  tags="dragline")
            self._drag["x"] = e.x
            return
        if self._drag.get("sel"):
            self._drag["x"] = e.x
            if abs(e.x - self._drag["x0"]) >= SEL_MIN_PX:
                self._set_selection(self._drag["t0"], self._x2t(e.x))
                self._draw_selection()
            return
        h = max(1, self.wave.winfo_height())
        self.wave.delete("dragline")
        self.wave.create_line(e.x, 0, e.x, h, fill="#ff8c1a", width=2, dash=(4, 2), tags="dragline")
        self._drag["x"] = e.x

    def _wave_release(self, e):
        d, self._drag = self._drag, None
        self.wave.delete("dragline")
        if d and d.get("cue") is not None:
            self._cue_release(d, e)
            return
        if d and d.get("sel"):
            if abs(d["x"] - d["x0"]) < SEL_MIN_PX:   # solo un clic: niente selezione
                if self._drop_selection():
                    self.redraw()
            else:
                self._set_selection(d["t0"], self._x2t(e.x))
                self.cursor = max(0.0, self.sel[0])
                self._sel_status()
                self.redraw()
            return
        if not d:
            return
        if abs(d.get("x", d["x0"]) - d["x0"]) < 2:
            # clic su una linea senza trascinarla: come un clic normale, sposta l'ascolto
            # e toglie la selezione
            self._drop_selection()
            self.cursor = max(0.0, self._x2t(e.x))
            self._seek_to_cursor()
            self.redraw()
            return
        t = self.cur
        i = d["i"]
        new_t = self._x2t(d["x"])
        # con la griglia elastica la linea disegnata è quella liscia: si misura da lì,
        # e il battito spostato resta esattamente dove lo si lascia
        old_t = float(t.grid_beats()[i])
        raw_t = float(t.analysis.beats[i])
        want = new_t - old_t
        if d["shift"]:
            t.shift_beats_from(i, new_t - raw_t)
            what, ok, stopped = f"Battiti dal n. {i + 1} in poi", "spostati", "fermati"
        else:
            t.move_beat(i, new_t)
            what, ok, stopped = f"Battito a {fmt_time(old_t)}", "spostato", "fermato"
        g = t.grid_beats()
        done = (float(g[i]) - old_t) if i < len(g) else want
        self._log(self._move_message(t, i, what, ok, stopped, want, done))
        self.after_plan_change()

    @staticmethod
    def _move_message(t, i, what, ok, stopped, want, done):
        """Riga del registro per un battito spostato a mano: dice lo spostamento fatto
        davvero e, se un battito vicino l'ha limitato, quale."""
        if abs(done - want) < 0.0005:
            return f"{what} {ok} di {1000 * done:+.0f} ms"
        b = t.grid_beats()
        # lo ferma il battito prima andando indietro, quello dopo andando avanti
        j = i - 1 if want < 0 else i + 1
        gap = abs(float(b[j]) - float(b[i])) * 1000 if 0 <= j < len(b) and i < len(b) else 0.0
        if abs(done) < 0.0005:
            return (f"{what} non {ok}: il battito n. {j + 1} è a {gap:.0f} ms "
                    f"(servono almeno {1000 * MIN_BEAT_GAP:.0f} ms tra due battiti)")
        return (f"{what} {ok} di {1000 * done:+.0f} ms invece di {1000 * want:+.0f} "
                f"({stopped} a {gap:.0f} ms dal battito n. {j + 1})")

    def _wave_click(self, e, shift=False):
        t = self.cur
        if not (t and t.loaded):
            return
        hit = None if shift else self._cue_hit(e.x, e.y)
        if hit is not None:
            # trascinando un cue lo si sposta (ha la precedenza sulle linee della griglia)
            c, on_flag = hit
            self._drag = {"cue": c["num"], "flag": on_flag, "x0": e.x, "x": e.x,
                          "col": cue_hex(c["color"])}
            return
        i = self._beat_near(e.x)
        if i is not None:
            # trascinando una linea della griglia si sposta quel battito
            # (con Maiusc: quel battito e tutti quelli dopo)
            self._drag = {"i": i, "x0": e.x, "x": e.x, "shift": shift}
            return
        tm = self._x2t(e.x)
        if shift:
            # Maiusc+clic: selezione dal punto di ascolto (o dalla selezione) fin qui
            a = self.sel[0] if self.sel and tm > self.sel[0] else self.cursor
            if self.sel and tm < self.sel[0]:
                a = self.sel[1]
            self._set_selection(a, tm)
            self._sel_status()
            self.redraw()
            return
        # trascinando su un punto vuoto si seleziona un tratto, come in un editor audio
        self._drag = {"sel": True, "x0": e.x, "x": e.x, "t0": tm}
        self.cursor = max(0.0, tm)
        self._seek_to_cursor()
        self.redraw()

    # ============================================================ selezione e tagli
    def _set_selection(self, a, b):
        dur = self._dur()
        a, b = sorted((float(a), float(b)))
        self.sel = (max(0.0, a), min(dur, b))
        self.sel_synced = bool(self.v_synced.get())

    def _drop_selection(self):
        """Toglie la selezione (senza ridisegnare). True se c'era."""
        if not self.sel:
            return False
        self.sel = None
        self.v_status.set("")
        return True

    def clear_selection(self):
        if self._drop_selection():
            self.redraw()

    def _sel_status(self):
        if self.sel:
            a, b = self.sel
            self.v_status.set(f"Selezione {fmt_time(a)} – {fmt_time(b)} ({b - a:.2f} s)".replace(".", ",")
                              + " · Canc = taglia · Esc = togli selezione")

    def _draw_selection(self):
        c = self.wave
        c.delete("sel")
        if not self.sel or self.sel_synced != bool(self.v_synced.get()):
            return
        w, h = c.winfo_width(), c.winfo_height()
        x0, x1 = self._t2x(self.sel[0], w), self._t2x(self.sel[1], w)
        if x1 < 0 or x0 > w:
            return
        top, bot = self.px(22) - 6, h - self.px(20)
        c.create_rectangle(x0, top, x1, bot, fill=C["sel"], stipple="gray50", outline="",
                           tags="sel")
        for x in (x0, x1):
            c.create_line(x, top, x, bot, fill=C["accent"], width=1, tags="sel")

    def cut_selection(self):
        t = self.cur
        if not (t and t.loaded):
            return
        if self.elastic_on():
            self.v_status.set("Con «Solo griglia elastica» il brano non si taglia")
            return
        if not self.sel or self.sel[1] - self.sel[0] < 0.01:
            self.v_status.set("Prima seleziona un tratto: trascina sulla forma d'onda")
            return
        a, b = self.sel
        if self.sel_synced:                 # nella vista Sincronizzato: tempi del brano originale
            a, b = self._map_time(t, a, False), self._map_time(t, b, False)
        if b - a >= t.duration - 2.0:
            self.v_status.set("Non puoi tagliare tutto il brano")
            return
        if self.play_track is t and self.player.playing:
            self.stop_play()
        self.sel = None
        at_end = b >= t.duration - 0.005

        def job():
            if not t.cut(a, b):
                return None
            t.peaks_orig = Peaks(t.audio, t.sr)
            return t

        def done(tr):
            if tr is None:
                self.v_status.set("Tratto troppo corto: niente da tagliare")
                return
            where = "all'inizio" if a <= 0.005 else ("alla fine" if at_end else f"a {fmt_time(a)}")
            self._log(f"Tagliati {b - a:.2f} s {where}".replace(".", ",") + " (Ctrl+Z per annullare)")
            self._after_cut(tr, a)
        self.submit(f"Taglio {t.name}…", job, done, key=("cut", id(t)))

    def undo_cut(self, all_cuts=False):
        t = self.cur
        if not (t and t.loaded and t.cuts):
            self.v_status.set("Nessun taglio da annullare")
            return
        if self.play_track is t and self.player.playing:
            self.stop_play()
        self.sel = None
        a = 0.0 if all_cuts else t.cuts[-1][0]

        def job():
            t.undo_cut(all_cuts)
            t.peaks_orig = Peaks(t.audio, t.sr)
            return t

        def done(tr):
            self._log("Tutti i tagli annullati" if all_cuts else "Ultimo taglio annullato")
            self._after_cut(tr, a)
        self.submit(f"Annullo il taglio di {t.name}…", job, done, key=("cut", id(t)))

    def _after_cut(self, tr, a):
        if tr is not self.cur:
            self.refresh_all()
            return
        synced = bool(self.v_synced.get())
        tm = self._map_time(tr, a, True) if synced else a
        self.cursor = max(0.0, tm)
        span = self.view[1] - self.view[0]
        if not (self.view[0] <= tm <= self.view[1]):
            self.view = [tm - span * 0.3, tm + span * 0.7]
        self._clamp_view()
        self.refresh_all()
        if synced:
            self.ensure_preview(tr)

    def _wave_right(self, e):
        t = self.cur
        if not (t and t.analyzed):
            return
        c = self._cue_at_x(e.x)
        if c is not None:
            self._cue_menu(c, e)
            return
        if self.v_synced.get():
            msg = "Per correggere l'«1» o la prima battuta passa alla vista Originale"
            self.v_status.set(msg)
            self._log(msg)
            return
        tm = self._x2t(e.x)
        m = tk.Menu(self.root, tearoff=0)
        m.add_command(label=T("«1» qui"), command=lambda: self._set_one(t, tm))
        m.add_command(label=T("Prima battuta qui"), command=lambda: self._set_first_bar(t, tm))
        if t.analysis.first_bar:
            m.add_command(label=T("Conta le battute dall'inizio"), command=lambda: self._clear_first_bar(t))
        try:
            m.tk_popup(e.x_root, e.y_root)
        finally:
            m.grab_release()

    def _set_one(self, t, tm):
        t.set_downbeat_near(tm)
        self._log(f"«1» impostato a mano vicino a {fmt_time(tm)}")
        self.after_plan_change()

    def _set_first_bar(self, t, tm):
        t.set_first_bar_near(tm)
        an = t.analysis
        self._log(f"Prima battuta a {fmt_time(float(an.beats[an.first_bar]))}: "
                  "quello che c'è prima resta come intro")
        self.after_plan_change()

    def _clear_first_bar(self, t):
        t.clear_first_bar()
        self._log("Battute contate di nuovo dall'inizio del brano")
        self.after_plan_change()

    # ============================================================ hot cue
    def _cue_pos(self):
        """Dove mettere un cue: dove si sta ascoltando, altrimenti il cursore (vista attuale)."""
        t = self.cur
        synced = bool(self.v_synced.get())
        if self.player.playing and self.play_track is t and self.play_synced == synced:
            pos = self.player.position()
            if pos is not None:
                return pos
        return self.cursor

    def add_cue(self, num=None):
        """Mette il hot cue num (0–7, o il primo libero) nel punto attuale, sul battito
        più vicino. Se il posto è già usato, il cue si sposta lì."""
        t = self.cur
        if not (t and t.analyzed):
            self.v_status.set("Apri e analizza un brano prima di mettere i cue")
            return None
        if num is None:
            num = t.next_free_cue()
            if num is None:
                self.v_status.set("Ci sono già 8 cue: tasto destro su un cue per toglierlo")
                return None
        x = self._cue_pos()
        if self.v_synced.get():
            x = self._map_time(t, x, False)
        moved = t.cue(num) is not None
        c = t.set_cue(num, x)
        self._log(f"Cue {num + 1} {'spostato' if moved else 'messo'} a "
                  f"{fmt_time(t.cue_time(c, bool(self.v_synced.get())))}")
        self.redraw()
        return c

    def _cue_at_x(self, x, tol=None):
        t = self.cur
        if not (t and t.cues):
            return None
        tol = self.px(7) if tol is None else tol
        w = self.wave.winfo_width()
        synced = bool(self.v_synced.get())
        best, bd = None, tol + 1
        for c in t.cues:
            d = abs(float(self._t2x(t.cue_time(c, synced), w)) - x)
            if d <= tol and d < bd:
                best, bd = c, d
        return best

    def _cue_hit(self, x, y):
        """(cue, sulla_bandierina) sotto il mouse, oppure None. La bandierina con il
        numero sta a destra della linea, in alto (vedi _draw_cues)."""
        t = self.cur
        if not (t and t.analyzed and t.cues):
            return None
        w = max(1, self.wave.winfo_width())
        synced = bool(self.v_synced.get())
        top, fw, fh = self.px(22), self.px(16), self.px(14)
        for c in t.cues:
            cx = float(self._t2x(t.cue_time(c, synced), w))
            if cx <= x <= cx + fw and top <= y <= top + fh:
                return c, True
        c = self._cue_at_x(x)
        return (c, False) if c is not None else None

    def _cue_release(self, d, e):
        """Fine del trascinamento di un cue: si aggancia alla linea della griglia più
        vicina (con Alt resta dove è stato lasciato). Clic senza trascinare: sulla
        bandierina porta l'ascolto sul cue, sulla linea lo porta nel punto cliccato."""
        t = self.cur
        c = t.cue(d["cue"]) if (t and t.analyzed) else None
        if c is None:
            return
        synced = bool(self.v_synced.get())
        if abs(d["x"] - d["x0"]) < 3:
            self._drop_selection()                  # un clic semplice toglie la selezione
            tm = t.cue_time(c, synced) if d["flag"] else self._x2t(e.x)
            self.cursor = max(0.0, tm)
            self._seek_to_cursor()
            self.redraw()
            return
        new_t = self._x2t(d["x"])
        if synced:
            new_t = self._map_time(t, new_t, False)
        free = self._alt_down(e)
        c = t.set_cue(d["cue"], new_t, snap=not free)
        self._log(f"Cue {c['num'] + 1} spostato a {fmt_time(t.cue_time(c, synced))}"
                  + (" (senza aggancio)" if free else ""))
        self.redraw()

    def _cue_menu(self, c, e):
        t = self.cur
        num = c["num"]
        m = tk.Menu(self.root, tearoff=0)
        m.add_command(label=f"Cue {num + 1}", state="disabled")
        m.add_command(label="Vai al cue",
                      command=lambda: self._goto(t.cue_time(c, bool(self.v_synced.get()))))
        col = tk.IntVar(value=c["color"])
        self._cue_color_var = col                  # resta viva finché c'è il menu
        sub = tk.Menu(m, tearoff=0)
        for i, (name, _rgb) in enumerate(CUE_COLORS):
            sub.add_radiobutton(label="●  " + name, variable=col, value=i,
                                foreground=cue_hex(i), activeforeground=cue_hex(i),
                                command=lambda i=i: self.cue_color(num, i))
        m.add_cascade(label="Colore", menu=sub)
        m.add_command(label="Rimuovi questo cue", command=lambda: self.remove_cue(num))
        m.add_separator()
        m.add_command(label="Rimuovi tutti i cue", command=self.clear_cues)
        try:
            m.tk_popup(e.x_root, e.y_root)
        finally:
            m.grab_release()

    def cue_color(self, num, color):
        if self.cur:
            self.cur.set_cue_color(num, color)
            self.redraw()

    def remove_cue(self, num):
        if self.cur:
            self.cur.remove_cue(num)
            self._log(f"Cue {num + 1} rimosso")
            self.redraw()

    def clear_cues(self):
        t = self.cur
        if t and t.cues and messagebox.askyesno("Cue", f"Rimuovere tutti i {len(t.cues)} cue di "
                                                       f"questo brano?"):
            t.clear_cues()
            self._log("Cue rimossi")
            self.redraw()

    def _draw_cues(self, c, w, top, bot, t, synced):
        """Linee e bandierine colorate dei cue sulla forma d'onda."""
        fw, fh = self.px(16), self.px(14)
        t0, t1 = self.view
        for cue in t.cues:
            tm = t.cue_time(cue, synced)
            if tm < t0 - 1 or tm > t1 + 1:
                continue
            x = float(self._t2x(tm, w))
            col = cue_hex(cue["color"])
            c.create_line(x, top, x, bot, fill=col, width=2, tags="cue")
            c.create_rectangle(x, top, x + fw, top + fh, fill=col, outline="", tags="cue")
            c.create_text(x + fw / 2, top + fh / 2, text=str(cue["num"] + 1), fill="#ffffff",
                          font=(FAMILY, 8, "bold"), tags="cue")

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
        start = self.cursor
        key = self._play_key(t, synced)
        hit = self._pcache.get(synced)
        if hit is not None and hit[0] == key:
            # audio già pronto: parte subito, senza rielaborare il brano
            self._play_now(t, synced, hit[1], hit[2], start)
            return

        def job():
            y, click = t.playback_parts(synced)
            return Player.prepare(y), click

        def done(res):
            y, click = res
            if self.cur is t:
                self._pcache[synced] = (key, y, click)
            if self.cur is not t or bool(self.v_synced.get()) != synced:
                return
            self._play_now(t, synced, y, click, start)
        self.player.stop()
        self.submit("Preparo l'ascolto…", job, done, key=("play",))

    def _play_now(self, t, synced, y, click, start):
        self.player.play(y, t.sr, start, prepared=True, click=click,
                         click_gain=self._metro_gain())
        self.play_track, self.play_synced = t, synced
        self._led_grid = None
        if t.analyzed:
            times, down, _ = t.grid_synced() if synced else t.grid_original()
            self._led_grid = (np.asarray(times, float), np.asarray(down, bool))
        self.btn_play.configure(text="■  Stop")
        self._prepare_other(t, synced)

    def _metro_gain(self):
        """Volume del metronomo per il lettore: 100% = clic forte, 0 = spento."""
        if not self.v_metro.get():
            return 0.0
        return float(self.v_metro_vol.get()) / 100.0

    def _metro_vol_changed(self):
        if self.v_metro.get() and self.player.playing:
            self.player.set_click_gain(self._metro_gain())   # dal vivo; ripartire sarebbe troppo
        if self._metro_save_after:
            self.root.after_cancel(self._metro_save_after)
        self._metro_save_after = self.root.after(
            500, lambda: config.save_value("volume_metronomo", round(float(self.v_metro_vol.get()))))

    def _update_led(self):
        """LED del battito: acceso per un attimo su ogni battito di quello che si sente."""
        state = None
        pos = self.player.position() if self.player.playing else None
        g = self._led_grid
        if pos is not None and g is not None and len(g[0]):
            i = int(np.searchsorted(g[0], pos, side="right")) - 1
            if i >= 0 and pos - g[0][i] < 0.1:
                state = "down" if g[1][i] else "beat"
        if state != self._led_state:
            self._led_state = state
            col = {"down": C["red"], "beat": C["green"]}.get(state, C["trough"])
            self.led.itemconfigure("led", fill=col)

    def _play_key(self, t, synced):
        """Cosa determina l'audio di ascolto: se non cambia, si riusa quello pronto.
        L'audio del brano si confronta per identità (cambia con i tagli)."""
        s = t.settings
        fx = tuple(repr(getattr(s, f, None)) for f in FX_FIELDS)
        grid = t._key() if t.analyzed else None
        return (_Same(t), _Same(t.audio), synced, grid, fx)

    def _seek_to_cursor(self):
        """Durante l'ascolto porta subito la riproduzione sul cursore (senza fermarsi
        e senza rielaborare il brano); se non si può saltare, riparte da lì."""
        if not self.player.playing:
            return
        same = self.play_track is self.cur and self.play_synced == bool(self.v_synced.get())
        if same and self.player.seek(self.cursor):
            return
        self.start_play()

    def stop_play(self):
        self.player.stop()
        self.btn_play.configure(text="▶  Ascolta")

    def _metro_changed(self):
        if self.player.playing and self.player.set_click_gain(self._metro_gain()):
            return                               # acceso/spento al volo, senza pause
        self._restart_if_playing()

    def _restart_if_playing(self):
        if self.player.playing:
            pos = self.player.position()
            if pos is not None:
                self.cursor = pos
            self.start_play()

    # ============================================================ export
    ENGINE_WARNING = (
        "«Griglia in Engine DJ» è una funzione BETA: scrive la griglia di BeatSync dentro il "
        "database di Engine DJ (il file «Engine Library/Database2/m.db»), dove ci sono anche "
        "cue, loop e playlist.\n\n"
        "Prima di usarla:\n"
        "1. fai una copia di tutta la cartella «Engine Library»;\n"
        "2. chiudi Engine DJ;\n"
        "3. prova con un brano solo e controlla la griglia in Engine DJ.\n\n"
        "BeatSync fa comunque una copia di sicurezza del database prima di modificarlo e non "
        "scrive se Engine DJ è aperto.\n\nAttivare la funzione?")

    def _engine_toggled(self):
        """Accendendo la funzione beta: avviso ogni volta; con Annulla resta spenta."""
        if not self.v_enginedj.get():
            return
        if not messagebox.askokcancel("Engine DJ – funzione BETA", self.ENGINE_WARNING,
                                      icon="warning", parent=self.root):
            self.v_enginedj.set(False)

    def engine_update_all(self):
        """BETA: scrive in Engine DJ la griglia di tutti i brani esportati della lista."""
        if not self.v_enginedj.get():
            messagebox.showinfo("Engine DJ", "Attiva prima «Griglia in Engine DJ (BETA)».",
                                parent=self.root)
            return
        items = [t for t in self.tracks if t.exported_to and t.plan is not None]
        if not items:
            messagebox.showinfo("Engine DJ", "Esporta prima i brani: la griglia scritta in "
                                             "Engine DJ è quella del file esportato.",
                                parent=self.root)
            return

        def job():
            from . import engine_dj
            if engine_dj.engine_running():
                self._post("log", "✗ Engine DJ è aperto: chiudilo e riprova.")
                return 0
            ok = 0
            for t in items:
                msg = t.engine_update()
                good = msg.startswith("griglia scritta")
                ok += good
                self._post("log", ("✓ " if good else "✗ ") + f"{t.name} → Engine DJ: {msg}")
            return ok

        def done(ok):
            if ok:
                messagebox.showinfo("Engine DJ", f"Griglia scritta in Engine DJ per {ok} "
                                                 f"brani su {len(items)}.\nDettagli nel registro.",
                                    parent=self.root)
        self.submit("Aggiorno Engine DJ…", job, done, key=("engine",))

    def export_current(self):
        t = self.cur
        if not (t and t.analyzed):
            messagebox.showinfo("Esporta", "Apri e analizza un brano prima di esportare.")
            return
        if t.settings.elastic:
            ext = os.path.splitext(t.path)[1]
            out = filedialog.asksaveasfilename(
                title="Salva la copia con griglia elastica (audio identico all'originale)",
                initialdir=os.path.dirname(t.path) or ".",
                initialfile=os.path.basename(t.default_output()),
                defaultextension=ext,
                filetypes=[(ext.lstrip(".").upper() or "Audio", "*" + ext)])
            if out:
                self._export([(t, out)])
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
                    if (not t.settings.elastic and t.settings.engine != "wsola"
                            and rubberband_available()):
                        self._post("status", f"Esporto {i}/{len(items)}: {t.name} con Rubber Band "
                                             "(qualità alta, può richiedere qualche minuto)…")
                    path, extra = t.export(out)
                    done_list.append(path)
                    if t.exported_elastic:
                        self._post("log", f"✓ {t.name} → {path}  [griglia elastica: copia "
                                          "identica all'originale]")
                    else:
                        self._post("log", f"✓ {t.name} → {path}  [motore: {t.preview_engine}]")
                    for x in extra:
                        if x.endswith("_rekordbox.xml") and t.exported_elastic:
                            self._post("log", f"   griglia DJ: Rekordbox in {x}")
                        elif x.endswith("_rekordbox.xml"):
                            self._post("log", f"   griglia DJ: Serato nel file, Rekordbox in {x}")
                        elif x.endswith("_traktor.nml"):
                            self._post("log", f"   griglia DJ: Traktor in {x}")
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

    def _undo_state(self):
        t = self.cur
        try:
            self.btn_undo.state(["!disabled"] if (t and t.cuts) else ["disabled"])
        except (AttributeError, tk.TclError):
            pass

    def refresh_info(self):
        self._undo_state()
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
                           + (" · «1» corretto a mano" if t.manual_downbeat else "")
                           + (" · tagliato" if t.cuts else ""))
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
        lev, why = t.reliability()
        sem = ["● " + w for w in why if not w.startswith("errore")] if lev in ("giallo", "rosso") else []
        self.v_warn.set("\n".join(sem + (["⚠ " + w for w in t.plan.warnings]
                                         if t.plan is not None else [])))
        self.v_range.set(f"ricerca BPM {t.settings.min_bpm:g}–{t.settings.max_bpm:g}")
        # prima voce: la tonalità trovata e quanto è sicura (es. «automatica: 8A, incerta»)
        auto = "automatica"
        if t.key_auto is not None:
            auto += f": {camelot(t.key_auto)}" + ("" if t.key_conf >= 0.25 else ", incerta")
        self.KEY_OPTS[0] = auto = T(auto)
        self.cb_key.configure(values=self.KEY_OPTS)
        self.v_key.set(T(key_label(t.key_manual)) if t.key_manual is not None else auto)
        n = len(t.cuts)
        self.v_cuts.set("nessun taglio" if not n else
                        (f"{n} {'taglio' if n == 1 else 'tagli'}, {t.cut_seconds:.1f} s tolti"
                         ).replace(".", ","))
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

        # griglia sopra la forma d'onda (prima restava coperta dove l'onda è alta);
        # durante l'analisi (in un altro thread) può esserci l'analisi ma non ancora il piano
        if t.analyzed and t.plan is not None:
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
        if t.analyzed and t.cues:
            self._draw_cues(c, w, top, bot, t, synced)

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

        self._draw_selection()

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
        if t.analyzed:
            for cue in t.cues:
                x = t.cue_time(cue, synced) / dur * w
                c.create_line(x, 0, x, h, fill=cue_hex(cue["color"]), width=2)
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
        self.log.insert("end", time.strftime("%H:%M:%S  ") + T(text) + "\n")
        self.log.see("end")
        self.log.configure(state="disabled")

    ABOUT_URL = "https://github.com/paolopapinutto-rgb/BeatSync"

    def show_about(self):
        """Finestra «Info»: cos'è BeatSync, link a GitHub, crediti."""
        import webbrowser
        old = getattr(self, "_about", None)
        if old is not None and old.winfo_exists():
            old.lift()
            return old
        w = tk.Toplevel(self.root)
        self._about = w
        w.title("Info su BeatSync")
        w.configure(bg=C["bg"])
        w.resizable(False, False)
        w.transient(self.root)
        pad = self.px(18)
        body = tk.Frame(w, bg=C["bg"], padx=pad, pady=pad)
        body.pack(fill="both", expand=True)
        wrap = self.px(420)

        def label(text, font=F, fg=None, pady=(0, 0), **kw):
            lb = tk.Label(body, text=text, font=font, bg=C["bg"], fg=fg or C["fg"],
                          justify="left", anchor="w", wraplength=wrap, **kw)
            lb.pack(fill="x", pady=pady)
            return lb

        label(f"BeatSync {__version__}", font=(FAMILY, 16, "bold"), fg=C["big"])
        label("Griglia e Sincronizzazione", font=F_BOLD, fg=C["dim"], pady=(0, self.px(10)))
        label("BeatSync mette i brani a tempo fisso. Trova i battiti e l'«1» di ogni battuta, "
              "porta tutte le battute alla stessa durata e salva un file pronto per il tuo "
              "software DJ o la tua DAW, con la griglia già al suo posto.", pady=(0, self.px(8)))
        label("I brani già a tempo fisso vengono solo ricampionati. Quelli suonati dal vivo "
              "vengono seguiti battuta per battuta, senza tagli quando il tempo varia di poco. "
              "Il file originale non viene mai modificato.", pady=(0, self.px(8)))
        label("Gratuito. Funziona tutto sul tuo computer, anche senza internet.",
              pady=(0, self.px(12)))
        label("Codice, aggiornamenti e guida:")
        link = label("github.com/paolopapinutto-rgb/BeatSync", font=(FAMILY, 10, "underline"),
                     fg=C["accent"], cursor="hand2", pady=(0, self.px(12)))
        link.bind("<Button-1>", lambda e: webbrowser.open(self.ABOUT_URL))
        label("Battiti e «1» con l'AI: modello Beat This! dell'Università di Linz (licenza MIT).\n"
              "Realizzato con Python, NumPy, SciPy, ffmpeg e ONNX Runtime.",
              font=F_SMALL, fg=C["dim"], pady=(0, self.px(10)))
        label("Realizzato da AudioLab", font=F_BOLD, pady=(0, self.px(14)))
        # lingua: vale dal prossimo avvio
        lang = tk.StringVar(value=config.load_value("lingua", "it"))
        self._lang_var = lang
        row = tk.Frame(body, bg=C["bg"])
        row.pack(fill="x", pady=(0, self.px(12)))
        tk.Label(row, text="Lingua / Language", font=F, bg=C["bg"], fg=C["fg"]).pack(side="left")

        def lang_changed():
            config.save_value("lingua", lang.get())
            if lang.get() != i18n.LANG:
                messagebox.showinfo("Lingua / Language", "La nuova lingua vale dal prossimo "
                                    "avvio di BeatSync.\nThe new language applies the next time "
                                    "BeatSync starts.", parent=w)
        for code, name in reversed(i18n.LANGS):
            ttk.Radiobutton(row, text=name, value=code, variable=lang, command=lang_changed,
                            style="About.TRadiobutton").pack(side="right", padx=(self.px(8), 0))
        buttons = tk.Frame(body, bg=C["bg"])
        buttons.pack(fill="x")
        ttk.Button(buttons, text="Chiudi", command=w.destroy).pack(side="right")
        ttk.Button(buttons, text="Cerca aggiornamenti",
                   command=lambda: self.check_updates_now(w)).pack(side="right",
                                                                padx=(0, self.px(8)))
        ttk.Button(buttons, text="Prova la finestra nuova",
                   command=self.try_new_window).pack(side="left")
        w.bind("<Escape>", lambda e: w.destroy())
        w.update_idletasks()
        x = self.root.winfo_rootx() + (self.root.winfo_width() - w.winfo_reqwidth()) // 2
        y = self.root.winfo_rooty() + (self.root.winfo_height() - w.winfo_reqheight()) // 3
        w.geometry(f"+{max(0, x)}+{max(0, y)}")
        return w

    def try_new_window(self):
        """La finestra nuova (PySide6, in costruzione): vale dal riavvio, che si fa subito."""
        try:
            import PySide6  # noqa: F401
        except Exception:  # noqa: BLE001
            messagebox.showinfo("Finestra nuova", "La finestra nuova richiede la versione "
                                "completa di BeatSync 0.9.6 o più recente.")
            return
        if not messagebox.askyesno(
                "Finestra nuova",
                "Provare la finestra nuova? È ancora in costruzione: per ora ci sono la lista "
                "dei brani, l'analisi e l'esportazione. Con «Finestra classica» torni qui.\n\n"
                "BeatSync si riapre."):
            return
        config.save_value("finestra", "nuova")
        try:
            from . import update
            if getattr(sys, "frozen", False):
                update.restart()
            else:
                import subprocess
                subprocess.Popen([sys.executable, "-m", "beatsync"], close_fds=True,
                                 cwd=os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        except Exception as e:  # noqa: BLE001
            messagebox.showinfo("Finestra nuova", f"Chiudi e riapri BeatSync.\n({e})")
            return
        self.root.after(300, self._quit)

    def show_help(self):
        messagebox.showinfo("Guida rapida", (
            "1. «Apri brani»: scegli uno o più file (MP3, WAV, FLAC…).\n"
            "2. Controlla la griglia: le linee gialle sono gli «1» di ogni battuta.\n"
            "   Se l'«1» è sbagliato: tasto destro sul colpo giusto, oppure ◀ ▶.\n"
            "   Se il BPM è doppio o dimezzato: ÷2 / ×2.\n"
            "3. Passa a «Sincronizzato» per vedere e ascoltare il risultato.\n"
            "   Attiva «Metronomo» per verificare a orecchio.\n"
            "4. «Esporta»: salva il WAV a tempo fisso con BPM e marker.\n\n"
            "Tagliare un tratto (per esempio l'inizio): trascina sulla forma d'onda per\n"
            "selezionarlo, poi «✂ Taglia» o Canc. Ctrl+Z annulla l'ultimo taglio.\n\n"
            "Mouse: clic = punto di ascolto · rotellina = scorri · Ctrl+rotellina = zoom\n"
            "Tastiera: Spazio = play/stop · ←/→ = scorri · +/− = zoom · Tab o B = cambia vista (anche ascoltando: confronto A/B)\n"
            "Cue: «◆ Cue» o tasti 1–8 = hot cue nel punto attuale, sul battito più vicino · "
            "trascina un cue per spostarlo (Alt = senza aggancio) · "
            "tasto destro su un cue = colore, vai, rimuovi\n"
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
    if config.load_value("finestra", "classica") == "nuova" and _finestra_nuova():
        return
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


def _finestra_nuova():
    """Finestra nuova (PySide6), se scelta in Info. → True se è partita. Se Qt manca o
    la finestra non si apre, si torna alla classica (e la scelta si cancella)."""
    try:
        from . import qt_finestra
    except Exception:  # noqa: BLE001  PySide6 assente (es. dal codice senza Qt)
        traceback.print_exc()
        config.save_value("finestra", "classica")
        return False
    try:
        qt_finestra.main()
        return True
    except Exception:  # noqa: BLE001
        traceback.print_exc()
        config.save_value("finestra", "classica")
        return False


def _run():
    if WIN:
        try:
            import ctypes
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:
            pass
    root = tk.Tk()
    app = App(root)
    origine = os.environ.get("BEATSYNC_ORIGINE")
    if origine and origine != "interna":
        app._log(f"BeatSync {__version__} (build {__build__}): {origine}")
    if os.environ.get("BEATSYNC_AVVISO"):
        app._log(os.environ["BEATSYNC_AVVISO"])
    root.after(3000, app.check_updates)
    root.mainloop()


if __name__ == "__main__":
    main()
