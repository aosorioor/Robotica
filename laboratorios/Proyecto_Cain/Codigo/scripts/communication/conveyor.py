"""E/S digitales de la banda CAIN. El retorno de las DO no mide velocidad."""
import asyncio
from asyncua import ua
from scripts.control.ciclo import libre
from scripts.lib.registro import log

DIR = "DIR_Conveyor"
ENA = "ENA_Conveyor"

class AccesoBandaDenegado(PermissionError):
    """El servidor rechazó un acceso durante un mando de banda."""


class Conveyor:
    def __init__(self):
        self._io_lock = asyncio.Lock()
        self._inhibir = lambda: False
        self.publicar_banda = lambda estado: None
        self.banda_ids = {}
        self.banda_escritura = False
        self.banda_propia = False
        self.problema_banda = ""

    async def descubrir_banda(self, hijos):
        """Los NodeId proceden de Browse, sin construir rutas de señales."""
        self.banda_ids.clear()
        self.banda_escritura = False
        self.problema_banda = ""
        for nombre in (DIR, ENA):
            self.nodos.pop(nombre, None)
        for rol in (DIR, ENA):
            nombre = self.senales[rol]
            candidatos = hijos.get(rol, [])
            if len(candidatos) != 1:
                self.problema_banda = f"{nombre} · {len(candidatos)} coincidencias"
                return
            nodo = candidatos[0]
            if await nodo.read_data_type_as_variant_type() != ua.VariantType.Boolean:
                self.problema_banda = f"{nombre} · se esperaba Boolean"
                return
            permisos = await nodo.get_user_access_level()
            if ua.AccessLevel.CurrentRead not in permisos:
                self.problema_banda = f"{nombre} sin lectura"
                return
            if ua.AccessLevel.CurrentWrite not in permisos:
                self.problema_banda = f"{nombre} sin escritura"
            self.banda_ids[nombre] = nodo.nodeid.to_string()
        if len(set(self.banda_ids.values())) != 2:
            self.problema_banda = "NodeId de banda duplicado"
            return
        self.nodos.update({k: hijos[k][0] for k in (DIR, ENA)})
        await self.conveyor_get_status()
        self.banda_escritura = self.escritura and (self.virtual or self.operar_fisico) and not self.problema_banda

    async def conveyor_get_status(self):
        if not {DIR, ENA} <= self.nodos.keys():
            raise RuntimeError("Banda sin verificar")
        direccion, habilitada = await self.client.read_values([self.nodos[DIR], self.nodos[ENA]])
        if type(direccion) is not bool or type(habilitada) is not bool:
            raise RuntimeError("Lectura de banda no válida")
        return {DIR: direccion, ENA: habilitada, "motor_fisico": None}

    async def _salida(self, nombre, valor):
        if not ((self.virtual or self.operar_fisico) and self.escritura and self.banda_escritura):
            raise PermissionError("Banda de solo lectura")
        nodo = self.nodos[nombre]
        operacion="escribir"
        log.info("Banda · escribiendo %s=%d",self.senales[nombre],valor)
        try:
            await nodo.write_value(ua.Variant(valor, ua.VariantType.Boolean))
            operacion="leer retorno de"
            retorno=await nodo.read_value()
        except ua.uaerrors.BadUserAccessDenied as exc:
            raise AccesoBandaDenegado(
                f"BadUserAccessDenied al {operacion} {self.senales[nombre]} = {int(valor)}") from exc
        if retorno is not valor:
            raise RuntimeError(f"{self.senales[nombre]} no confirmó el valor solicitado")
        log.info("Banda · retorno confirmado %s=%d",self.senales[nombre],valor)

    async def conveyor_stop(self):
        async with self._io_lock:
            await self._salida(ENA, False)
            self.banda_propia = False

    async def _marcha(self, avance):
        async with self._io_lock:
            if not self.banda_escritura or not (self.virtual or self.operar_fisico):
                raise PermissionError("Banda de solo lectura")
            inicial=await self.leer()
            self.publicar_banda(inicial)
            if self._inhibir():
                return
            if inicial.get("bloqueo_irc5") or not libre(inicial):
                raise RuntimeError("Marcha bloqueada por parada u orden pendiente")
            await self._salida(ENA, False)
            if self._inhibir():
                return
            await self._salida(DIR, avance)
            s = await self.leer()
            self.publicar_banda(s)
            if self._inhibir():
                return
            if s.get("bloqueo_irc5") or not libre(s) or s[ENA] is not False or s[DIR] is not avance:
                raise RuntimeError("Interbloqueo de banda antes de habilitar")
            self.banda_propia = True
            try:
                await self._salida(ENA, True)
            except AccesoBandaDenegado as exc:
                # Si no se pudo comprobar el retorno, la salida podría estar activa.
                try:
                    await self._salida(ENA, False)
                    self.banda_propia=False
                except AccesoBandaDenegado as paro:
                    raise AccesoBandaDenegado(f"{exc} · {paro}") from paro
                raise
            except BaseException:
                await self._salida(ENA, False)
                raise

    async def conveyor_forward(self):
        await self._marcha(True)

    async def conveyor_backward(self):
        await self._marcha(False)
