"""Cliente OPC UA con autorización física explícita por sesión."""
import asyncio
from scripts.lib.registro import log
from time import perf_counter
from scripts.control.ciclo import libre, HOME
from math import isfinite
from time import monotonic
from asyncua import ua
from scripts.lib.comunicacion_opcua import URL, cliente_seguro
from scripts.control.ciclo import disponible
from .conveyor import Conveyor, DIR, ENA

NUM = {"Pos_X","Pos_Y","Angulo","Tipo_Pieza","HMI_Id","HMI_Fin"}
OPCIONALES={"HMI_HomeOK","HMI_Recuperable","HMI_Rearmar","HMI_Rechazo"}
BOOL = {"Ocupado","HMI_Listo"}|OPCIONALES

class OrdenSinActivar(RuntimeError):
    """Fallo anterior a cualquier intento de escribir HMI_Id."""


class ABB(Conveyor):
    def __init__(self,config,virtual,*,operar_fisico=False):
        super().__init__()
        self.virtual=virtual
        # Claves internas estables para el ciclo. Browse usa los nombres de cada estación.
        self.senales=({DIR:"FWD_Conveyor",ENA:"BWD_Conveyor"} if virtual else {DIR:DIR,ENA:ENA})
        self.pinza="DO_01" if virtual else "DO_05"
        self.cfg=config["virtual" if virtual else "fisico"]
        self.url=self.cfg.get("url",URL)
        self.raiz=f'ns={self.cfg["namespace"]};s={self.cfg["controlador"]}'
        self.base=self.raiz+"/RAPID/T_ROB1/"+self.cfg["modulo"]+"/"
        self.escritura=virtual and self.raiz=="ns=3;s=CAIN_Virtual" and self.url==URL and self.cfg["modulo"]=="Module1"
        self.operar_fisico=bool(not virtual and operar_fisico and self.url==URL
                                 and self.raiz=="ns=3;s=IRC5_CAIN_EJEMPLO"
                                 and self.cfg["modulo"]=="Module1")
        self.nodos={}
        self.tipos={}
        self.avisos=[]
        self.causa_desconexion=""
        if not self.escritura and not self.operar_fisico:
            self.avisos.append("Perfil físico" if not virtual else "Ruta virtual no autorizada")

    async def registrar_desconexion(self,exc):
        if isinstance(exc,TimeoutError):
            self.causa_desconexion="Supervisor OPC UA · tiempo de respuesta agotado"
        else:
            self.causa_desconexion=f"Supervisor OPC UA · {type(exc).__name__} · {exc}"

    async def abrir(self,user,password):
        if not self.url or not self.cfg["controlador"]:
            raise ValueError("Completa el perfil físico en config/hmi.json. Solo lectura.")
        self.client=await cliente_seguro(self.url,user,password)
        self.causa_desconexion=""
        self.client.connection_lost_callback=self.registrar_desconexion
        await self.client.connect()
        if not self.virtual:
            for nombre in ("OperatingMode","ControllerState","ControllerExecutionState"):
                self.nodos[nombre]=self.client.get_node(self.raiz+"/"+nombre)
        for k in sorted(NUM|BOOL):
            n=self.client.get_node(self.base+k)
            try:
                tipo=await n.read_data_type_as_variant_type()
            except ua.UaStatusCodeError as exc:
                self.avisos.append(f"{k} · {ua.StatusCode(exc.code).name}")
                continue
            if tipo not in ((ua.VariantType.Float,ua.VariantType.Double) if k in NUM else (ua.VariantType.Boolean,)):
                self.avisos.append(f"{k} · tipo incompatible ({tipo.name})")
                continue
            self.nodos[k]=n
            self.tipos[k]=tipo
        hijos={}
        try:
            io=self.client.get_node(self.raiz+"/IO_System/IO_Signals")
            for n in await io.get_children():
                k=(await n.read_browse_name()).Name
                for rol,nombre in self.senales.items():
                    if k==nombre:
                        hijos.setdefault(rol,[]).append(n)
                if k==self.pinza:
                    tipo=await n.read_data_type_as_variant_type()
                    if tipo in (ua.VariantType.Boolean,ua.VariantType.Byte,ua.VariantType.Int16,
                                ua.VariantType.UInt16,ua.VariantType.Int32,ua.VariantType.UInt32,
                                ua.VariantType.Float,ua.VariantType.Double):
                        self.nodos[k]=n
        except ua.UaStatusCodeError:
            self.avisos.append("E/S inaccesibles")
        if not self.nodos:
            raise RuntimeError("No se encontraron nodos en "+self.base)
        for k in sorted({self.pinza}-self.nodos.keys()):
            self.avisos.append(k+" no disponible o tipo incompatible")
        completos=(NUM|(BOOL-OPCIONALES)|{self.pinza})<=self.nodos.keys()
        if self.operar_fisico and completos:
            alias=await self.client.get_node(self.raiz).read_browse_name()
            if alias.Name!=self.cfg["controlador"] or alias.NamespaceIndex!=3:
                raise RuntimeError("El controlador no coincide con CAIN físico")
            for campo in ("Pos_X","Pos_Y","Tipo_Pieza","HMI_Id"):
                permisos=await self.nodos[campo].get_user_access_level()
                if not {ua.AccessLevel.CurrentRead,ua.AccessLevel.CurrentWrite}<=permisos:
                    self.avisos.append(f"{campo} sin permisos de operación")
                    break
            else:
                self.escritura=True
        self.escritura=self.escritura and completos
        try:
            await self.descubrir_banda(hijos)
        except ua.UaStatusCodeError as e:
            self.problema_banda = str(e)

    async def leer(self,*,resumen=False):
        claves=[k for k in self.nodos if not resumen or k not in {"Pos_X","Pos_Y","Angulo","Tipo_Pieza"}]
        valores=await self.client.read_values([self.nodos[k] for k in claves])
        if len(valores)!=len(claves):
            raise RuntimeError("Lectura OPC UA incompleta")
        estado=dict(zip(claves,valores), escritura=self.escritura, pinza=self.pinza,
                    diagnostico=" · ".join(self.avisos), banda_auto=self.banda_escritura,
                    problema_banda=self.problema_banda, banda_ids=self.banda_ids.copy())
        if self.banda_escritura and any(type(estado.get(k)) is not bool for k in (DIR,ENA)):
            raise RuntimeError("Lectura de banda no válida")
        if not self.virtual:
            modo=estado.get("OperatingMode")
            controlador=estado.get("ControllerState")
            ejecucion=estado.get("ControllerExecutionState")
            estado["estado_irc5"]=" · ".join((
                {0:"Automático",2:"Manual reducido",3:"Manual rápido"}.get(modo,"Modo sin confirmar"),
                {1:"Motores apagados",2:"Motores encendidos",3:"GuardStop · parada de protección",
                 4:"Parada de emergencia",5:"Rearme de emergencia",6:"Fallo del sistema"}.get(controlador,"Estado sin confirmar"),
                {1:"RAPID en ejecución",2:"RAPID detenido"}.get(ejecucion,"RAPID sin confirmar")))
            estado["bloqueo_irc5"]=(modo,controlador,ejecucion)!=(0,2,1)
        return estado

    async def rearmar(self,numero,vence):
        async with self._io_lock:
            s=await self.leer(resumen=True)
            if (not self.escritura or self._inhibir() or monotonic()>vence
                    or s.get("bloqueo_irc5") or s.get("HMI_Id")!=numero
                    or s.get("HMI_Recuperable") is not True or s.get("HMI_Rearmar") is not False
                    or s.get("HMI_Listo") is not False or s.get("HMI_Rechazo") is None
                    or s.get(ENA) is not False or s.get(self.pinza)!=0):
                raise OrdenSinActivar("Rearme cancelado · revisa estado y postura en RAPID")
            await self.nodos["HMI_Rearmar"].write_value(ua.Variant(True,ua.VariantType.Boolean))

    async def enviar(self,o,publicar=None,previa=None):
        async with self._io_lock:
            await self._enviar(o,publicar,previa)

    async def _enviar(self,o,publicar,previa):
        inicio=perf_counter()
        def etapa(nombre):
            log.info("Orden %s · %s · %.3f s desde inicio de envío",
                     o.numero,nombre,perf_counter()-inicio)
        def validar(s,final=False):
            if o.cancelada.is_set() or self._inhibir():
                raise OrdenSinActivar("Envío cancelado")
            ahora=monotonic()
            if final and o.revisar_vision:
                if ahora>o.vence+2:
                    raise OrdenSinActivar("Preparación superior a 4 s")
                muestra=o.muestra
                if not muestra or not 0<=ahora-muestra[0]<=0.5:
                    edad=f"{ahora-muestra[0]:.2f} s" if muestra else "sin datos"
                    raise OrdenSinActivar(f"Última detección fuera de plazo ({edad}, máximo 0.50 s)")
                if not muestra[1]:
                    raise OrdenSinActivar("Agarre desplazado, ausente o ambiguo")
            elif ahora>o.vence:
                raise OrdenSinActivar("Fotograma vencido durante el envío")
            if s.get("bloqueo_irc5"):
                raise OrdenSinActivar(s["estado_irc5"])
            if not self.escritura or not s.get("banda_auto") or s.get(ENA) is not False:
                raise OrdenSinActivar("Sin permiso de operación o banda habilitada")
            if not disponible(s) or not libre(s) or int(s["HMI_Id"])%999999+1!=o.numero:
                raise OrdenSinActivar("RAPID no disponible · revisa HMI_Listo y los identificadores")
            if o.clase==HOME and (s.get("HMI_HomeOK") is not True or s.get(self.pinza)!=0):
                raise OrdenSinActivar("Home requiere fin de recogida y salida de pinza desactivada")
        if previa and 0<=monotonic()-previa[0]<=.25:
            etapa("lectura previa reutilizada")
            validar(previa[1])
        else:
            etapa("lectura previa")
            previo=await self.leer(resumen=True)
            if publicar:
                publicar(previo)
            validar(previo)
        if o.clase==HOME:
            etapa("solicitud Home sin coordenadas")
            campos={"Tipo_Pieza":HOME}
        else:
            etapa("escritura de XY y tipo")
            campos={"Pos_X":o.xy[0],"Pos_Y":o.xy[1],"Tipo_Pieza":o.clase}
        # Una petición para los tres datos. El servidor puede aceptar solo una parte.
        resultados=await self.client.write_values(
            [self.nodos[k] for k in campos],
            [ua.Variant(float(v),self.tipos[k]) for k,v in campos.items()],
            raise_on_partial_error=False)
        if len(resultados)!=len(campos):
            raise OrdenSinActivar("Respuesta de escritura incompleta")
        for k,resultado in zip(campos,resultados):
            if not resultado.is_good():
                raise OrdenSinActivar(f"{k} · {resultado.name}")
        etapa("lectura de verificación")
        actual=await self.leer()
        etapa("retorno recibido")
        if publicar:
            publicar(actual)
        if o.revisar_vision:
            # La cámara y OPC son independientes. Solo esperar si la muestra ya caducó.
            limite=perf_counter()+.45
            while perf_counter()<limite:
                muestra=o.muestra
                if muestra and (not muestra[1] or monotonic()-muestra[0]<=.5):
                    break
                if o.cancelada.is_set() or self._inhibir():
                    break
                await asyncio.sleep(.015)
        validar(actual,final=True)
        for k,v in campos.items():
            valor=actual.get(k)
            if valor is None or not isfinite(valor) or abs(valor-v)>.001:
                raise OrdenSinActivar(f"{k} · retorno {valor}, esperado {v}")
        # Desde aquí un error de transporte deja la aceptación indeterminada.
        o.activando=True
        etapa("solicitud de HMI_Id")
        try:
            await self.nodos["HMI_Id"].write_value(ua.Variant(float(o.numero),self.tipos["HMI_Id"]))
        except (Exception,asyncio.CancelledError):
            log.exception("Orden %s · HMI_Id sin confirmar, revisar RAPID. Sin reenvío.",o.numero)
            raise
        etapa("HMI_Id aceptado")

    async def cerrar(self):
        if hasattr(self,"client"):
            await asyncio.wait_for(self.client.disconnect(),5)
