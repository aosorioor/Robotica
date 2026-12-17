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
        async def escribir_lote(nodes,values,raise_on_partial_error):
            for nodo,valor in zip(nodes,values):
                await nodo.write_value(valor)
            return [ua.StatusCode() for _ in nodes]
        self.abb.client.write_values.side_effect=escribir_lote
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
        self.valores.update(OperatingMode=2,ControllerState=3,ControllerExecutionState=2)
        for nombre in ("OperatingMode","ControllerState","ControllerExecutionState"):
            nodos[nombre]=AsyncMock()
            nodos[nombre].nombre=nombre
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
            estado=await a.leer()
            self.assertIn("GuardStop",estado["estado_irc5"])
            with self.assertRaises(RuntimeError):
                await a.conveyor_forward()
            with self.assertRaisesRegex(RuntimeError,"GuardStop"):
                await a.enviar(Orden(1,1,(22,32),monotonic()+2,Event()))
            self.assertFalse(self.historial)
            self.valores.update(OperatingMode=0,ControllerState=2,ControllerExecutionState=1)
            await a.conveyor_forward()
            await a.conveyor_stop()
            self.valores.update(DI_01=False,HMI_Listo=True)
            await a.enviar(Orden(1,1,(22,32),monotonic()+2,Event()))
            self.assertEqual([k for k,v in self.historial],
                             [ENA,DIR,ENA,ENA,"Pos_X","Pos_Y","Tipo_Pieza","HMI_Id"])
            nodos["HMI_Id"].get_user_access_level.return_value={ua.AccessLevel.CurrentRead}
            b=ABB(cfg,False,operar_fisico=True)
            await b.abrir("","")
            self.assertFalse(b.escritura or b.banda_escritura)

    async def test_rearme_solo_si_rapid_espera_y_sin_movimiento(self):
        from scripts.hmi.workers import Rearme
        self.abb.pinza="DO_05"
        self.valores.update(HMI_Id=1,HMI_Fin=0,Ocupado=True,HMI_Listo=False)
        w=Comunicacion(self.abb,"","")
        for estado in [dict(HMI_Recuperable=False),dict(HMI_Recuperable=True,DO_05=True),
                       dict(DO_05=False,ENA_Conveyor=True),dict(ENA_Conveyor=False,HMI_Id=2)]:
            self.valores.update(estado)
            w.entrada.append(Rearme(1,monotonic()+2))
            await w.procesar_solicitud()
            self.assertFalse(self.historial)
        self.valores["HMI_Id"]=1
        w.entrada.append(Rearme(1,monotonic()+2))
        await w.procesar_solicitud()
        self.assertEqual(self.historial,[("HMI_Rearmar",True)])

    async def test_rechazo_sin_contar_ni_repetir(self):
        c=Ciclo()
        c.activo=c.individual=c.lote=True
        c.pendiente=Orden(1,1,(1,2),monotonic()+2,Event())
        c.actualizar(dict(HMI_Id=1,HMI_Fin=1,Ocupado=False,HMI_Rechazo=True,
                          banda_auto=True,ENA_Conveyor=False),monotonic())
        self.assertFalse(c.activo)
        self.assertIsNone(c.pendiente)
        self.assertEqual(c.contadores,[0,0,0])

    async def test_home_solo_tras_descarga(self):
        c=Ciclo()
        self.abb.pinza="DO_05"
        self.valores.update(HMI_Listo=True,HMI_HomeOK=True)
        s=await self.abb.leer()
        for bloqueo in [dict(HMI_Id=9,HMI_Fin=8),dict(Ocupado=True),dict(HMI_HomeOK=False),
                        dict(ENA_Conveyor=True),dict(bloqueo_irc5=True)]:
            self.assertIsNone(c.solicitar_home(dict(s,**bloqueo),monotonic()))
        orden=c.solicitar_home(s,monotonic())
        self.assertIsNotNone(orden)
        self.valores["DO_05"]=True
        with self.assertRaisesRegex(RuntimeError,"pinza"):
            await self.abb.enviar(orden)
        self.assertFalse(self.historial)
        self.valores["DO_05"]=False
        await self.abb.enviar(orden)
        self.assertEqual(self.historial,[("Tipo_Pieza",3),("HMI_Id",1)])
        c.actualizar(dict(s,HMI_Id=1,HMI_Fin=1,HMI_HomeOK=False),monotonic())
        self.assertIsNone(c.pendiente)
        self.assertEqual(c.contadores,[0,0,0])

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

    async def test_conflicto_durante_deslizamiento(self):
        w=Comunicacion(self.abb,"","")
        w.entrada.append(Deslizamiento("avance",2))
        await w.atender_mandos()
        self.valores["Ocupado"]=True
        actual=await w.supervisar_banda(await self.abb.leer())
        self.assertFalse(actual[ENA])
        self.assertFalse(w.fin.is_set())
        self.assertIsNone(w.temporizador)
        self.assertEqual(self.historial,[(ENA,False),(DIR,True),(ENA,True),(ENA,False)])

    async def test_prioridad_paro(self):
        w=Comunicacion(self.abb,"","")
        w.entrada.append("avance")
        w.solicitar_paro()
        await w.procesar_solicitud()
        self.assertFalse(w.entrada)
        self.assertEqual(self.historial,[(ENA,False)])

    async def test_paro_durante_validacion_de_marcha(self):
        w=Comunicacion(self.abb,"","")
        def interrumpir(s):
            w.publicar(s)
            w.solicitar_paro()
        self.abb.publicar_banda=interrumpir
        w.entrada.append(Deslizamiento("avance",2))
        await w.atender_mandos()
        self.assertFalse(w.salida[-1][1][ENA])
        self.assertIsNone(w.temporizador)
        await w.atender_mandos()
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

    async def test_rechazo_parcial_sin_activacion(self):
        self.valores.update(HMI_Listo=True,DI_01=False)
        self.abb.client.write_values.side_effect=None
        self.abb.client.write_values.return_value=[
            ua.StatusCode(),ua.StatusCode(ua.StatusCodes.BadUserAccessDenied),ua.StatusCode()]
        w=Comunicacion(self.abb,"","")
        errores=[]
        w.sin_activar.connect(lambda o,m:errores.append(m))
        w.entrada.append(Orden(1,2,(1,2),monotonic()+2,Event()))
        await w.procesar_solicitud()
        self.assertIn("Pos_Y",errores[0])
        self.assertFalse(w.fin.is_set())
        self.abb.nodos["HMI_Id"].write_value.assert_not_awaited()

    async def test_latencia_actualiza_telemetria_sin_extender_orden(self):
        self.valores.update(HMI_Listo=True,DI_01=False)
        muestras=[]
        o=Orden(1,2,(-128.365,-43.901),12,Event())
        with patch("scripts.communication.abb.monotonic",side_effect=[10.1,12.1]):
            with self.assertRaisesRegex(RuntimeError,"vencido"):
                await self.abb.enviar(o,muestras.append)
        self.assertEqual(len(muestras),2)
        self.assertEqual(muestras[-1]["Tipo_Pieza"],2)
        self.abb.client.write_values.assert_awaited_once()
        self.abb.nodos["HMI_Id"].write_value.assert_not_awaited()

    async def test_reutilizar_lectura_reciente(self):
        self.valores.update(HMI_Listo=True)
        previa=await self.abb.leer(resumen=True)
        self.assertNotIn("Pos_X",previa)
        self.assertIn(ENA,previa)
        self.abb.client.read_values.reset_mock()
        orden=Orden(1,2,(1,2),monotonic()+2,Event())
        await self.abb.enviar(orden,previa=(monotonic(),previa))
        self.abb.client.read_values.assert_awaited_once()
        self.assertEqual(self.historial[-1],("HMI_Id",1))

    async def test_primera_deteccion_reciente_sin_espera(self):
        self.valores.update(HMI_Listo=True)
        orden=Orden(1,1,(1,2),12,Event(),revisar_vision=True)
        orden.observar_agarre([dict(Tipo_Pieza=1,xy=(1,2))],10)
        with (patch("scripts.communication.abb.monotonic",return_value=10.4),
              patch("scripts.communication.abb.asyncio.sleep",new=AsyncMock()) as esperar):
            await self.abb.enviar(orden)
            esperar.assert_not_awaited()
        self.abb.nodos["HMI_Id"].write_value.assert_awaited_once()

    async def test_latencia_cain_con_vision_actualizada(self):
        self.valores.update(HMI_Listo=True)
        # Cuadro original en t=10. La verificación termina a los 3.297 s.
        for xy,t,error in [((5,2),13.1,"desplazado"),((1,2),12.3,"fuera de plazo"),((1,2),13.1,None)]:
            orden=Orden(1,2,(1,2),12,Event(),revisar_vision=True)
            def publicar(s):
                if "Pos_X" in s:
                    orden.observar_agarre([dict(Tipo_Pieza=2,xy=xy)],t)
            with patch("scripts.communication.abb.monotonic",return_value=13.297) as reloj:
                reloj.side_effect=lambda: 10.715 if reloj.call_count==1 else 13.297
                if error:
                    with self.assertRaisesRegex(RuntimeError,error):
                        await self.abb.enviar(orden,publicar)
                    self.abb.nodos["HMI_Id"].write_value.assert_not_awaited()
                else:
                    await self.abb.enviar(orden,publicar)
                    self.abb.nodos["HMI_Id"].write_value.assert_awaited_once()

    async def test_respuesta_id_perdida_sin_reenvio(self):
        self.valores.update(HMI_Listo=True,DI_01=False)
        escritura=self.abb.nodos["HMI_Id"].write_value
        escritura.side_effect=TimeoutError("Sin respuesta")
        with self.assertLogs("cain.hmi",level="ERROR") as registro:
            with self.assertRaises(TimeoutError):
                await self.abb.enviar(Orden(1,2,(1,2),monotonic()+2,Event()))
        escritura.assert_awaited_once()
        self.assertIn("HMI_Id sin confirmar",registro.output[0])

    async def test_orden_con_motor_habilitado(self):
        self.valores.update(HMI_Listo=True,DI_01=True,ENA_Conveyor=True)
        with self.assertRaises(RuntimeError):
            await self.abb.enviar(Orden(1,2,(1,2),monotonic()+2,Event()))
        self.assertFalse(self.historial)

    async def test_lote_con_camara_estatica(self):
        c=Ciclo()
        t=monotonic()
        c.iniciar(t,lote=True)
        self.valores.update(HMI_Listo=True,DI_01=False)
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
        self.assertIsNone(c.observar(piezas,t+4,s,t+4))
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
        self.assertIsNone(c.observar(p,1,s,1))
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
