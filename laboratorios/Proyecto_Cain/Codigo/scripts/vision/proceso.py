from time import monotonic
import cv2
import numpy as np
from scripts.lib.deteccion import detectar_piezas
from .plano import localizar, dentro

NOMBRES = ["T","Acople","Codo"]
COLORES = [(170,218,40),(20,181,250),(255,155,102)]


def analizar(modelo, img, plano, confianza):
    inicio=monotonic()
    roi=cv2.boundingRect(plano.zona) if plano else None
    tiempos={}
    objetos=detectar_piezas(img,roi,modelo=modelo,confianza=confianza,contornos=True,tiempos=tiempos)
    vista=img.copy()
    piezas=[]
    for o in objetos:
        pol=o.pop("poligono")
        if plano and not dentro(plano.zona,o["centro_caja_px"]):
            continue
        lugar=localizar(o,plano)
        o["xy"]=lugar[1] if lugar else None
        if plano:
            o["centro_mm"]=plano.consultar(o["centro_caja_px"])
        o["punto"]=lugar[0] if lugar else None
        if lugar:
            o["estado"]="Propuesta" if plano else "Solo píxeles"
        piezas.append(o)
        color=COLORES[o["Tipo_Pieza"]]
        x,y,w,h=cv2.boundingRect(pol)
        rec=vista[y:y+h,x:x+w]
        capa=rec.copy()
        cv2.fillPoly(capa,[np.int32(pol-[x,y])],color)
        cv2.addWeighted(capa,.33,rec,.67,0,rec)
        cv2.polylines(vista,[pol],True,color,2)
        if lugar:
            centro=tuple(np.rint(o["punto"]).astype(int))
            cv2.circle(vista,centro,6,(0,0,0),-1)
            cv2.drawMarker(vista,centro,(100,255,115),cv2.MARKER_CROSS,15,2)
        label=f'{o["id"]} {NOMBRES[o["Tipo_Pieza"]]} {o["confianza"]:.0%}'
        for tinta,g in [((0,0,0),3),((255,255,255),1)]:
            tx=min(x,max(0,img.shape[1]-112))
            ty=max(15,y-4)
            if plano and ty<cv2.boundingRect(plano.zona)[1]+12:
                ty=y+14
            cv2.putText(vista,label,(tx,ty),0,.44,tinta,g,cv2.LINE_AA)
    return vista,piezas,tiempos["inference"],1000*(monotonic()-inicio)
