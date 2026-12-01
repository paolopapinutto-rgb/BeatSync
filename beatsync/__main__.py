import sys

if len(sys.argv) == 1:
    # senza argomenti si apre l'interfaccia grafica (prima il logo di avvio)
    from . import splash
    sp = splash.show()
    from .gui import main as gui_main
    splash.close(sp)
    gui_main()
else:
    from .cli import main
    sys.exit(main())
