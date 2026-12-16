"""Genera vistas y propuestas por instancia con el modelo local."""
import json
import os
from pathlib import Path
import cv2
import numpy as np

base = Path(__file__).resolve().parents[2] / "ejemplos_vision"
os.environ.setdefault("YOLO_CONFIG_DIR", str(base.parent / "runs/.ultralytics"))
import sys

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from scripts.lib.seleccion_agarre import candidatos
from scripts.lib.deteccion import extraer_mascaras
from ultralytics import YOLO


def procesar(resultado, destino):
    img = resultado.orig_img
    h,w = img.shape[:2]
    escala = min(2, 1400/max(w,h))
    vista = cv2.resize(img, None, fx=escala, fy=escala)
    def pix(p):
        return np.rint(np.asarray(p)*escala).astype(np.int32)
    objetos, ocupacion = extraer_mascaras(resultado)
    registro = []
    for numero,(clase,conf,pol) in enumerate(objetos,1):
        eje, opciones, estado = candidatos(pol,clase,ocupacion)
        registro.append(dict(id=numero,clase=clase,confianza=conf,estado=estado,candidatos=opciones))
        cv2.polylines(vista,[pix(pol)],True,(240,210,125) if opciones else (70,70,255),2)
        for pt in pix(eje):
            cv2.circle(vista,pt,2,(255,255,0),-1)
        for c in opciones[1:]:
            cv2.circle(vista,pix(c["centro"]),5,(0,185,255),-1)
        if opciones:
            c = opciones[0]
            for rect in c["dedos"]:
                cv2.fillConvexPoly(vista,pix(rect),(30,235,80))
            cv2.circle(vista,pix(c["centro"]),8,(20,20,20),-1)
            cv2.circle(vista,pix(c["centro"]),6,(30,255,80),-1)
        x,y = pix(pol).min(axis=0)
        for color,grosor in [((0,0,0),4),((255,255,255),1)]:
            cv2.putText(vista,f"{numero} {clase}",(int(x),max(20,int(y)-5)),0,.53,color,grosor,cv2.LINE_AA)
    vista = cv2.copyMakeBorder(vista,0,52,0,0,cv2.BORDER_CONSTANT,value=(40,30,20))
    cv2.putText(vista,"Cian: eje   Verde: propuesta y dedos   Naranja: alternativas   Rojo: revisar",
                (12,len(vista)-18),0,min(.65,vista.shape[1]/1500),(255,255,255),1,cv2.LINE_AA)
    if destino is not None and not cv2.imwrite(str(destino),vista):
        raise OSError(destino)
    return registro


if __name__ == "__main__":
    carpeta = base/"agarres"
    carpeta.mkdir(exist_ok=True)
    modelo = YOLO(base.parent/"modelos/best.pt")
    datos = {}
    for foto in sorted((base/"originales").glob("*.jpg")):
        resultado, = modelo.predict(foto,device="cpu",imgsz=640,conf=.25,iou=.65,verbose=False,retina_masks=True)
        datos[foto.name] = procesar(resultado, carpeta/foto.name)
        print(foto.name,[(p["clase"],len(p["candidatos"])) for p in datos[foto.name]])
    (carpeta/"candidatos.json").write_text(json.dumps(datos,indent=2),encoding="utf8")
