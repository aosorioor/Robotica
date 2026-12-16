"""YOLO sobre el recorte. Todo el resultado se devuelve en píxeles de cámara."""
import os
from pathlib import Path
import numpy as np
import cv2

ROOT = Path(__file__).resolve().parents[2]
CLASES = {"tee":0, "coupling":1, "elbow":2}


def cargar_modelo():
    os.environ.setdefault("YOLO_CONFIG_DIR", str(ROOT/"runs/.ultralytics"))
    from ultralytics import YOLO
    return YOLO(ROOT/"modelos/best.pt")


def detectar_piezas(img, roi=None, *, modelo=None, confianza=.25, contornos=False, tiempos=None):
    from scripts.lib.seleccion_agarre import candidatos
    h,w = img.shape[:2]
    x,y,a,b = roi if roi is not None else (0,0,w,h)
    if min(x,y)<0 or min(a,b)<1 or x+a>w or y+b>h:
        raise ValueError("ROI fuera de la imagen")
    if modelo is None:
        modelo = cargar_modelo()
    res, = modelo.predict(img[y:y+b,x:x+a], device="cpu", imgsz=640,
                          conf=confianza, iou=.65, retina_masks=True, verbose=False)
    if tiempos is not None:
        tiempos.update(res.speed)
    mascaras, ocupacion = extraer_mascaras(res)
    objetos = []
    for numero,(clase,conf,pol) in enumerate(mascaras,1):
        _, opciones, estado = candidatos(pol,clase,ocupacion)
        centro = ((pol.min(axis=0)+pol.max(axis=0))//2+[x,y]).tolist()
        objetos.append(dict(id=numero,clase=clase,confianza=conf,estado=estado,
                            centro_caja_px=centro,candidatos=opciones))
        if contornos:
            objetos[-1]["poligono"] = np.int32(pol+[x,y])
    for obj in objetos:
        obj["Tipo_Pieza"] = CLASES[obj["clase"]]
        for c in obj["candidatos"]:
            for campo in ("centro","dedos"):
                c[campo] = (np.asarray(c[campo])+[x,y]).tolist()
    return objetos


def dibujar(img, objetos):
    for obj in objetos:
        if not obj["candidatos"]:
            x,y = obj["centro_caja_px"]
            cv2.circle(img,(x,y),10,(20,30,245),2)
            cv2.putText(img,str(obj["id"]),(x-5,y+5),0,.45,(30,100,255),2)
        for i,c in enumerate(obj["candidatos"]):
            pos = tuple(np.rint(c["centro"]).astype(int))
            if i:
                cv2.circle(img,pos,3,(0,175,255),-1)
                continue
            for rect in c["dedos"]:
                cv2.polylines(img,[np.int32(rect)],True,(80,255,70),2)
            cv2.circle(img,pos,5,(60,255,50),-1)
            texto = str(obj["id"])
            if c.get("plano"):
                texto += " / %.1f deg" % c["plano"]["eje_plano_deg"]
            for color,grosor in [((0,0,0),3),((255,255,255),1)]:
                cv2.putText(img,texto,(pos[0]-10,pos[1]-10),0,.42,color,grosor,cv2.LINE_AA)


def extraer_mascaras(resultado):
    h,w = resultado.orig_img.shape[:2]
    ocupacion = np.zeros((h,w), np.uint16)
    objetos = []
    if resultado.masks is not None:
        for caja, mascara in zip(resultado.boxes, resultado.masks.data):
            contornos,_ = cv2.findContours(mascara.cpu().numpy().astype(np.uint8),cv2.RETR_EXTERNAL,cv2.CHAIN_APPROX_SIMPLE)
            if not contornos:
                continue
            pol = max(contornos,key=cv2.contourArea).reshape(-1,2)
            if len(pol) < 3:
                continue
            ocupacion += cv2.fillPoly(np.zeros((h,w),np.uint8), [np.rint(pol).astype(np.int32)], 1)
            objetos.append((resultado.names[int(caja.cls.item())], round(caja.conf.item(),3), pol))
    return objetos, ocupacion
