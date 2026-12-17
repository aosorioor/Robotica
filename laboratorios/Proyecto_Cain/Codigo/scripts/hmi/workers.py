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
from scripts.communication.abb import OrdenSinActivar
from scripts.lib.registro import log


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


@dataclass(frozen=True)
class Rearme:
    numero: float
    vence: float


class Comunicacion(Worker):
    aviso=Signal(str)
    sin_activar=Signal(object,str)

    def __init__(self,abb,user,clave):
        super().__init__()
        self.abb=abb
        self.user=user
        self.clave=clave
        self.parada=Event()
        self.procesando=Event()
        self.banda_manual=Event()
        self.ultimo_estado=None
        self.ultima_lectura=None
        self.previa=None
        self.abb.publicar_banda=self.publicar
        self.hasta=0.0
        self.temporizador=None
        self.abb._inhibir=lambda: self.parada.is_set() or self.fin.is_set()

    def solicitar_paro(self):
        log.info("Banda · solicitud de paro")
        self.parada.set()

    def publicar(self,estado):
        ahora=monotonic()
        intervalo=ahora-self.ultima_lectura if self.ultima_lectura else 0
        self.ultima_lectura=ahora
        resumen={k:estado.get(k) for k in ("estado_irc5","HMI_Listo","HMI_Id","HMI_Fin",
                 "Ocupado","DIR_Conveyor","ENA_Conveyor","escritura","banda_auto")}
        if resumen!=self.ultimo_estado or intervalo>1.5 or self.banda_manual.is_set():
            log.info("OPC UA · intervalo %.3f s · %s",intervalo,resumen)
        self.ultimo_estado=resumen
        self.salida.append((ahora,estado))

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
            if self.temporizador and self.temporizador.done() and not self.parada.is_set():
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
        previa,self.previa=self.previa,None
        if self.parada.is_set():
            self.entrada.clear()
            if self.temporizador:
                await self.recoger_temporizador()
            elif self.abb.banda_escritura:
                await self.abb.conveyor_stop()
            self.parada.clear()
        elif self.entrada:
            orden=self.entrada.pop()
            if isinstance(orden,Rearme):
                try:
                    await self.abb.rearmar(orden.numero,orden.vence)
                except OrdenSinActivar as exc:
                    self.aviso.emit(str(exc))
                else:
                    self.aviso.emit("Rearme enviado · esperando cierre en RAPID")
            elif isinstance(orden,Deslizamiento):
                self.banda_manual.set()
                if (self.temporizador or orden.sentido not in ("avance","retroceso")
                        or not .1<=orden.segundos<=30):
                    raise ValueError("Deslizamiento no válido")
                if orden.sentido=="avance":
                    await self.abb.conveyor_forward()
                else:
                    await self.abb.conveyor_backward()
                if self.parada.is_set() or self.fin.is_set():
                    if self.abb.banda_propia:
                        await self.abb.conveyor_stop()
                    return
                self.hasta=monotonic()+orden.segundos
                self.temporizador=asyncio.create_task(self.finalizar_deslizamiento())
            else:
                try:
                    await self.abb.enviar(orden,self.publicar,previa)
                except OrdenSinActivar as exc:
                    self.sin_activar.emit(orden,str(exc))
                else:
                    self.aviso.emit(f"Orden {orden.numero} · escritura de HMI_Id aceptada, esperando RAPID")

    def procesar(self):
        try:
            asyncio.run(self.sesion())
        except Exception as exc:
            log.exception("Fallo OPC UA · supervisor=%s · último estado=%s",
                          self.abb.causa_desconexion,self.ultimo_estado)
            if self.abb.causa_desconexion:
                raise ConnectionError(self.abb.causa_desconexion) from exc
            raise

    async def supervisar_banda(self,estado):
        if not self.abb.banda_escritura or not estado.get("ENA_Conveyor"):
            return estado
        if (not estado.get("bloqueo_irc5") and estado.get("Ocupado") is False
                and estado.get("HMI_Id")==estado.get("HMI_Fin")):
            return estado
        # Una lectura iniciada antes del paro puede llegar mientras termina el temporizador.
        self.procesando.set()
        self.parada.set()
        detalle=(f"Paro de banda · {estado.get('estado_irc5','Virtual')} · "
                 f"Ocupado={estado.get('Ocupado')} · Id={estado.get('HMI_Id')} · Fin={estado.get('HMI_Fin')}")
        log.warning("%s",detalle)
        self.aviso.emit(detalle)
        await self.atender_mandos()
        nuevo=await asyncio.wait_for(self.abb.leer(),4)
        if nuevo.get("ENA_Conveyor") is not False:
            raise RuntimeError("No se confirmó ENA=0. Verifica la banda en el controlador.")
        self.aviso.emit("Salida de banda deshabilitada · conexión conservada")
        return nuevo

    async def sesion(self):
        try:
            await asyncio.wait_for(self.abb.abrir(self.user,self.clave),20)
            log.info("OPC UA · sesión abierta en %s",self.abb.raiz)
            self.clave=None
            if self.abb.avisos:
                self.aviso.emit(" · ".join(self.abb.avisos))
            for nombre,nodeid in self.abb.banda_ids.items():
                self.aviso.emit(f"{nombre} · {nodeid}")
            while not self.fin.is_set():
                await self.atender_mandos()
                inicio_consulta=monotonic()
                try:
                    estado=await asyncio.wait_for(self.abb.leer(resumen=True),4)
                except TimeoutError as exc:
                    raise TimeoutError("Lectura OPC UA sin respuesta en 4 s") from exc
                estado=await self.supervisar_banda(estado)
                estado["_inicio_consulta"]=inicio_consulta
                self.publicar(estado)
                self.previa=(self.ultima_lectura,estado)
                self.procesando.clear()
                if not self.temporizador and not self.parada.is_set():
                    self.banda_manual.clear()
                for _ in range(6):
                    if self.fin.is_set() or self.parada.is_set() or self.entrada:
                        break
                    await asyncio.sleep(.025)
        finally:
            log.info("Cerrando OPC UA · cierre solicitado=%s · banda propia=%s · paro solicitado=%s · último estado=%s",
                     self.fin.is_set(),self.abb.banda_propia,self.parada.is_set(),self.ultimo_estado)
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
