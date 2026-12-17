import unittest
from scripts.hmi.calibracion import tabla_xy


class Tabla(unittest.TestCase):
    def test_excel(self):
        datos="Punto\tX\tY\r\nP1\t-12,2\t0\r\nP2\t1\t2\r\nP3\t3\t4\r\nP4\t5\t6\r\n"
        self.assertEqual(tabla_xy(datos)[0],["-12,2","0"])

    def test_separadores(self):
        for sep in [" ",",",";","\t"]:
            self.assertEqual(tabla_xy(("1.2"+sep+"-2\n")*4),[["1.2","-2"]]*4)

    def test_rechazar_errores(self):
        for datos in ["1\t2\n"*3,"1\t2\t3\n"*4,"nan 0\n"*4,"P3 1 2\n"*4]:
            with self.assertRaises(ValueError):
                tabla_xy(datos)
