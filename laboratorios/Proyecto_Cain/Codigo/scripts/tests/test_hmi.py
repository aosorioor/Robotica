import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch,AsyncMock
from time import monotonic
from threading import Event

import numpy as np
from asyncua import ua
from scripts.lib.deteccion import ROOT
from scripts.vision.plano import Plano,localizar
from scripts.control.ciclo import Ciclo,Orden
from scripts.communication.abb import ABB

PX=[[60,20],[390,30],[470,390],[10,380]]
MM=[[0,350],[200,350],[200,0],[0,0]]
LIBRE=dict(HMI_Listo=True,HMI_Id=3,HMI_Fin=3,DI_01=1,Ocupado=False)
PIEZAS=[dict(xy=[90,210],Tipo_Pieza=2,confianza=.89)]


class Homografia(unittest.TestCase):
    def test_correspondencias_y_json(self):
        p=Plano((500,400),PX,MM)
        with tempfile.TemporaryDirectory() as d:
            f=Path(d)/"manual.json"
            p.guardar(f)
            q=Plano.cargar(f)
            for pixel,mm in zip(PX,MM):
                np.testing.assert_allclose(q.consultar(pixel),mm,atol=.001)
            self.assertIsNone(q.consultar([0,0]))

    def test_descartar(self):
        for puntos in ([PX[0]]*4,[PX[0],PX[2],PX[1],PX[3]],[[1,3],[2,3],[3,3],[4,3]]):
            with self.assertRaises(ValueError):
                Plano((500,400),puntos,MM)
        with self.assertRaises(ValueError):
            Plano((500,400),PX,MM,[[0,0],[100,0],[100,100],[0,100]])

    def test_zona_dedos(self):
        plano=Plano((500,400),PX,MM,[[80,80],[250,80],[250,200],[80,200]])
        pieza=dict(candidatos=[dict(centro=[100,100],dedos=[[70,100]])])
        self.assertIsNone(localizar(pieza,plano))


class Secuencia(unittest.TestCase):
    def setUp(self):
        self.c=Ciclo()
        self.c.iniciar(0)
        self.c.observar(PIEZAS,1,LIBRE,1)
        self.c.confirmar_banda(2)
        self.c.actualizar(LIBRE,3)

    def test_sin_duplicados(self):
        self.assertIsNone(self.c.observar(PIEZAS,2.9,LIBRE,3))
        o=self.c.observar(PIEZAS,3.2,LIBRE,3.5)
        self.assertEqual(o.numero,4)
        self.assertIsNone(self.c.observar(PIEZAS,3.6,LIBRE,3.8))
        self.c.actualizar(dict(LIBRE,Ocupado=True,HMI_Id=4),4)
        self.assertEqual(sum(self.c.contadores),0)
        for i in (5,6):
            self.c.actualizar(dict(LIBRE,HMI_Id=4,HMI_Fin=4,HMI_Listo=False),i)
        self.assertEqual(self.c.contadores,[0,0,1])
        self.assertEqual(self.c.estado,"Espera")

    def test_interbloqueos(self):
        for estado in [dict(LIBRE,Ocupado=True),dict(LIBRE,DI_01=0),dict(LIBRE,HMI_Id=4),{}]:
            self.assertIsNone(self.c.observar(PIEZAS,3,estado,3))
        self.c.pausar(3)
        self.assertIsNone(self.c.observar(PIEZAS,4,LIBRE,4))
        self.c.pausar(5)
        self.assertEqual(self.c.estado,"Detección")
        self.c.detener()
        self.assertIsNone(self.c.observar(PIEZAS,5,LIBRE,5))

    def test_timeout(self):
        orden=self.c.observar(PIEZAS,3,LIBRE,3)
        with self.assertRaises(TimeoutError):
            self.c.actualizar(LIBRE,100)
        self.assertTrue(orden.cancelada.is_set())
        self.assertFalse(self.c.activo)

    def test_espera_realimentacion(self):
        c=Ciclo()
        c.iniciar(0)
        s=dict(LIBRE,banda_detenida=False)
        paro=c.observar(PIEZAS,1,s,1)
        self.assertFalse(paro.is_set())
        self.assertIsNone(c.observar(PIEZAS,2,s,2))
        c.actualizar(s,3)
        self.assertEqual(c.estado,"Detener banda")
        c.actualizar(dict(s,banda_detenida=True),4)
        self.assertEqual(c.estado,"Estabilización")
        with self.assertRaises(RuntimeError):
            c.actualizar(s,5)
        self.assertFalse(c.activo)


