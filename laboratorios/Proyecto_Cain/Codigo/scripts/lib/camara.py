"""Captura puntual para pruebas reproducibles."""
import cv2
from pathlib import Path


def capturar(origen):
    if origen.lower().startswith(("http://","https://","rtsp://")):
        cam = cv2.VideoCapture(origen, cv2.CAP_FFMPEG, [
            cv2.CAP_PROP_OPEN_TIMEOUT_MSEC, 5000, cv2.CAP_PROP_READ_TIMEOUT_MSEC, 4000])
    elif origen.isdecimal():
        cam = cv2.VideoCapture(int(origen))
    else:
        if not Path(origen).is_file():
            raise ValueError("No existe la fotografía")
        img = cv2.imread(origen)
        if img is None:
            raise ValueError("Imagen ilegible")
        return img
    try:
        ok,img = cam.read()
        if not ok:
            raise ValueError("La cámara no entregó video")
        return img
    finally:
        cam.release()
