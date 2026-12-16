"""E/S digitales de la banda CAIN. El retorno de las DO no mide velocidad."""
import asyncio
from asyncua import ua
from scripts.control.ciclo import libre

FWD = "FWD_Conveyor"
BWD = "BWD_Conveyor"


class Conveyor:
    def __init__(self):
        self._io_lock = asyncio.Lock()
        self._inhibir = lambda: False
        self.banda_ids = {}
        self.banda_escritura = False
        self.banda_propia = False
        self.problema_banda = ""

    async def descubrir_banda(self, hijos):
        """Los NodeId proceden de Browse, sin construir rutas de señales."""
        self.banda_ids.clear()
        self.banda_escritura = False
        self.problema_banda = ""
        for nombre in (FWD, BWD):
            self.nodos.pop(nombre, None)
        for nombre in (FWD, BWD):
            candidatos = hijos.get(nombre, [])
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
        self.nodos.update({k: hijos[k][0] for k in (FWD, BWD)})
        await self.conveyor_get_status()
        self.banda_escritura = self.escritura and self.virtual and not self.problema_banda

    async def conveyor_get_status(self):
        if not {FWD, BWD} <= self.nodos.keys():
            raise RuntimeError("Banda sin verificar")
        fwd, bwd = await self.client.read_values([self.nodos[FWD], self.nodos[BWD]])
        if type(fwd) is not bool or type(bwd) is not bool:
            raise RuntimeError("Lectura de banda no válida")
        return {FWD: fwd, BWD: bwd, "motor_fisico": None}

    async def _salida(self, nombre, valor):
        if not (self.virtual and self.escritura and self.banda_escritura):
            raise PermissionError("Banda de solo lectura")
        nodo = self.nodos[nombre]
        await nodo.write_value(ua.Variant(valor, ua.VariantType.Boolean))
        if await nodo.read_value() is not valor:
            raise RuntimeError(f"{nombre} no confirmó el valor solicitado")

    async def conveyor_stop(self):
        async with self._io_lock:
            await self._salida(BWD, False)
            self.banda_propia = False

    async def _marcha(self, avance):
        async with self._io_lock:
            if not self.banda_escritura:
                raise PermissionError("Banda de solo lectura")
            if self._inhibir() or not libre(await self.leer()):
                raise RuntimeError("Marcha bloqueada por parada u orden pendiente")
            await self._salida(BWD, False)
            await self._salida(FWD, avance)
            s = await self.leer()
            if self._inhibir():
                return
            if not libre(s) or s[BWD] is not False or s[FWD] is not avance:
                raise RuntimeError("Interbloqueo de banda antes de habilitar")
            self.banda_propia = True
            try:
                await self._salida(BWD, True)
            except BaseException:
                await self._salida(BWD, False)
                raise

    async def conveyor_forward(self):
        await self._marcha(True)

    async def conveyor_backward(self):
        await self._marcha(False)
