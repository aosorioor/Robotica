"""HMI de calibración manual y ejecución virtual."""
import sys
from pathlib import Path
if not __package__:
    sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from PySide6.QtWidgets import QApplication
from scripts.hmi.ventana import Ventana

if __name__=="__main__":
    app=QApplication(sys.argv)
    ventana=Ventana()
    ventana.showMaximized()
    sys.exit(app.exec())
