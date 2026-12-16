from PIL import Image, ImageDraw
import cv2
from pathlib import Path
import sys

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from scripts.lib.marcadores import DICC, ROOT

if __name__ == "__main__":
    hoja = Image.new("L",(2480,3508),255)
    dibujo = ImageDraw.Draw(hoja)
    for i in range(8):
        x,y = 420+1200*(i%2), 190+820*(i//2)
        hoja.paste(Image.fromarray(cv2.aruco.generateImageMarker(DICC,i,474)),(x,y))
        dibujo.text((x,y+540),f"ID {i}   4x4_50",fill=0,font_size=46)
    hoja.save(ROOT/"config/ArUco_A4.pdf",resolution=300,quality=100)