class Cliente(unittest.IsolatedAsyncioTestCase):
    async def test_diagnostico_persistente(self):
        from unittest.mock import Mock
        from scripts.communication.abb import NUM
        cfg=json.loads((ROOT/"config/hmi.json").read_text())
        abb=ABB(cfg,True)
        pendientes={"HMI_Listo"}
        def nodo(ruta):
            nombre=ruta.split("/")[-1]
            n=AsyncMock()
            n.read_browse_name.return_value=Mock(Name=nombre)
            if nombre in pendientes:
                n.read_data_type_as_variant_type.side_effect=ua.UaStatusCodeError(ua.StatusCodes.BadNodeIdUnknown)
            elif nombre=="IO_Signals":
                n.get_children.return_value=[nodo("DI_01"),nodo("DO_01")]
            else:
                n.read_data_type_as_variant_type.return_value=ua.VariantType.Float if nombre in NUM else ua.VariantType.Boolean
            return n
        cliente=Mock(get_node=nodo,connect=AsyncMock(),read_values=AsyncMock(return_value=[]))
        with patch("scripts.communication.abb.cliente_seguro",new=AsyncMock(return_value=cliente)):
            await abb.abrir("","")
            for _ in range(2):
                s=await abb.leer()
                self.assertFalse(s["escritura"])
                self.assertIn("HMI_Listo · BadNodeIdUnknown",s["diagnostico"])
            pendientes.clear()
            nuevo=ABB(cfg,True)
            await nuevo.abrir("","")
            self.assertTrue(nuevo.escritura)
            self.assertFalse(nuevo.avisos)

    async def test_solo_virtual(self):
        config=json.loads((ROOT/"config/hmi.json").read_text())
        o=Orden(4,2,(90.,210.),monotonic()+3,Event())
        for virtual in (False,True):
            abb=ABB(config,virtual)
            abb.leer=AsyncMock(return_value=dict(LIBRE,Pos_X=90,Pos_Y=210,Tipo_Pieza=2,
                                                banda_auto=virtual,ENA_Conveyor=False))
            escritos=[]
            for k in ["Pos_X","Pos_Y","Tipo_Pieza","HMI_Id"]:
                abb.nodos[k]=AsyncMock()
                abb.tipos[k]=ua.VariantType.Float
                abb.nodos[k].write_value.side_effect=lambda v,k=k:escritos.append(k)
            if not virtual:
                with self.assertRaises(RuntimeError):
                    await abb.enviar(o)
                self.assertFalse(escritos)
            else:
                await abb.enviar(o)
                self.assertEqual(escritos,["Pos_X","Pos_Y","Tipo_Pieza","HMI_Id"])
                o.cancelada.set()
                with self.assertRaises(RuntimeError):
                    await abb.enviar(o)
                self.assertEqual(len(escritos),4)


