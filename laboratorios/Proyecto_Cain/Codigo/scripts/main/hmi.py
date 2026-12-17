"""HMI de calibración manual y ejecución virtual."""
import sys
from pathlib import Path
if not __package__:
    sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from PySide6.QtWidgets import QApplication
from scripts.hmi.ventana import Ventana
from scripts.lib.registro import iniciar_registro,log

if __name__=="__main__":
    app=QApplication(sys.argv)
    try:
        iniciar_registro()
    except OSError as exc:
        print("No se pudo abrir el registro local:",exc,file=sys.stderr)
    app.aboutToQuit.connect(lambda:log.info("Cierre de HMI"))
    ventana=Ventana()
    ventana.showMaximized()
    sys.exit(app.exec())
