"""Punto di ingresso per l'eseguibile (PyInstaller)."""
import multiprocessing

from beatsync.gui import main

if __name__ == "__main__":
    multiprocessing.freeze_support()
    main()
