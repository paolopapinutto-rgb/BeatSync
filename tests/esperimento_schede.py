"""Esperimento (solo per sviluppo): una scheda di ttk.Notebook riaperta viene ridisegnata?
Prova diversi rimedi e stampa per ognuno se la scheda risulta vuota."""
import os
import sys
import time
import tkinter as tk
from tkinter import ttk

from PIL import ImageGrab, ImageStat

root = tk.Tk()
root.geometry("700x500+0+0")
st = ttk.Style(root)
st.theme_use("clam")
nb = ttk.Notebook(root)
nb.pack(fill="both", expand=True)
tabs = []
for k in range(3):
    f = ttk.Frame(nb, padding=8)
    for i in range(12):
        ttk.Checkbutton(f, text=f"Scheda {k} controllo {i}").pack(anchor="w")
        ttk.Scale(f, from_=0, to=10).pack(fill="x")
    nb.add(f, text=f"S{k}")
    tabs.append(f)


def pump(sec=0.4):
    t = time.time()
    while time.time() - t < sec:
        root.update()
        time.sleep(0.02)


def empty(tab):
    root.update()
    x, y = root.winfo_rootx(), root.winfo_rooty()
    img = ImageGrab.grab(bbox=(x, y, x + root.winfo_width(), y + root.winfo_height()))
    k = img.width / root.winfo_width()
    bx = (tab.winfo_rootx() - x, tab.winfo_rooty() - y, tab.winfo_rootx() - x + tab.winfo_width(),
          tab.winfo_rooty() - y + tab.winfo_height())
    crop = img.crop(tuple(int(v * k) for v in bx))
    return ImageStat.Stat(crop.convert("L")).stddev[0] < 4


def remedy_none(tab):
    pass


def remedy_geom(tab):
    w, h = root.winfo_width(), root.winfo_height()
    root.geometry(f"{w + 1}x{h}")
    root.update()
    root.geometry(f"{w}x{h}")


def remedy_expose(tab):
    def rec(w):
        try:
            w.event_generate("<Expose>")
        except tk.TclError:
            pass
        for c in w.winfo_children():
            rec(c)
    rec(tab)


def remedy_idle(tab):
    root.update_idletasks()
    tab.update_idletasks()


def remedy_padding(tab):
    p = tab.cget("padding")
    tab.configure(padding=9)
    root.update_idletasks()
    tab.configure(padding=p)


for name, fn in [("nessuno", remedy_none), ("geometria", remedy_geom), ("expose", remedy_expose),
                 ("idle", remedy_idle), ("padding", remedy_padding)]:
    for t in range(3):
        nb.select(t)
        pump(0.3)
    nb.select(0)
    pump(0.3)
    root.geometry("760x560")
    pump(0.4)
    res = []
    for t in (1, 2, 0, 1):
        nb.select(t)
        root.after_idle(lambda tab=tabs[t]: fn(tab))
        pump(0.4)
        res.append("vuota" if empty(tabs[t]) else "ok")
    print(f"RIMEDIO {name:10s}: {res}", flush=True)
    root.geometry("700x500")
    pump(0.4)
root.destroy()
