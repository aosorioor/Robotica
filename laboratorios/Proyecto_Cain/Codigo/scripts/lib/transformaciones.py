"""Proyección sobre el plano XY del WorkObject."""
import numpy as np
import cv2


def proyectar(H, puntos):
    p = np.asarray(puntos, dtype=float).reshape(-1, 2)
    q = np.column_stack((p, np.ones(len(p)))) @ H.T
    if not np.isfinite(q).all() or np.any(abs(q[:, 2]) < 1e-9):
        raise ValueError("Proyección singular")
    return q[:, :2] / q[:, 2:]


def calcular_pose(H, candidato, limite, referencia):
    centro = np.asarray(candidato["centro"], dtype=float)
    t = np.deg2rad(candidato["eje_deg"])
    u = np.array([np.cos(t), np.sin(t)])
    # Coordenadas ya referidas al fotograma completo.
    puntos = np.vstack((centro, centro-5*u, centro+5*u,
                        np.asarray(candidato["dedos"]).reshape(-1, 2)))
    if any(cv2.pointPolygonTest(limite, tuple(p.tolist()), False) < 0 for p in puntos):
        return None
    xy, a, b = proyectar(H, puntos[:3])
    dx, dy = b-a
    if np.hypot(dx,dy) < 1e-6:
        raise ValueError("Eje degenerado")
    eje = float(np.degrees(np.arctan2(dy,dx)) % 180)
    giro = None if referencia is None else round((eje-referencia+90)%180-90, 3)
    return dict(Pos_X=round(float(xy[0]),3), Pos_Y=round(float(xy[1]),3),
                eje_plano_deg=round(eje,3), Angulo=giro)