class Interfaz(unittest.TestCase):
    def test_demora_opc_en_reposo_y_en_movimiento(self):
        from types import SimpleNamespace
        from unittest.mock import Mock
        from scripts.hmi.ventana import Ventana
        opc=Mock()
        opc.fin.is_set.return_value=False
        opc.ocupado.return_value=False
        w=SimpleNamespace(opc=opc,estado=dict(LIBRE,ENA_Conveyor=False),t_opc=10,
                          ciclo=Ciclo(),opc_demora=False,log=Mock(),error_opc=Mock())
        Ventana.revisar_telemetria(w,11.6)
        self.assertTrue(w.opc_demora)
        self.assertFalse(w.estado)
        opc.cerrar.assert_not_called()
        w.estado=dict(LIBRE,ENA_Conveyor=False)
        w.t_opc=12
        Ventana.revisar_telemetria(w,12.1)
        self.assertFalse(w.opc_demora)
        opc.cerrar.assert_not_called()
        w.estado["ENA_Conveyor"]=True
        Ventana.revisar_telemetria(w,13.6)
        opc.cerrar.assert_called_once()

    def test_camara_y_escala(self):
        from PySide6.QtWidgets import QApplication
        from PySide6.QtCore import QPointF
        from PySide6.QtTest import QTest
        from scripts.hmi.ventana import Ventana
        app=QApplication.instance() or QApplication(["test","-platform","offscreen"])
        img=np.zeros((400,500,3),np.uint8)
        def camara(fuente,salida,fin):
            salida.append((monotonic(),img))
            fin.wait(3)
        with patch("scripts.hmi.workers.read_camera",camara), tempfile.TemporaryDirectory() as d:
            ruta=Path(d)/"hmi.local.ini"
            w=Ventana(ruta)
            try:
                w.show()
                w.fuente.setText("http://usuario:clave@localhost:8080/video?token=privado")
                w.video.click()
                QTest.qWait(300)
                self.assertIsNotNone(w.actual)
                self.assertEqual(w.preferencias.value("camara"),"http://localhost:8080/video")
                w.cal.aplicar(Plano((500,400),PX,MM))
                w.ciclo.iniciar(monotonic())
                w.ciclo.estado="Detener banda"
                w.refrescar()
                self.assertFalse(w.op.deslizar.isEnabled())
                w.op.tabla.setRowCount(1)
                w.t_frame=monotonic()-2
                w.tick()
                self.assertIs(w.actual,img)
                self.assertTrue(w.sin_video)
                self.assertFalse(w.op.inicio.isEnabled())
                self.assertTrue(w.aviso_video.isVisible())
                self.assertEqual(w.op.tabla.rowCount(),1)
                self.assertFalse(w.ciclo.activo)
                w.tick()
                self.assertIs(w.op.visor.img,img)
                self.assertFalse(w.op.deslizar.isEnabled())
                nuevo=img.copy()
                w.camara.salida.append((monotonic(),nuevo))
                w.tick()
                self.assertFalse(w.sin_video)
                self.assertIs(w.actual,nuevo)
                self.assertEqual(w.op.tabla.rowCount(),0)
                self.assertFalse(w.ciclo.activo)
                self.assertIn("Video recuperado",w.op.guia.text())
                w.cal.reiniciar()
                w.congelar()
                self.assertTrue(w.fija)
                for i,(px,mm) in enumerate(zip(PX,MM)):
                    w.cal.seleccion(px)
                    for c,v in zip(w.cal.campos[i],mm):
                        c.setText(str(v))
                w.cal.calcular()
                for ancho in [1200,1500]:
                    w.resize(ancho,820)
                    app.processEvents()
                    a=w.cal.a
                    r=a.area()
                    click=QPointF(r.x()+r.width()*200.5/500,r.y()+r.height()*150.5/400)
                    np.testing.assert_allclose(a.original(click),[200,150])
                self.assertFalse(w.op.inicio.isEnabled())
                w.cal.campos[0][0].textEdited.emit("5")
                self.assertIsNone(w.cal.plano)
            finally:
                w.close()
                QTest.qWait(400)
                self.assertFalse(w.vision.isRunning())
            with patch("scripts.hmi.workers.read_camera",lambda *args:None):
                otra=Ventana(ruta)
                try:
                    self.assertEqual(otra.fuente.text(),"http://localhost:8080/video")
                    otra.fuente.setText("http://fallo.invalid/video")
                    otra.video.click()
                    QTest.qWait(150)
                    self.assertEqual(otra.preferencias.value("camara"),"http://localhost:8080/video")
                finally:
                    otra.close()
                    QTest.qWait(300)
