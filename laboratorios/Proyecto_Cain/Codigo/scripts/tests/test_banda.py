"""Simulación en memoria. Ningún test abre una conexión al gateway."""
import json
from threading import Event
from time import monotonic
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, Mock, patch
from asyncua import ua

from scripts.communication.abb import ABB, NUM, BOOL
from scripts.communication.conveyor import DIR, ENA
from scripts.control.ciclo import Ciclo, Orden
from scripts.hmi.workers import Comunicacion, Deslizamiento
from scripts.lib.deteccion import ROOT


class Banda(IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        cfg=json.loads((ROOT/"config/hmi.json").read_text())
        self.abb=ABB(cfg,True)
        self.valores={k:0.0 for k in NUM}
        self.valores.update({k:False for k in BOOL|{DIR,ENA,"DI_01","DO_05"}})
        self.historial=[]
        self.abb.client=AsyncMock()
        self.abb.client.read_values.side_effect=lambda nodes:[self.valores[n.nombre] for n in nodes]
        nodos={}
        for i,k in enumerate(self.valores):
            n=AsyncMock()
            n.nombre=k
            n.nodeid=ua.NodeId(100+i,2)
            n.get_user_access_level.return_value={ua.AccessLevel.CurrentRead,ua.AccessLevel.CurrentWrite}
            n.read_data_type_as_variant_type.return_value=ua.VariantType.Boolean
            n.read_value.side_effect=lambda k=k:self.valores[k]
            n.write_value.side_effect=lambda v,k=k:self.escribir(k,v.Value)
            if k in (DIR,ENA):
                nodos[k]=[n]
            else:
                self.abb.nodos[k]=n
                self.abb.tipos[k]=ua.VariantType.Float
        await self.abb.descubrir_banda(nodos)

    def escribir(self,k,v):
        if k==DIR:
            self.assertFalse(self.valores[ENA])
        self.historial.append((k,v))
        self.valores[k]=v

    async def test_supervisor_opc(self):
        from scripts.lib.comunicacion_opcua import cliente_seguro
        with patch("scripts.lib.comunicacion_opcua.Client") as factory:
            factory.return_value.set_security=AsyncMock()
            await cliente_seguro(self.abb.url,"","")
            factory.assert_called_once_with(self.abb.url,watchdog_intervall=4.0)
        await self.abb.registrar_desconexion(TimeoutError())
        self.assertIn("tiempo de respuesta",self.abb.causa_desconexion)
        await self.abb.registrar_desconexion(ConnectionError("transport lost"))
        self.assertIn("transport lost",self.abb.causa_desconexion)
        self.assertFalse(self.historial)

    async def test_sesion_fisica_simulada(self):
        cfg=json.loads((ROOT/"config/hmi.json").read_text())
        a=ABB(cfg,False,operar_fisico=True)
        self.assertFalse(a.escritura)
        nodos=self.abb.nodos
        for k,n in nodos.items():
            n.read_browse_name.return_value=ua.QualifiedName(k,3)
            n.read_data_type_as_variant_type.return_value=ua.VariantType.Float if k in NUM else ua.VariantType.Boolean
        raiz=AsyncMock()
        raiz.read_browse_name.return_value=ua.QualifiedName(a.cfg["controlador"],3)
        io=AsyncMock()
        io.get_children.return_value=[nodos[k] for k in (DIR,ENA,"DI_01","DO_05")]
        cliente=self.abb.client
        cliente.get_node=Mock(side_effect=lambda ruta: raiz if ruta==a.raiz else
                              io if ruta.endswith("IO_Signals") else nodos[ruta.split("/")[-1]])
        with patch("scripts.communication.abb.cliente_seguro",new=AsyncMock(return_value=cliente)):
            await a.abrir("","")
            self.assertTrue(a.escritura and a.banda_escritura)
            self.assertFalse(self.historial)
            with self.assertRaises(RuntimeError):
                await a.preparar_pieza_virtual()
            await a.conveyor_forward()
            await a.conveyor_stop()
            self.valores.update(DI_01=True,HMI_Listo=True)
            await a.enviar(Orden(1,1,(22,32),monotonic()+2,Event()))
            self.assertEqual([k for k,v in self.historial],
                             [ENA,DIR,ENA,ENA,"Pos_X","Pos_Y","Tipo_Pieza","HMI_Id"])
            nodos["HMI_Id"].get_user_access_level.return_value={ua.AccessLevel.CurrentRead}
            b=ABB(cfg,False,operar_fisico=True)
            await b.abrir("","")
            self.assertFalse(b.escritura or b.banda_escritura)

    async def test_preparar_virtual(self):
        self.valores["DI_01"]=True
        await self.abb.preparar_pieza_virtual()
        self.assertEqual(self.historial,[("DI_01",False),("DI_01",True)])

    async def test_bloqueos_di(self):
        for k,v in [("Ocupado",True),("HMI_Id",1),(ENA,True),("HMI_Listo",True)]:
            anterior=self.valores[k]
            self.valores[k]=v
            with self.assertRaises(RuntimeError):
                await self.abb.preparar_pieza_virtual()
            self.valores[k]=anterior
        self.abb.nodos["DI_01"].get_user_access_level.return_value={ua.AccessLevel.CurrentRead}
        with self.assertRaisesRegex(RuntimeError,"solo lectura"):
            await self.abb.preparar_pieza_virtual()
        self.abb.virtual=False
        with self.assertRaisesRegex(RuntimeError,"virtual"):
            await self.abb.preparar_pieza_virtual()
        self.assertFalse(self.historial)

    async def test_mandos(self):
        self.assertEqual(self.historial,[])
        await self.abb.conveyor_forward()
        await self.abb.conveyor_backward()
        await self.abb.conveyor_stop()
        self.assertEqual(self.historial,[(ENA,False),(DIR,True),(ENA,True),
                                         (ENA,False),(DIR,False),(ENA,True),(ENA,False)])
        self.assertIsNone((await self.abb.conveyor_get_status())["motor_fisico"])

    async def test_no_usar_nodos_ambiguos(self):
        direccion,habilitada=self.abb.nodos[DIR],self.abb.nodos[ENA]
        for hijos in ({DIR:[direccion]}, {DIR:[direccion,direccion],ENA:[habilitada]}, {DIR:[direccion],ENA:[direccion]}):
            await self.abb.descubrir_banda(hijos)
            self.assertFalse(self.abb.banda_escritura)
            self.assertTrue(self.abb.problema_banda)
        self.assertFalse(self.historial)

    async def test_fisico_y_ocupado(self):
        self.valores["Ocupado"]=True
        with self.assertRaises(RuntimeError):
            await self.abb.conveyor_forward()
        self.valores["Ocupado"]=False
        self.abb.virtual=False
        for metodo in (self.abb.conveyor_forward,self.abb.conveyor_backward,self.abb.conveyor_stop):
            with self.assertRaises(PermissionError):
                await metodo()
        self.assertFalse(self.historial)

    async def test_retorno_incorrecto(self):
        self.abb.nodos[ENA].read_value.side_effect=lambda:True
        with self.assertRaises(RuntimeError):
            await self.abb.conveyor_backward()
        self.assertEqual(self.historial,[(ENA,False)])

    async def test_rechazo_banda_conserva_lectura(self):
        for nombre in (ENA,DIR):
            with self.subTest(nombre=nombre):
                w=Comunicacion(self.abb,"","")
                self.abb.escritura=self.abb.banda_escritura=True
                nodo=self.abb.nodos[nombre]
                normal=nodo.write_value.side_effect
                nodo.write_value.side_effect=ua.uaerrors.BadUserAccessDenied()
                w.entrada.append(Deslizamiento("avance",2))
                await w.atender_mandos()
                nodo.write_value.side_effect=normal
                s=await self.abb.leer()
                self.assertIn(self.abb.senales[nombre],s["problema_banda"])
                self.assertIn("BadUserAccessDenied",s["diagnostico"])
                self.assertFalse(s["escritura"] or s["banda_auto"] or s[ENA])
                self.assertFalse(w.fin.is_set())
                self.assertIsNone(w.temporizador)
                self.assertNotIn((ENA,True),self.historial)

    async def test_rechazo_paro_no_reporta_motor_detenido(self):
        w=Comunicacion(self.abb,"","")
        self.valores[ENA]=True
        self.abb.nodos[ENA].write_value.side_effect=ua.uaerrors.BadUserAccessDenied()
        w.solicitar_paro()
        await w.atender_mandos()
        s=await self.abb.leer()
        self.assertTrue(s[ENA])
        self.assertFalse(s["banda_auto"])
        self.assertIn("sin confirmar",s["problema_banda"])
        self.assertFalse(w.parada.is_set())

    async def test_prioridad_paro(self):
        w=Comunicacion(self.abb,"","")
        w.entrada.append("avance")
        w.solicitar_paro()
        await w.procesar_solicitud()
        self.assertFalse(w.entrada)
        self.assertEqual(self.historial,[(ENA,False)])

    async def test_deslizamiento_temporizado(self):
        w=Comunicacion(self.abb,"","")
        w.entrada.append(Deslizamiento("retroceso",.1))
        await w.procesar_solicitud()
        self.assertTrue(w.ocupado())
        self.assertTrue(self.valores[ENA])
        self.assertFalse(self.valores[DIR])
        inicio=monotonic()
        await w.recoger_temporizador()
        self.assertGreaterEqual(monotonic()-inicio,.09)
        self.assertFalse(self.valores[ENA])
        self.assertFalse(w.ocupado())

    async def test_interrumpir_deslizamiento(self):
        w=Comunicacion(self.abb,"","")
        w.entrada.append(Deslizamiento("avance",30))
        await w.procesar_solicitud()
        self.assertTrue(self.valores[DIR])
        w.solicitar_paro()
        await w.procesar_solicitud()
        self.assertFalse(self.valores[ENA])
        self.assertFalse(w.ocupado())

    async def test_orden_con_motor_habilitado(self):
        self.valores.update(HMI_Listo=True,DI_01=True,ENA_Conveyor=True)
        with self.assertRaises(RuntimeError):
            await self.abb.enviar(Orden(1,2,(1,2),monotonic()+2,Event()))
        self.assertFalse(self.historial)

    async def test_lote_con_camara_estatica(self):
        c=Ciclo()
        t=monotonic()
        c.iniciar(t,lote=True)
        self.valores.update(HMI_Listo=True,DI_01=True)
        s=await self.abb.leer()
        piezas=[dict(Tipo_Pieza=1,xy=[22,32],confianza=.91),
                dict(Tipo_Pieza=1,xy=[122,32],confianza=.81)]
        c.actualizar(s,t+1)
        o=c.observar(piezas,t+1,s,t+1)
        self.assertEqual(o.xy,(22,32))
        await self.abb.enviar(o)
        self.valores.update(Ocupado=True,HMI_Listo=False)
        s=await self.abb.leer()
        c.actualizar(s,t+2)
        self.assertIsNone(c.observar(piezas,t+2,s,t+2))
        self.valores.update(Ocupado=False,HMI_Fin=1)
        s=await self.abb.leer()
        c.actualizar(s,t+3)
        c.actualizar(s,t+4)
        self.assertIsNone(c.observar(piezas,t+3.9,s,t+4))
        self.assertEqual(c.observar(piezas,t+4,s,t+4),"preparar_di")
        await self.abb.preparar_pieza_virtual()
        self.valores.update(HMI_Listo=True)
        s=await self.abb.leer()
        c.actualizar(s,t+5)
        piezas[0]["xy"]=[24,33]
        piezas[1]["xy"]=[123,31]
        o=c.observar(piezas,t+5.1,s,t+5.1)
        self.assertEqual(o.xy,(123,31))
        await self.abb.enviar(o)
        self.valores.update(HMI_Fin=2,HMI_Listo=False)
        c.actualizar(await self.abb.leer(),t+6)
        self.assertFalse(c.activo)
        self.assertEqual(c.contadores,[0,2,0])
        self.assertFalse(any(k in (DIR,ENA) for k,v in self.historial))

    async def test_lote_sin_confirmacion(self):
        c=Ciclo()
        c.iniciar(0,lote=True)
        s=await self.abb.leer()
        c.actualizar(s,1)
        p=[dict(Tipo_Pieza=1,xy=[22,32],confianza=.91)]
        self.assertEqual(c.observar(p,1,s,1),"preparar_di")
        c.actualizar(s,8)
        self.assertFalse(c.activo)
        self.assertIsNone(c.observar(p,8,s,8))

    async def test_ciclo(self):
        c=Ciclo(1)
        t=monotonic()
        self.valores.update(HMI_Listo=True,DI_01=True,ENA_Conveyor=False)
        s=await self.abb.leer()
        c.iniciar(t,individual=True)
        self.assertIsNone(c.actualizar(s,t))
        p=[dict(Tipo_Pieza=1,xy=[22,32],confianza=.91)]
        self.assertIsNone(c.observar(p,t+.3,s,t+.3))
        c.actualizar(s,t+1.6)
        self.assertIsNone(c.observar(p,t+.7,s,t+1.6))
        p[0]["xy"]=[50,71]
        o=c.observar(p,t+1.7,s,t+1.8)
        await self.abb.enviar(o)
        self.assertEqual(self.historial[-4:],[("Pos_X",50.),("Pos_Y",71.),
                                              ("Tipo_Pieza",1.),("HMI_Id",1.)])
        self.valores.update(Ocupado=True,HMI_Listo=False)
        self.assertIsNone(c.actualizar(await self.abb.leer(),t+2))
        self.assertFalse(self.valores[ENA])
        self.valores.update(Ocupado=False,HMI_Fin=1)
        self.assertIsNone(c.actualizar(await self.abb.leer(),t+5))
        self.assertEqual(c.contadores,[0,1,0])
        self.assertFalse(c.activo)
        self.assertFalse(any(k in (DIR,ENA) for k,v in self.historial))
        self.assertIsNone(c.observar(p,t+6,s,t+6))

    async def test_banda_habilitada_bloquea_recogida(self):
        c=Ciclo()
        c.iniciar(0,individual=True)
        self.valores.update(ENA_Conveyor=True)
        with self.assertRaises(RuntimeError):
            c.actualizar(await self.abb.leer(),0)
        self.assertFalse(c.activo)

    async def test_perdida_de_senal_y_pausa(self):
        c=Ciclo()
        self.valores.update(HMI_Listo=True,DI_01=True,ENA_Conveyor=False)
        c.iniciar(0,individual=True)
        c.actualizar(await self.abb.leer(),0)
        c.pausar(.1)
        self.assertIsNone(c.actualizar(await self.abb.leer(),.2))
        c.pausar(.3)
        self.assertIsNone(c.actualizar(await self.abb.leer(),.4))
        with self.assertRaises(RuntimeError):
            c.actualizar({},.5)
        self.assertFalse(c.activo)
