"""Pruebas sin cámara, credenciales ni controlador."""
import json
import unittest
from unittest.mock import AsyncMock, Mock
import cv2
import numpy as np
from asyncua import ua
from pathlib import Path
import sys

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from scripts.lib.calibracion import detectar, calibrar
from scripts.lib.marcadores import demo, ROOT
from scripts.lib.transformaciones import proyectar, calcular_pose
from scripts.lib.comunicacion_opcua import preparar, intercambiar


class Geometria(unittest.TestCase):
    def setUp(self):
        self.cfg = json.loads((ROOT/"config/calibracion.json").read_text())
        self.puntos = detectar(demo()[0])

    def test_ocho(self):
        self.assertEqual(len(self.puntos),8)
        self.assertLess(calibrar(self.puntos,self.cfg)[2],1)

    def test_faltante(self):
        del self.puntos["0"]
        with self.assertRaises(ValueError):
            calibrar(self.puntos,self.cfg)

    def test_error(self):
        self.puntos["0"][0] += 60
        with self.assertRaises(ValueError):
            calibrar(self.puntos,self.cfg)

    def test_perspectiva(self):
        m = {k:v for k,v in self.cfg["centros_mm"].items() if k in "0246"}
        self.cfg["centros_mm"] = m
        G = np.array([[1.1,.3,33],[.2,-1,420],[.0005,.0004,1]])
        puntos = dict(zip(m,proyectar(G,list(m.values()))))
        H,borde,_ = calibrar(puntos,self.cfg)
        centro, extremo = proyectar(G,[[150,90],[160,100]])
        dx,dy = extremo-centro
        candidato = dict(centro=centro,eje_deg=np.degrees(np.arctan2(dy,dx)),dedos=[centro])
        pose = calcular_pose(H,candidato,borde,10)
        self.assertAlmostEqual(pose["Angulo"],35,places=2)
        self.assertAlmostEqual(pose["Pos_X"],150,places=2)
        self.assertAlmostEqual(pose["Pos_Y"],90,places=2)
        self.assertIsNone(calcular_pose(H,candidato,borde,None)["Angulo"])
        candidato["dedos"] = [[-50,-50]]
        self.assertIsNone(calcular_pose(H,candidato,borde,0))

    def test_sin_candidato(self):
        with self.assertRaises(ValueError):
            preparar({"piezas":[dict(id=1,candidatos=[])]},1)


class Comunicacion(unittest.IsolatedAsyncioTestCase):
    async def test_intercambio(self):
        estado = dict(V_Ocupado=False,Nueva_Orden=False,Id_Respuesta=0)
        def nodo(ruta):
            k = ruta.split("/")[-1]
            def escribir(v):
                estado[k] = v.Value
                if k == "Nueva_Orden":
                    self.assertEqual(estado["V_Pos_X"],15.)
                    estado.update(Id_Respuesta=estado["Id_Orden"],Terminado=True,Aceptado=True)
            tipo = ua.VariantType.Boolean if k in ("Terminado","Nueva_Orden") else ua.VariantType.Float
            return Mock(read_value=AsyncMock(side_effect=lambda:estado[k]),
                        read_data_type_as_variant_type=AsyncMock(return_value=tipo),
                        write_value=AsyncMock(side_effect=escribir))
        cliente = Mock(get_node=nodo)
        self.assertTrue(await intercambiar(cliente,{"V_Pos_X":15.}))
        with self.assertRaises(RuntimeError):
            await intercambiar(cliente,{})


if __name__ == "__main__":
    unittest.main()
