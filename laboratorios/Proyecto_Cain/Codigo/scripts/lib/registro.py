"""Registro local de la HMI. No se guardan credenciales ni imágenes."""
import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path
import re
import sys

RUTA=Path(__file__).resolve().parents[2]/"logs"/"cain.log"
log=logging.getLogger("cain.hmi")
log.propagate=False
log.addHandler(logging.NullHandler())


class FormatoSeguro(logging.Formatter):
    def format(self,record):
        texto=super().format(record)
        texto=re.sub(r"(?i)\b(?:https?|rtsp|opc\.tcp)://\S+", "[URL omitida]", texto)
        return re.sub(r"(?i)(password|contraseña|clave|token)\s*[:=]\s*[^,;\n]+",
                      r"\1=[omitido]",texto)


def iniciar_registro():
    RUTA.parent.mkdir(exist_ok=True)
    archivo=RotatingFileHandler(RUTA,maxBytes=2_000_000,backupCount=3,encoding="utf8")
    archivo.setFormatter(FormatoSeguro("%(asctime)s %(levelname)s PID=%(process)d %(message)s"))
    log.addHandler(archivo)
    log.setLevel(logging.INFO)
    anterior=sys.excepthook
    def excepcion(tipo,error,traza):
        log.error("Excepción de interfaz",exc_info=(tipo,error,traza))
        anterior(tipo,error,traza)
    sys.excepthook=excepcion
    log.info("Inicio de HMI")
