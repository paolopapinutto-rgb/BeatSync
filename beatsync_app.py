"""Punto di ingresso per l'eseguibile (PyInstaller)."""
import multiprocessing

from beatsync.gui import main

if __name__ == "__main__":
    multiprocessing.freeze_support()
    import sys
    if len(sys.argv) == 3 and sys.argv[1] == "--verifica-ai":   # prova della compilazione
        from beatsync import ai
        ai.self_test(sys.argv[2])
        sys.exit(0)
    main()
