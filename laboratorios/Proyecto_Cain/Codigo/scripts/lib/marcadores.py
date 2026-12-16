"""Genera marcadores imprimibles y una escena con coordenadas ficticias."""
from pathlib import Path
import cv2
from scripts.lib.calibracion import DICC

ROOT = Path(__file__).resolve().parents[2]


def demo():
    foto = cv2.imread(str(ROOT/"ejemplos_vision/originales/PVC_20261212_212851_757890_0051.jpg"))
    img = cv2.copyMakeBorder(foto,100,100,100,100,cv2.BORDER_CONSTANT,value=(255,255,255))
    h,w = img.shape[:2]
    centros = [(50,h-50),(w//2,h-50),(w-50,h-50),(w-50,h//2),
               (w-50,50),(w//2,50),(50,50),(50,h//2)]
    for i,(x,y) in enumerate(centros):
        img[y-30:y+30,x-30:x+30] = cv2.aruco.generateImageMarker(DICC,i,60)[:,:,None]
    return img, [100,100,w-200,h-200]
