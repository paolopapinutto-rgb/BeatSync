import sys

if len(sys.argv) == 1:
    # senza argomenti si apre l'interfaccia grafica (prima il logo di avvio)
    from . import splash
    sp = splash.show()

    def _load():
        from .gui import main
        return main
    gui_main = splash.load_while(sp, _load)
    splash.close(sp)
    gui_main()
else:
    from .cli import main
    sys.exit(main())
