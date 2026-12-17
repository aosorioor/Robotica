"""Calibración por cuatro pares ordenados, siempre en la resolución original."""
import json
import cv2
import numpy as np
from scripts.lib.calibracion import calibrar
from scripts.lib.transformaciones import proyectar


class Plano:
    def __init__(self, tam, pixeles, mm, zona=None, marco="Workobject_5"):
        self.tam = tuple(tam)
        self.marco=marco
        self.px, self.medidas = np.float32(pixeles), np.float32(mm)
        self.mm=self.medidas.copy()
        if len(tam)!=2 or min(tam)<2 or max(tam)>32000:
            raise ValueError("Resolución no válida")
        for p in (self.px,self.mm):
            if p.shape!=(4,2) or not np.isfinite(p).all() or not cv2.isContourConvex(p):
                raise ValueError("Selecciona cuatro esquinas distintas en orden perimetral")
        if (self.px<0).any() or (self.px>=tam).any() or cv2.contourArea(self.px)<100:
            raise ValueError("Cuadrilátero fuera de imagen o demasiado pequeño")
        if marco=="Base":
            # CAIN con Base = Mundo y uframe identidad. El cuaternión del
            # oframe intercambia X e Y e invierte Z. RAPID se ocupa de Z.
            self.mm=(self.medidas-np.array([-106.74,-622.16]))[:,::-1].astype(np.float32)
        elif marco!="Workobject_5":
            raise ValueError("Marco de medidas desconocido")
        self.H,_,_ = calibrar(dict(enumerate(self.px)),
                              dict(centros_mm=dict(enumerate(self.mm)),error_max_mm=.1))
        self.inversa = np.linalg.inv(self.H)
        self.minimo = self.mm.min(axis=0)
        self.extension = np.ptp(self.mm,axis=0)
        self.escala = 1100 / max(self.extension)
        self.size = tuple((np.ceil(self.extension*self.escala).astype(int)+1).tolist())
        x,y = self.minimo
        s = self.escala
        self.rect = np.array([[s,0,-s*x],[0,-s,s*(y+self.extension[1])],[0,0,1]]) @ self.H
        self.zona = self.px.copy() if zona is None else np.float32(zona)
        if (self.zona.shape!=(4,2) or not np.isfinite(self.zona).all()
                or not cv2.isContourConvex(self.zona) or cv2.contourArea(self.zona)<16
                or any(not dentro(self.px,p) for p in self.zona)):
            raise ValueError("La región debe quedar dentro del área calibrada")

    def consultar(self,p):
        if dentro(self.px,p):
            return proyectar(self.H,[p])[0]

    def superior(self,img):
        return cv2.warpPerspective(img,self.rect,self.size)

    def guardar(self,ruta):
        d = dict(version=2 if self.marco=="Base" else 1, marco=self.marco, resolucion=self.tam,
                 pixeles=self.px.tolist(), mm=self.medidas.tolist(), zona=self.zona.tolist(),
                 marco_H="Workobject_5", H=self.H.tolist())
        ruta.write_text(json.dumps(d,indent=2,allow_nan=False),encoding="utf8")

    @classmethod
    def cargar(cls,ruta):
        d=json.loads(ruta.read_text(encoding="utf8"))
        if not isinstance(d,dict) or (d.get("version"),d.get("marco")) not in (
                (1,"Workobject_5"),(2,"Base")):
            raise ValueError("Marco o versión de calibración incompatible")
        return cls(d["resolucion"],d["pixeles"],d["mm"],d["zona"],d["marco"])


def dentro(pol,p):
    return cv2.pointPolygonTest(pol,tuple(map(float,p)),False)>=0


def localizar(obj,plano):
    if not obj["candidatos"]:
        return None
    for c in obj["candidatos"]:
        if plano is None:
            return c["centro"], None
        pts=np.vstack([c["centro"],np.reshape(c["dedos"],(-1,2))])
        if all(dentro(plano.zona,p) for p in pts):
            return c["centro"],plano.consultar(c["centro"]).tolist()
    obj["estado"]="Agarre fuera de zona"
    return None
