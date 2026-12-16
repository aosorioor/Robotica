"""Centros de ArUco DICT_4X4_50 mediante intersección de diagonales."""
import cv2
import numpy as np
from scripts.lib.transformaciones import proyectar

DICC = cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_4X4_50)


def detectar(img):
    params = cv2.aruco.DetectorParameters()
    params.cornerRefinementMethod = cv2.aruco.CORNER_REFINE_SUBPIX
    esquinas, ids, _ = cv2.aruco.ArucoDetector(DICC, params).detectMarkers(img)
    puntos = {}
    if ids is None:
        return puntos
    for i, cuadro in zip(ids.flatten(), esquinas):
        if str(i) in puntos:
            raise ValueError(f"ID ArUco repetido {i}")
        a,b,c,d = np.column_stack((cuadro.reshape(4,2), np.ones(4)))
        p = np.cross(np.cross(a,c), np.cross(b,d))
        if abs(p[2]) < 1e-8:
            raise ValueError("Marcador degenerado")
        puntos[str(i)] = (p[:2]/p[2]).tolist()
    return puntos


def calibrar(puntos, cfg):
    mapa = cfg["centros_mm"]
    ids = sorted(mapa.keys() & puntos.keys())
    if len(mapa) not in (4,8) or len(ids) != len(mapa):
        raise ValueError(f"Se requieren los 4 u 8 centros configurados. Visibles {ids}")
    px = np.float32([puntos[i] for i in ids])
    mm = np.float32([mapa[i] for i in ids])
    for tabla in (px,mm):
        if tabla.shape != (len(ids),2) or not np.isfinite(tabla).all() or len(np.unique(tabla,axis=0)) != len(ids):
            raise ValueError("Coordenadas inválidas o duplicadas")
        if cv2.contourArea(cv2.convexHull(tabla)) < 1:
            raise ValueError("Puntos colineales")
    maximo = cfg["error_max_mm"]
    H, ok = cv2.findHomography(px,mm,cv2.RANSAC,maximo)
    if H is None or not ok.all() or np.linalg.matrix_rank(H)<3:
        raise ValueError("Correspondencias inconsistentes")
    z = px @ H[2,:2] + H[2,2]
    if z.min()*z.max() <= 0:
        raise ValueError("Orden de marcadores incompatible")
    error = np.linalg.norm(proyectar(H,px)-mm,axis=1)
    if error.max() > maximo:
        raise ValueError("Error de ajuste excesivo")
    return H, cv2.convexHull(px), float(error.max())
