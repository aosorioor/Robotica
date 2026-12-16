"""Cliente OPC UA con autorización física explícita por sesión."""
import asyncio
from scripts.control.ciclo import libre
from time import monotonic
from asyncua import ua
from scripts.lib.comunicacion_opcua import URL, cliente_seguro
from scripts.control.ciclo import disponible
from .conveyor import Conveyor, DIR, ENA

NUM = {"Pos_X","Pos_Y","Angulo","Tipo_Pieza","HMI_Id","HMI_Fin"}
BOOL = {"Ocupado","HMI_Listo"}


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
                if k in ("DI_01",self.pinza):
                    tipo=await n.read_data_type_as_variant_type()
                    if tipo in (ua.VariantType.Boolean,ua.VariantType.Byte,ua.VariantType.Int16,
                                ua.VariantType.UInt16,ua.VariantType.Int32,ua.VariantType.UInt32,
                                ua.VariantType.Float,ua.VariantType.Double):
                        self.nodos[k]=n
        except ua.UaStatusCodeError:
            self.avisos.append("E/S inaccesibles")
        if not self.nodos:
            raise RuntimeError("No se encontraron nodos en "+self.base)
        for k in sorted({"DI_01",self.pinza}-self.nodos.keys()):
            self.avisos.append(k+" no disponible o tipo incompatible")
        completos=(NUM|BOOL|{"DI_01",self.pinza})<=self.nodos.keys()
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

    async def leer(self):
        valores=await self.client.read_values(list(self.nodos.values()))
        estado=dict(zip(self.nodos,valores), escritura=self.escritura, pinza=self.pinza,
                    diagnostico=" · ".join(self.avisos), banda_auto=self.banda_escritura,
                    problema_banda=self.problema_banda, banda_ids=self.banda_ids.copy())
        if self.banda_escritura and any(type(estado.get(k)) is not bool for k in (DIR,ENA)):
            raise RuntimeError("Lectura de banda no válida")
        return estado

    async def preparar_pieza_virtual(self):
        """Simula una entrada nueva sin publicar una orden de movimiento."""
        async with self._io_lock:
            if not self.virtual or not self.escritura or not self.banda_escritura:
                raise RuntimeError("Solo disponible en CAIN virtual")
            nodo=self.nodos["DI_01"]
            if ua.AccessLevel.CurrentWrite not in await nodo.get_user_access_level():
                raise RuntimeError("DI_01 de solo lectura. Usa las señales de RobotStudio.")
            tipo=await nodo.read_data_type_as_variant_type()
            for nivel in (0,1):
                s=await self.leer()
                if (self._inhibir() or not libre(s) or s.get(ENA) is not False
                        or s.get("HMI_Listo") is not False or s.get("DI_01") not in (0,1)
                        or (nivel and s["DI_01"]!=0)):
                    raise RuntimeError("Revisa RAPID, la banda y DI_01 antes de preparar otra pieza")
                valor=bool(nivel) if tipo==ua.VariantType.Boolean else nivel
                if tipo in (ua.VariantType.Float,ua.VariantType.Double):
                    valor=float(nivel)
                await nodo.write_value(ua.Variant(valor,tipo))
                await asyncio.sleep(.25)
                if await nodo.read_value()!=nivel:
                    raise RuntimeError("DI_01 no confirmó el cambio. Revisa las señales de RobotStudio.")

    async def enviar(self,o):
        async with self._io_lock:
            await self._enviar(o)

    async def _enviar(self,o):
        def validar(s):
            if (not self.escritura or not disponible(s) or o.cancelada.is_set() or monotonic()>o.vence
                    or not s.get("banda_auto") or s.get(ENA) is not False
                    or int(s["HMI_Id"])%999999+1!=o.numero):
                raise RuntimeError("Orden cancelada, caducada o controlador no disponible")
        validar(await self.leer())
        campos={"Pos_X":o.xy[0],"Pos_Y":o.xy[1],"Tipo_Pieza":o.clase}
        for k,v in campos.items():
            await self.nodos[k].write_value(ua.Variant(float(v),self.tipos[k]))
        actual=await self.leer()
        if any(abs(actual[k]-v)>.001 for k,v in campos.items()):
            raise RuntimeError("Lectura de retorno diferente a la orden")
        validar(actual)
        await self.nodos["HMI_Id"].write_value(ua.Variant(float(o.numero),self.tipos["HMI_Id"]))

    async def cerrar(self):
        if hasattr(self,"client"):
            await asyncio.wait_for(self.client.disconnect(),5)
