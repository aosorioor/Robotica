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
    def test_base_cain_y_orden_17(self):
        p=Plano.cargar(ROOT/"config/Plano_Final_1.json")
        self.assertEqual(p.marco,"Base")
        for pixel,(x,y) in zip(p.px,p.medidas):
            np.testing.assert_allclose(p.consultar(pixel),[y+622.16,x+106.74],atol=.001)
        xy=p.consultar([405,732.1])
        np.testing.assert_allclose(xy,[-128.848,-45.503],atol=.002)
        with tempfile.TemporaryDirectory() as d:
            f=Path(d)/"base.json"
            p.guardar(f)
            q=Plano.cargar(f)
            np.testing.assert_allclose(q.consultar([405,732.1]),xy,atol=.001)
        for variante in ("virtual","fisico"):
            modulo=(ROOT.parent/"RobotStudio/RAPID"/variante/"Module1.mod").read_bytes()
            z=-117 if variante=="fisico" else -50
            self.assertIn(f"[[-106.74,-622.16,{z}],[0,0.707106781,0.707106781,0]]".encode(),modulo)
            if variante=="fisico":
                self.assertIn(b"CONST speeddata Vel_Cain := [70,350,3500,700];",modulo)
                self.assertEqual(modulo.count(b"Vel_Cain,"),13)
                self.assertNotIn(b"v100,",modulo)
            self.assertIn(b"HMI_Target.trans.x := Pos_X;",modulo)
            self.assertIn(b"HMI_Target.trans.y := Pos_Y;",modulo)
            self.assertIn(b"SET DO_05;" if variante=="fisico" else b"SET DO_01;",modulo)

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

    def test_orden_sin_sensor(self):
        estado=LIBRE.copy()
        estado.pop("DI_01")
        orden=self.c.observar(PIEZAS,3.2,estado,3.5)
        self.assertEqual(orden.numero,4)

    def test_modulos_esperan_orden(self):
        for perfil,ena in (("virtual","BWD_Conveyor"),("fisico","ENA_Conveyor")):
            modulo=(ROOT.parent/"RobotStudio/RAPID"/perfil/"Module1.mod").read_bytes()
            self.assertNotIn(b"DI_01",modulo)
            self.assertIn(b"WaitUntil HMI_Id <> HMI_Fin;",modulo)
            self.assertIn(b"IF NOT PuedeVolverHome() THEN",modulo)
            self.assertIn(b"WaitUntil HMI_Rearmar;",modulo)
            self.assertLess(modulo.index(b"IF NOT HayAlcance(altura)"),modulo.index(b"        Path_Home;"))
            recuperacion=modulo.split(b"PROC main()",1)[1].split(b"WHILE TRUE",1)[0]
            self.assertNotIn(b"MoveJ",recuperacion)
            self.assertIn(b"HMI_Rechazo := TRUE;",recuperacion)
            self.assertIn(b"MoveJ Target_Home,v50,fine,",modulo)
            self.assertEqual(modulo.count(b"Path_Fin_Descarga;"),3)
            self.assertIn(f"IF (DOutput({ena}) = 1) OR Ocupado THEN".encode(),modulo)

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
        for estado in [dict(LIBRE,Ocupado=True),dict(LIBRE,HMI_Listo=False),dict(LIBRE,HMI_Id=4),{}]:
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
                n.get_children.return_value=[nodo("DO_01")]
            else:
                n.read_data_type_as_variant_type.return_value=ua.VariantType.Float if nombre in NUM else ua.VariantType.Boolean
            return n
        cliente=Mock(get_node=nodo,connect=AsyncMock(),read_values=AsyncMock(side_effect=lambda ns:[False]*len(ns)))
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
            abb.client=AsyncMock()
            async def lote(nodes,values,raise_on_partial_error):
                for nodo,valor in zip(nodes,values):
                    await nodo.write_value(valor)
                return [ua.StatusCode() for _ in nodes]
            abb.client.write_values.side_effect=lote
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
    def test_banda_sin_dialogo(self):
        from unittest.mock import Mock
        from scripts.hmi.ventana import Ventana
        w=Mock()
        w.op.perfil.currentIndex.return_value=2
        w.op.duracion.value.return_value=2.0
        w.op.sentido.currentData.return_value="avance"
        with patch("scripts.hmi.ventana.QMessageBox.question") as dialogo:
            Ventana.pulsar_banda(w)
            Ventana.mover_banda(w)
            w.opc.entrada.append.assert_not_called()
            w.pulsacion_banda=monotonic()-1.2
            Ventana.mover_banda(w)
            Ventana.mover_banda(w)
            w.opc.entrada.append.assert_called_once()
            w.op.perfil.currentIndex.return_value=0
            Ventana.pulsar_banda(w)
            Ventana.mover_banda(w)
            self.assertEqual(w.opc.entrada.append.call_count,2)
            dialogo.assert_not_called()

    def test_boton_fisico(self):
        from unittest.mock import Mock
        from scripts.hmi.ventana import Ventana
        w=Mock()
        w.op.perfil.currentIndex.return_value=2
        w.listo.return_value=True
        w.pulsacion=monotonic()
        Ventana.confirmar_recogida(w)
        w.ciclo.iniciar.assert_not_called()
        w.pulsacion=monotonic()-1.1
        w.listo.return_value=False
        Ventana.confirmar_recogida(w)
        w.ciclo.iniciar.assert_not_called()
        w.listo.return_value=True
        w.pulsacion=monotonic()-1.1
        Ventana.confirmar_recogida(w)
        Ventana.confirmar_recogida(w)
        w.ciclo.iniciar.assert_called_once()
        self.assertIsNotNone(w.ciclo.iniciar.call_args.kwargs["pulsado_desde"])

    def test_primer_cuadro_tras_soltar(self):
        c=Ciclo()
        c.iniciar(11.1,individual=True,pulsado_desde=10)
        s=dict(LIBRE,ENA_Conveyor=False,banda_auto=True)
        piezas=[dict(Tipo_Pieza=1,confianza=.9,xy=(20,30))]
        self.assertIsNone(c.observar(piezas,11.0,s,11.2))
        self.assertIsNotNone(c.observar(piezas,11.12,s,11.25))
        lento=Ciclo(2)
        lento.iniciar(11.1,individual=True,pulsado_desde=10)
        self.assertEqual(lento.desde,12)

    def test_demora_opc_en_reposo_y_en_movimiento(self):
        from types import SimpleNamespace
        from unittest.mock import Mock
        from scripts.hmi.ventana import Ventana
        opc=Mock()
        opc.banda_manual=Event()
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
        opc.banda_manual.set()
        Ventana.revisar_telemetria(w,13.6)
        opc.solicitar_paro.assert_called_once()
        opc.cerrar.assert_not_called()
        self.assertFalse(w.estado)
        opc.banda_manual.clear()
        w.estado=dict(LIBRE,ENA_Conveyor=True)
        Ventana.revisar_telemetria(w,13.7)
        opc.cerrar.assert_called_once()

    def test_demora_recogida_concilia_sin_reanudar(self):
        from types import SimpleNamespace
        from unittest.mock import Mock
        from scripts.hmi.ventana import Ventana
        opc=Mock()
        opc.banda_manual=Event()
        opc.fin.is_set.return_value=False
        c=Ciclo()
        c.activo=c.individual=True
        orden=c.pendiente=Orden(4,2,(1,2),12,Event())
        w=SimpleNamespace(opc=opc,estado=dict(LIBRE,ENA_Conveyor=False),t_opc=10,
                          ciclo=c,opc_demora=False,log=Mock(),error_opc=Mock())
        Ventana.revisar_telemetria(w,11.54)
        self.assertTrue(orden.cancelada.is_set())
        self.assertFalse(c.activo)
        self.assertIs(c.pendiente,orden)
        self.assertFalse(w.estado)
        w.t_opc=11.91
        w.estado=dict(LIBRE,ENA_Conveyor=False,banda_auto=True,HMI_Id=4,HMI_Fin=4)
        Ventana.revisar_telemetria(w,11.92)
        c.actualizar(w.estado,11.92)
        self.assertIsNone(c.pendiente)
        self.assertFalse(c.activo)
        self.assertEqual(c.contadores[2],1)
        opc.cerrar.assert_not_called()
        Ventana.revisar_telemetria(w,17)
        opc.cerrar.assert_called_once()

    def test_demora_durante_preparacion_sin_activar(self):
        from types import SimpleNamespace
        from unittest.mock import Mock
        from scripts.hmi.ventana import Ventana
        opc=Mock()
        opc.banda_manual=Event()
        opc.fin.is_set.return_value=False
        c=Ciclo()
        c.activo=c.individual=True
        orden=c.pendiente=Orden(4,2,(1,2),12,Event(),revisar_vision=True)
        w=SimpleNamespace(opc=opc,estado=dict(LIBRE,ENA_Conveyor=False),t_opc=10,
                          ciclo=c,opc_demora=False,log=Mock(),error_opc=Mock())
        Ventana.revisar_telemetria(w,11.55)
        self.assertTrue(w.opc_demora)
        self.assertFalse(w.estado)
        self.assertFalse(orden.cancelada.is_set())
        opc.cerrar.assert_not_called()
        w.t_opc=12.582
        w.estado=dict(LIBRE,ENA_Conveyor=False)
        Ventana.revisar_telemetria(w,12.6)
        self.assertFalse(w.opc_demora)
        self.assertIs(c.pendiente,orden)

    def test_rearme_espera_lectura_y_respeta_ocupado(self):
        from types import SimpleNamespace
        from unittest.mock import Mock
        from scripts.hmi.ventana import Ventana
        opc=Mock()
        opc.fin=Event()
        opc.ocupado.return_value=False
        c=Ciclo()
        c.fallo()
        c.contadores[1]=2
        w=SimpleNamespace(opc=opc,ciclo=c,estado=dict(LIBRE,ENA_Conveyor=False),
                          log=Mock(),refrescar=Mock(),rearme=None)
        Ventana.restablecer_ciclo(w)
        Ventana.comprobar_rearme(w)
        self.assertTrue(w.rearme)
        w.estado.update(_inicio_consulta=monotonic(),Ocupado=True,HMI_Id=4)
        Ventana.comprobar_rearme(w)
        self.assertIs(w.ciclo,c)
        Ventana.restablecer_ciclo(w)
        w.estado.update(_inicio_consulta=monotonic(),Ocupado=False,HMI_Fin=4)
        Ventana.comprobar_rearme(w)
        self.assertEqual(w.ciclo.estado,"Espera")
        self.assertEqual(w.ciclo.contadores,[0,2,0])
        opc.entrada.append.assert_not_called()

    def test_registro_privado(self):
        import logging
        from scripts.lib.registro import FormatoSeguro
        registro=logging.makeLogRecord(dict(msg="Error https://user:secreto@localhost/video token=secreto"))
        texto=FormatoSeguro().format(registro)
        self.assertNotIn("secreto",texto)
        self.assertIn("Error",texto)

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
