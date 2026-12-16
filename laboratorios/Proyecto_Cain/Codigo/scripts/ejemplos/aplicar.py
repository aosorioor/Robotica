r"""Ejecutar desde Proyecto con .venv\Scripts\python.exe scripts/ejemplos/aplicar.py"""
import csv
import os
from pathlib import Path

base = Path(__file__).resolve().parents[2] / "ejemplos_vision"
os.environ.setdefault("YOLO_CONFIG_DIR", str(base.parent / "runs/.ultralytics"))
from ultralytics import YOLO
from PIL import Image, ImageDraw

modelo = YOLO(base.parent / "modelos/best.pt")
salida = base / "predicciones"
salida.mkdir(exist_ok=True)
fotos = sorted((base / "originales").glob("*.jpg"))
if not fotos:
    raise SystemExit("Faltan fotos JPG en originales")

panel = Image.new("RGB", (1200, 440 * len(fotos)), "#142131")
dibujo = ImageDraw.Draw(panel)
with (base / "detecciones.csv").open("w", newline="", encoding="utf-8") as archivo:
    tabla = csv.writer(archivo)
    tabla.writerow(["imagen", "clase", "confianza", "x_min", "y_min", "x_max", "y_max"])
    for i, foto in enumerate(fotos):
        resultado, = modelo.predict(foto, device="cpu", imgsz=640, conf=0.25, iou=0.65, verbose=False)
        destino = salida / foto.name
        resultado.save(filename=str(destino))
        for caja in resultado.boxes:
            tabla.writerow([foto.name, resultado.names[int(caja.cls.item())],
                            round(caja.conf.item(), 4), *map(round, caja.xyxy[0].tolist())])
        print(foto.name, len(resultado.boxes))
        for x, ruta, titulo in [(0, foto, f"{i+1:02}   Original  |  {foto.stem.split('_')[-1]}"),
                                (600, destino, f"YOLO26s   |   {len(resultado.boxes)} piezas")]:
            y = i * 440
            dibujo.text((x+15, y+8), titulo, fill="#8de5cf", font_size=21)
            with Image.open(ruta) as imagen:
                escala = min(580/imagen.width, 390/imagen.height)
                mini = imagen.resize((round(imagen.width*escala), round(imagen.height*escala)))
                panel.paste(mini, (x+300-mini.width//2, y+235-mini.height//2))
panel.save(base / "comparativa.jpg", quality=94)
