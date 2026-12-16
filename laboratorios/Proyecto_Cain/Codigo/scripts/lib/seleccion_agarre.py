"""Propuestas 2D en coordenadas de imagen. Sin conexión al controlador."""
import cv2
import numpy as np
from skimage.morphology import skeletonize


def geometria(poligono):
    x, y, w, h = cv2.boundingRect(poligono.astype(np.float32))
    escala = min(1., 140 / max(w, h))
    origen = np.array([x, y]) - 3 / escala
    mask = np.zeros((round(h*escala)+7, round(w*escala)+7), np.uint8)
    cv2.fillPoly(mask, [np.rint((poligono-origen)*escala).astype(np.int32)], 1)
    dist = cv2.distanceTransform(mask, cv2.DIST_L2, 5)
    radio = float(dist.max())
    suave = cv2.GaussianBlur(mask.astype(np.float32), (0, 0), max(1., radio*.09))
    eje = skeletonize(suave > .5, method="lee").astype(np.uint8)
    vecinos = cv2.filter2D(eje, -1, np.ones((3, 3), np.uint8)) - eje
    puntos = np.argwhere(eje)[:, ::-1]
    nodos = np.argwhere((vecinos >= 3) & (eje > 0))[:, ::-1]
    return mask, puntos, nodos, radio, origen, escala


def candidatos(poligono, clase, ocupacion):
    """ocupacion cuenta cuántas instancias cubren cada píxel."""
    mask, eje, nodos, r, origen, escala = geometria(poligono)
    trazo = np.rint(eje / escala + origen).astype(int)
    alto, ancho = ocupacion.shape
    def salida(motivo):
        return trazo, [], motivo

    if r < 6 or not len(eje):
        return salida("mascara pequena")
    if poligono.min() <= 1 or np.any(poligono.max(axis=0) >= [ancho-2, alto-2]):
        return salida("borde")
    lados = cv2.minAreaRect(poligono.astype(np.float32))[1]
    if clase == "coupling" and min(lados) / max(lados) > .71:
        return salida("eje ambiguo")

    # Buscar dos caras opuestas paralelas alrededor del esqueleto.
    # Las dimensiones de los dedos son proporciones provisionales del radio.
    ang = np.deg2rad(np.arange(0, 180, 5))
    u = np.column_stack((np.cos(ang), np.sin(ang)))
    v = np.column_stack((-np.sin(ang), np.cos(ang)))
    semillas = eje[::max(1, round(r*.14))]
    if len(nodos) and clase == "tee":
        d = np.linalg.norm(semillas[:, None] - nodos, axis=2)
        semillas = semillas[d.min(axis=1) > .45*r]
    if not len(semillas):
        return salida("sin tramo")
    p = np.repeat(semillas, len(u), axis=0)
    u, v = (np.tile(a, (len(semillas), 1)) for a in (u, v))
    offsets = np.linspace(-.27, .27, 5) * r
    lineas = p[:, None] + offsets[None, :, None] * u[:, None]
    pasos = np.arange(0, 1.6*r+1)
    def medir(signo):
        xy = lineas[:, :, None] + signo * v[:, None, None] * pasos[None, None, :, None]
        x, y = np.rint(xy).astype(int).transpose(3, 0, 1, 2)
        dentro = mask[y.clip(0, mask.shape[0]-1), x.clip(0, mask.shape[1]-1)]
        return np.where(dentro.all(axis=2), pasos.size, dentro.argmin(axis=2))
    a, b = medir(1), medir(-1)
    error = (np.ptp(a, axis=1) + np.ptp(b, axis=1)) / r
    radio = (a.mean(axis=1) + b.mean(axis=1)) / 2
    desvio = (a.mean(axis=1) - b.mean(axis=1)) / 2
    valido = (error < .34) & (radio > .56*r) & (radio < 1.12*r) & (abs(desvio) < .23*r)
    costo = error + .2*abs(desvio)/r + .12*np.linalg.norm(p-eje.mean(axis=0), axis=1)/r
    if clase == "elbow":
        distancia = np.linalg.norm(p-eje.mean(axis=0), axis=1)/r
        valido &= distancia > .52
        costo -= .26*distancia
    seleccion = []
    for i in np.argsort(costo):
        if not valido[i]:
            continue
        centro = (p[i]+desvio[i]*v[i])/escala + origen
        if any(np.linalg.norm(centro-c["centro"]) < 1.15*r/escala for c in seleccion):
            continue
        if ocupacion[tuple(np.rint(centro[::-1]).astype(int))] != 1:
            continue
        dedos = []
        for signo in (-1, 1):
            cerca = max(a[i] if signo == 1 else b[i]) - signo*desvio[i] + 1.5
            rect = np.array([centro+(s*r*u[i]+signo*t*v[i])/escala
                             for s,t in [(-.27,cerca),(.27,cerca),(.27,cerca+.32*r),(-.27,cerca+.32*r)]])
            rect = np.rint(rect).astype(np.int32)
            x,y,w,h = cv2.boundingRect(rect)
            if x < 0 or y < 0 or x+w > ancho or y+h > alto:
                break
            zona = cv2.fillConvexPoly(np.zeros((h,w), np.uint8), rect-[x,y], 1)
            if np.any(ocupacion[y:y+h,x:x+w] * zona):
                break
            dedos.append(rect.tolist())
        if len(dedos) == 2:
            seleccion.append(dict(centro=centro.round(1).tolist(), eje_deg=int(i%36)*5,
                                  cierre_deg=(int(i%36)*5+90)%180,
                                  ancho_px=round(float(2*radio[i]/escala),1), dedos=dedos))
            if len(seleccion) == 3:
                break
    return trazo, seleccion, "propuesta" if seleccion else "sin espacio o tramo"
