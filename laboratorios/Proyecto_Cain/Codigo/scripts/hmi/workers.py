"""Buzones de capacidad uno. La GUI consume la muestra más reciente por temporizador."""
import asyncio
from collections import deque
from dataclasses import dataclass
from threading import Event
from time import monotonic
from PySide6.QtCore import QThread, Signal
from scripts.main.yolo_camara_en_vivo import read_camera
from scripts.lib.deteccion import cargar_modelo
from scripts.vision.proceso import analizar
from scripts.communication.conveyor import AccesoBandaDenegado


class Worker(QThread):
    error=Signal(str)

    def __init__(self):
        super().__init__()
        self.fin=Event()
        self.salida=deque(maxlen=1)
        self.entrada=deque(maxlen=1)

    def cerrar(self):
        self.fin.set()

    def run(self):
        try:
            self.procesar()
        except Exception as e:
            self.error.emit(str(e) or type(e).__name__)


class Camara(Worker):
    def __init__(self,fuente):
        super().__init__()
        self.fuente=fuente

    def procesar(self):
        read_camera(self.fuente,self.salida,self.fin)


class Vision(Worker):
    def procesar(self):
        modelo=None
        while not self.fin.wait(.01):
            if not self.entrada:
                continue
            if modelo is None:
                modelo=cargar_modelo()
            if not self.entrada:
                continue
            version,t,img,plano,conf=self.entrada.pop()
            self.salida.append((version,t,*analizar(modelo,img,plano,conf)))


@dataclass(frozen=True)
class Deslizamiento:
    sentido: str
    segundos: float


class Comunicacion(Worker):
    aviso=Signal(str)

    def __init__(self,abb,user,clave):
        super().__init__()
        self.abb=abb
        self.user=user
        self.clave=clave
        self.parada=Event()
        self.procesando=Event()
        self.hasta=0.0
        self.temporizador=None
        self.abb._inhibir=lambda: self.parada.is_set() or self.fin.is_set()

    def solicitar_paro(self):
        self.parada.set()

    def ocupado(self):
        return bool(self.entrada) or self.procesando.is_set() or self.parada.is_set() or bool(self.hasta)

    async def finalizar_deslizamiento(self):
        # El plazo corre en paralelo con las lecturas OPC UA y la interfaz.
        while not self.parada.is_set() and not self.fin.is_set():
            restante=self.hasta-monotonic()
            if restante<=0:
                break
            await asyncio.sleep(min(restante,.02))
        await asyncio.wait_for(self.abb.conveyor_stop(),4)
        self.aviso.emit("Banda manual · salida deshabilitada")

    async def recoger_temporizador(self):
        tarea,self.temporizador=self.temporizador,None
        try:
            await tarea
        finally:
            self.hasta=0.0

    async def atender_mandos(self):
        try:
            if self.temporizador and self.temporizador.done():
                await self.recoger_temporizador()
            if self.entrada or self.parada.is_set():
                self.procesando.set()
                await asyncio.wait_for(self.procesar_solicitud(),5)
        except AccesoBandaDenegado as exc:
            # Rechazo de una operación, no necesariamente pérdida de la sesión.
            self.entrada.clear()
            self.parada.clear()
            self.abb.banda_escritura=False
            self.abb.escritura=False
            mensaje=f"{exc} · solo lectura. Paro físico sin confirmar. Verifica la banda en el controlador."
            self.abb.problema_banda=mensaje
            self.abb.avisos.append(mensaje)
            self.aviso.emit(mensaje)

    async def procesar_solicitud(self):
        if self.parada.is_set():
            self.entrada.clear()
            if self.temporizador:
                await self.recoger_temporizador()
            elif self.abb.banda_escritura:
                await self.abb.conveyor_stop()
            self.parada.clear()
        elif self.entrada:
            orden=self.entrada.pop()
            if isinstance(orden,Deslizamiento):
                if (self.temporizador or orden.sentido not in ("avance","retroceso")
                        or not .1<=orden.segundos<=30):
                    raise ValueError("Deslizamiento no válido")
                if orden.sentido=="avance":
                    await self.abb.conveyor_forward()
                else:
                    await self.abb.conveyor_backward()
                self.hasta=monotonic()+orden.segundos
                self.temporizador=asyncio.create_task(self.finalizar_deslizamiento())
            elif orden=="preparar_di":
                try:
                    await self.abb.preparar_pieza_virtual()
                    self.aviso.emit("DI_01 en alto · comprueba HMI_Listo")
                except Exception as exc:
                    self.aviso.emit(f"DI_01 · {exc}")
            else:
                await self.abb.enviar(orden)

    def procesar(self):
        try:
            asyncio.run(self.sesion())
        except Exception as exc:
            if self.abb.causa_desconexion:
                raise ConnectionError(self.abb.causa_desconexion) from exc
            raise

    async def sesion(self):
        try:
            await asyncio.wait_for(self.abb.abrir(self.user,self.clave),20)
            self.clave=None
            if self.abb.avisos:
                self.aviso.emit(" · ".join(self.abb.avisos))
            for nombre,nodeid in self.abb.banda_ids.items():
                self.aviso.emit(f"{nombre} · {nodeid}")
            while not self.fin.is_set():
                await self.atender_mandos()
                try:
                    estado=await asyncio.wait_for(self.abb.leer(),4)
                except TimeoutError as exc:
                    raise TimeoutError("Lectura OPC UA sin respuesta en 4 s") from exc
                if self.abb.banda_escritura and estado.get("ENA_Conveyor") and (estado.get("Ocupado") is not False
                        or estado.get("HMI_Id")!=estado.get("HMI_Fin")):
                    self.parada.set()
                    raise RuntimeError("Robot ocupado con banda habilitada")
                self.salida.append((monotonic(),estado))
                self.procesando.clear()
                for _ in range(6):
                    if self.fin.is_set() or self.parada.is_set() or self.entrada:
                        break
                    await asyncio.sleep(.025)
        finally:
            self.clave=None
            self.fin.set()
            try:
                if self.temporizador:
                    await self.recoger_temporizador()
                elif self.abb.banda_escritura and (self.abb.banda_propia or self.parada.is_set()):
                    await asyncio.wait_for(self.abb.conveyor_stop(),4)
            except Exception as exc:
                self.error.emit(f"Paro sin confirmar, revisar controlador · {exc}")
            finally:
                await self.abb.cerrar()
