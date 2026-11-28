import sys

if len(sys.argv) == 1:
    # senza argomenti si apre l'interfaccia grafica
    from .gui import main as gui_main
    gui_main()
else:
    from .cli import main
    sys.exit(main())
