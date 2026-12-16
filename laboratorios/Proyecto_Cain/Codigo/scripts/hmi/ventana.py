from datetime import datetime
from time import monotonic
import json
from pathlib import Path

from PySide6.QtCore import QTimer, QSettings, QUrl
from PySide6.QtWidgets import (QMainWindow,QWidget,QVBoxLayout,QHBoxLayout,QLabel,QTabWidget,
    QLineEdit,QFileDialog,QInputDialog,QMessageBox)
from scripts.lib.deteccion import ROOT
from scripts.lib.camara import capturar
from scripts.communication.abb import ABB
from scripts.control.ciclo import Ciclo, libre, disponible
from scripts.vision.proceso import NOMBRES
from .calibracion import Calibracion,boton
from .operacion import Operacion
from .workers import Camara,Vision,Comunicacion,Deslizamiento


class Ventana(QMainWindow):
    def __init__(self, preferencias=ROOT/"config/hmi.local.ini"):
        super().__init__()
        self.setWindowTitle("CAIN   /   Visión y clasificación de PVC")
        self.resize(1340,860)
        self.cfg=json.loads((ROOT/"config/hmi.json").read_text(encoding="utf8"))
        self.ciclo=Ciclo(self.cfg["estabilizacion_s"])
        self.camara=self.opc=None
        self.vision=Vision()
        self.actual=None
        self.estado={}
        self.t_opc=self.t_frame=self.t_resultado=0
        self.opc_demora=False
        self.version=0
        self.corte_video=False
        self.sin_video=False
        self.fija=False
        self.ultimo_estado=""
        cont=QWidget()
        self.setCentralWidget(cont)
        v=QVBoxLayout(cont)
        barra=QHBoxLayout()
        marca=QLabel("CAIN   /   PVC")
        marca.setObjectName("marca")
        self.preferencias=QSettings(str(preferencias),QSettings.IniFormat)
        self.fuente=QLineEdit(self.preferencias.value("camara","0",type=str))
        self.fuente.setMinimumWidth(85)
        self.fuente.setPlaceholderText("Índice USB o URL de video")
        self.abrir=boton("Abrir imagen",self.foto)
        self.video=boton("Iniciar cámara",self.cambiar_camara)
        self.yolo=boton("Activar YOLO",self.alternar,True)
        self.yolo.setCheckable(True)
        for w in (marca,self.fuente,self.video,self.abrir,self.yolo):
            barra.addWidget(w)
        v.addLayout(barra)
        self.aviso_video=QLabel()
        self.aviso_video.setStyleSheet("background:#653915;color:#fff0cb;padding:7px;font-weight:bold")
        self.aviso_video.hide()
        v.addWidget(self.aviso_video)
        self.tabs=QTabWidget()
        self.cal=Calibracion()
        self.op=Operacion(self)
        self.tabs.addTab(self.cal,"Calibración")
        self.tabs.addTab(self.op,"Ejecución")
        self.tabs.currentChanged.connect(lambda i:self.cal.pintar() if i==0 else None)
        v.addWidget(self.tabs)
        self.cal.cambio.connect(self.nuevo_plano)
        self.cal.mensaje.connect(self.log)
        self.cal.congelar.connect(self.congelar)
        self.vision.error.connect(self.error_vision)
        self.vision.start()
        self.timer=QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.timer.start(40)
        self.setStyleSheet(Path(__file__).with_name("estilo.qss").read_text(encoding="utf8"))
        self.log("Sin conexión automática · abre una imagen o inicia la cámara")
        self.refrescar()

    def log(self,texto):
        self.op.log.appendPlainText(datetime.now().strftime("%H:%M:%S")+"  "+texto)
        self.statusBar().showMessage(texto)

    def nuevo_plano(self):
        if not self.sin_video:
            self.corte_video=False
        self.invalidar()

    def invalidar(self):
        self.version+=1
        self.vision.entrada.clear()
        self.vision.salida.clear()
        self.op.listar([])
        self.t_resultado=0
        self.op.metricas.setText("— FPS   /   — ms")
        if self.ciclo.activo:
            self.parar()
        self.op.visor.mostrar(self.actual,self.cal.plano)
        if self.actual is not None and self.yolo.isChecked():
            self.encolar()

    def encolar(self):
        self.vision.entrada.append((self.version,self.t_frame,self.actual,self.cal.plano,self.op.conf.value()))

    def error_vision(self,texto):
        self.yolo.setChecked(False)
        self.alternar()
        self.log("Visión · "+texto)

    def alternar(self):
        if self.yolo.isChecked():
            if self.vision.isFinished():
                self.vision.start()
            self.tabs.setCurrentWidget(self.op)
            self.yolo.setText("Desactivar YOLO")
            self.log("YOLO activo · esperando resultado")
        else:
            self.yolo.setText("Activar YOLO")
        self.invalidar()

    def foto(self):
        f,_=QFileDialog.getOpenFileName(self,"Imagen de referencia",str(ROOT/"ejemplos_vision/originales"),
                                        "Imágenes (*.jpg *.jpeg *.png *.bmp)")
        if f:
            try:
                self.referencia(capturar(f))
            except Exception as e:
                self.log(str(e))

    def referencia(self,img):
        self.sin_video=False
        if not self.cal.plano and self.cal.puntos:
            self.cal.reiniciar()
        if self.cal.img is not None and self.cal.img.shape!=img.shape:
            self.cal.reiniciar()
        self.actual=img
        self.t_frame=monotonic()
        self.fija=True
        self.cal.imagen(img,True)
        self.nuevo_plano()
        self.log("Referencia estática · ciclo deshabilitado")

    def congelar(self):
        if self.camara and self.actual is not None and monotonic()-self.t_frame<1:
            self.camara.cerrar()
            self.referencia(self.actual)
        else:
            self.log("Espera un fotograma nuevo de la cámara")

    def recordar_camara(self,fuente):
        # Conservar el servidor y la ruta sin credenciales ni tokens de consulta.
        if not fuente.isdecimal():
            url=QUrl(fuente)
            if not url.isValid() or not url.host():
                return
            limpia=QUrl()
            limpia.setScheme(url.scheme())
            limpia.setHost(url.host())
            limpia.setPort(url.port())
            limpia.setPath(url.path(QUrl.FullyEncoded),QUrl.TolerantMode)
            fuente=limpia.toString(QUrl.FullyEncoded)
        self.preferencias.setValue("camara",fuente)
        self.preferencias.sync()
        if self.preferencias.status()!=QSettings.NoError:
            self.log("No se pudo guardar la dirección de la cámara")

    def cambiar_camara(self):
        if self.camara:
            self.camara.cerrar()
            self.limpiar()
            return
        fuente=self.fuente.text().strip()
        if not (fuente.isdecimal() or fuente.lower().startswith(("http://","https://","rtsp://"))):
            return self.log("Introduce un índice USB o una URL de video")
        if not self.cal.plano:
            self.cal.reiniciar()
        self.limpiar()
        self.camara=Camara(fuente)
        self.camara.error.connect(self.log)
        self.camara.start()
        self.log("Abriendo cámara")

    def limpiar(self):
        self.sin_video=False
        self.fija=False
        self.actual=None
        self.cal.imagen(None,False)
        self.nuevo_plano()

    def retener_frame(self):
        # Mantener la vista anterior mientras YOLO termina el último cuadro.
        self.sin_video=self.corte_video=True
        if self.ciclo.activo:
            self.parar()
        self.cal.pintar()
        if self.yolo.isChecked():
            self.encolar()
        self.log("Video interrumpido · último fotograma en consulta · ciclo detenido")

    def enlace(self):
        if self.opc:
            self.parar()
            self.opc.cerrar()
            self.estado={}
            self.log("Desconectando")
            return
        perfil=self.op.perfil.currentIndex()
        if perfil==2 and QMessageBox.question(self,"CAIN FÍSICO · IRC5_CAIN_EJEMPLO",
                "¿Habilitar mandos reales para esta sesión? Verifica el módulo, TCP, plano y zona de trabajo. "
                "La conexión por sí sola no mueve el equipo.",QMessageBox.Yes|QMessageBox.No,QMessageBox.No)!=QMessageBox.Yes:
            return
        abb=ABB(self.cfg,perfil==0,operar_fisico=perfil==2)
        if not abb.cfg["controlador"] or not abb.url:
            return self.log("Completa el perfil físico en config/hmi.json")
        user,ok=QInputDialog.getText(self,"Acceso OPC UA","Usuario",text="Default User")
        if not ok:
            return
        clave,ok=QInputDialog.getText(self,"Acceso OPC UA","Contraseña",QLineEdit.Password)
        if not ok:
            return
        self.opc=Comunicacion(abb,user,clave)
        self.opc.aviso.connect(self.log)
        self.opc.error.connect(self.error_opc)
        self.opc.start()
        self.log("Conectando al gateway")

    def error_opc(self,texto):
        self.opc_demora=False
        self.estado={}
        self.ciclo.fallo()
        self.log("OPC UA · "+texto)

    def permite_preparar(self):
        return bool(self.permite_marcha() and self.estado.get("escritura")
                    and self.op.perfil.currentIndex()==0 and self.estado.get("ENA_Conveyor") is False
                    and self.estado.get("HMI_Listo") is False)

    def preparar_pieza(self):
        if self.permite_preparar():
            self.opc.entrada.append("preparar_di")

    def listo(self,lote=False):
        return (self.permite_marcha() and (disponible(self.estado) or (lote and self.permite_preparar()))
                and self.estado.get("ENA_Conveyor") is False
                and not self.sin_video and self.estado.get("escritura")
                and (self.op.perfil.currentIndex()==0 or (self.op.perfil.currentIndex()==2 and not lote))
                and not self.estado.get("Ocupado") and self.estado.get("HMI_Id")==self.estado.get("HMI_Fin")
                and self.camara and not self.fija and self.actual is not None and self.cal.plano
                and self.yolo.isChecked()
                and monotonic()-self.t_resultado<2 and monotonic()-self.t_frame<1)

    def iniciar(self,lote=False):
        if not self.listo(lote):
            return self.log("Requiere cámara, YOLO, plano calibrado y controlador disponible")
        accion="¿Recoger todas las piezas válidas en secuencia y preparar DI_01 automáticamente?" if lote else "¿Recoger una pieza?"
        titulo="CAIN FÍSICO · movimiento real" if self.op.perfil.currentIndex()==2 else "CAIN Virtual"
        if QMessageBox.question(self,titulo,accion+" Confirma que la banda está inmóvil y la zona está libre.",QMessageBox.Yes|QMessageBox.No,QMessageBox.No)==QMessageBox.Yes and self.listo(lote):
            self.corte_video=False
            self.ciclo.iniciar(monotonic(),individual=True,lote=lote)

    def permite_marcha(self):
        return bool(self.opc and not self.opc.fin.is_set() and not self.opc.ocupado()
                    and self.estado.get("banda_auto") and monotonic()-self.t_opc<1.5
                    and libre(self.estado) and not self.ciclo.activo and not self.ciclo.pendiente)

    def mover_banda(self):
        if not self.permite_marcha():
            return self.log("Marcha no disponible. Revisa las señales y la orden RAPID.")
        sentido=self.op.sentido.currentData()
        segundos=self.op.duracion.value()
        if self.op.perfil.currentIndex()==2:
            if QMessageBox.question(self,"CAIN FÍSICO · banda real",
                    f"¿Solicitar {sentido} por {segundos:.2f} s? Si se pierde la conexión, el paro remoto puede fallar.",
                    QMessageBox.Yes|QMessageBox.No,QMessageBox.No)!=QMessageBox.Yes or not self.permite_marcha():
                return
        self.preferencias.setValue("banda/segundos",segundos)
        self.opc.entrada.append(Deslizamiento(sentido,segundos))
        self.log(f"Banda manual · {sentido} durante {segundos:.2f} s")

    def parar_banda(self):
        if self.opc and self.estado.get("banda_auto"):
            self.opc.solicitar_paro()

    def pausar(self):
        if self.ciclo.pausa and self.opc and self.opc.ocupado():
            return self.log("Espera a que termine el envío anterior")
        self.ciclo.pausar(monotonic())
        self.log("Pausa entre órdenes" if self.ciclo.pausa else "Ciclo reanudado")

    def parar(self):
        self.ciclo.detener()
        self.log("Envíos detenidos · verifica cualquier orden en curso en RAPID")

    def revisar_telemetria(self,ahora):
        if not self.opc or self.opc.fin.is_set():
            self.opc_demora=False
            return
        if self.estado and ahora-self.t_opc<=1.5:
            if self.opc_demora:
                self.log("OPC UA · lectura recuperada")
            self.opc_demora=False
            return
        if not self.estado and not self.opc_demora:
            return
        edad=ahora-self.t_opc
        maniobra=(self.ciclo.activo or self.ciclo.pendiente or self.opc.ocupado()
                  or self.estado.get("ENA_Conveyor") is True or self.estado.get("Ocupado")
                  or self.estado.get("HMI_Id")!=self.estado.get("HMI_Fin"))
        if maniobra or edad>4.5:
            self.error_opc(f"Telemetría vencida · {edad:.2f} s sin lectura")
            self.opc.cerrar()
        else:
            if not self.opc_demora:
                self.log("OPC UA · lectura demorada, mandos bloqueados")
            self.opc_demora=True
            self.estado={}

    def tick(self):
        ahora=monotonic()
        if self.camara:
            cam=self.camara
            if cam.isFinished():
                self.camara=None
                if not self.fija:
                    self.limpiar()
            elif not cam.fin.is_set():
                if cam.salida:
                    t,img=cam.salida.pop()
                    if ahora-t<1:
                        if self.actual is None:
                            self.recordar_camara(cam.fuente)
                        if self.actual is not None and img.shape!=self.actual.shape:
                            self.limpiar()
                        self.t_frame,self.actual=t,img
                        self.cal.imagen(img,False)
                        if self.sin_video:
                            self.sin_video=False
                            self.invalidar()
                            self.log("Video recuperado · comprueba el plano antes de reiniciar")
                            # invalidar ya solicitó una inferencia del fotograma nuevo.
                        elif self.yolo.isChecked():
                            self.encolar()
                        else:
                            self.op.visor.mostrar(img,self.cal.plano)
                if not self.sin_video and self.actual is not None and ahora-self.t_frame>1:
                    self.retener_frame()
        if self.opc:
            if self.opc.isFinished():
                self.opc_demora=False
                self.estado={}
                self.opc=None
                if self.ciclo.pendiente or self.ciclo.activo:
                    self.ciclo.fallo()
                    self.log("Desconexión · comprobar orden pendiente")
            elif self.opc.salida and not self.opc.fin.is_set():
                self.t_opc,self.estado=self.opc.salida.pop()
            self.revisar_telemetria(monotonic())
        try:
            self.ciclo.actualizar(self.estado,ahora)
            if self.vision.salida:
                version,t,vista,piezas,ms,total=self.vision.salida.pop()
                vigente=t==self.t_frame if self.sin_video else self.fija or ahora-t<2
                if version==self.version and vigente:
                    if not self.t_resultado:
                        self.log(f"YOLO · {len(piezas)} detecciones en el primer fotograma")
                    fps=1/max(.001,ahora-self.t_resultado) if self.t_resultado and not self.fija else 0
                    self.t_resultado=ahora
                    self.op.visor.mostrar(vista,self.cal.plano)
                    self.op.listar(piezas)
                    self.op.metricas.setText((f"{fps:.1f} FPS" if fps else "Imagen")+f"   ·   YOLO {ms:.0f} ms   ·   Total {total:.0f} ms")
                    if self.ciclo.activo and self.opc and self.estado and not self.fija and not self.sin_video:
                        orden=self.ciclo.observar(piezas,t,self.estado,ahora)
                        if orden=="preparar_di":
                            self.opc.entrada.append(orden)
                            self.log("Lote · preparando DI_01 virtual")
                        elif orden:
                            self.opc.entrada.append(orden)
                            self.log(f"Orden {orden.numero} solicitada · {NOMBRES[orden.clase]}")
            if not self.sin_video and not self.fija and self.yolo.isChecked() and self.actual is not None and ahora-self.t_resultado>2:
                if self.ciclo.activo:
                    self.parar()
                if self.t_resultado:
                    self.log("Visión sin actualizar")
                    self.op.listar([])
                    self.t_resultado=0
                self.op.metricas.setText("Esperando YOLO…")
                self.op.visor.mostrar(self.actual,self.cal.plano)
        except (TimeoutError,RuntimeError) as e:
            if self.estado.get("ENA_Conveyor") is True:
                self.parar_banda()
            self.log(str(e))
        self.refrescar()

    def guia_ciclo(self):
        c=self.ciclo
        if c.pendiente:
            return "Orden en curso. Comprueba su finalización en RAPID."
        s=self.estado
        if ("HMI_Id" in s and "HMI_Fin" in s and s["HMI_Id"]!=s["HMI_Fin"]
                and s.get("Ocupado") is False):
            return "Orden sin confirmar. Revisa el puntero RAPID y los mensajes del controlador antes de reiniciar."
        if self.sin_video:
            return "Datos congelados. Envíos bloqueados hasta recuperar y verificar la imagen."
        if c.pausa:
            return "Ciclo pausado."
        if c.estado=="Esperando RAPID":
            return "Banda deshabilitada. Esperando DI_01 y HMI_Listo para recoger."
        if c.lote and c.activo:
            return "Recogida en serie · usando imágenes nuevas con la banda inmóvil."
        if c.estado=="Localización":
            return "Esperando un agarre válido dentro de la zona."
        if c.activo:
            return ""
        if self.corte_video and not self.t_resultado:
            return "Video recuperado. Comprueba el encuadre. Esperando una detección nueva."
        if s.get("ENA_Conveyor") is True:
            return "Espera a que termine el desplazamiento o pulsa Parar banda."
        if not self.cal.plano:
            return "Calcula o carga la calibración de Workobject_5."
        if self.permite_preparar():
            return "Con main en espera, pulsa Preparar pieza para cambiar DI_01 de 0 a 1."
        if not disponible(s):
            return "Para recoger se requieren DI_01 y HMI_Listo activos y robot libre."
        if self.listo():
            return "Confirma que la banda está inmóvil antes de recoger una pieza."
        return ""

    def refrescar(self):
        o=self.op
        s=self.estado
        c=self.ciclo
        vivo=self.camara is not None
        bloqueado=c.activo or c.pendiente is not None
        self.tabs.setTabEnabled(0,not bloqueado)
        self.abrir.setEnabled(not vivo and not bloqueado)
        self.video.setText("Detener cámara" if vivo else "Iniciar cámara")
        self.fuente.setEnabled(not vivo)
        o.perfil.setEnabled(not self.opc)
        o.enlace.setText("Desconectar" if self.opc else "Conectar OPC UA")
        o.conf.setEnabled(not bloqueado)
        o.preparar.setEnabled(self.permite_preparar())
        o.preparar.setText("Pieza preparada · DI_01" if disponible(s) else "Preparar pieza · DI_01")
        o.guia.setText(self.guia_ciclo())
        o.inicio.setEnabled(not bloqueado and bool(self.listo()))
        o.todas.setEnabled(not bloqueado and bool(self.listo(lote=True)))
        o.preparar.setVisible(o.perfil.currentIndex()==0)
        o.todas.setVisible(o.perfil.currentIndex()==0)
        o.inicio.setToolTip("Requiere permiso de operación, banda deshabilitada, cámara, YOLO y plano calibrado")
        o.pausa.setEnabled(c.activo)
        o.pausa.setText("Reanudar" if c.pausa else "Pausa")
        libre_mando=not bloqueado and not (self.opc and self.opc.ocupado())
        o.parada.setEnabled(bool(c.activo or c.pendiente))
        o.duracion.setEnabled(libre_mando)
        o.sentido.setEnabled(libre_mando)
        o.deslizar.setEnabled(self.permite_marcha())
        hasta=self.opc.hasta if self.opc else 0
        o.deslizar.setText(f"Tiempo restante · {max(0,hasta-monotonic()):.2f} s" if hasta else "Deslizar banda")
        o.paro_banda.setEnabled(bool(s.get("banda_auto") and (not bloqueado or s.get("ENA_Conveyor") is True)))
        modo="Virtual HMI" if o.perfil.currentIndex()==0 else "FÍSICO · operación"
        o.estado("OPC UA",(modo if s.get("escritura") else "Solo lectura") if s else
                 ("Lectura demorada · mandos bloqueados" if self.opc_demora else
                  "En conexión" if self.opc else "Desconectado"),bool(s))
        aviso=s.get("diagnostico","")
        o.estados["Diagnóstico"].setVisible(bool(aviso))
        if aviso:
            o.estado("Diagnóstico",aviso,False)
        o.estados["RAPID"].setVisible(bool(s))
        if s:
            o.estado("RAPID",f"HMI_Listo = {s.get('HMI_Listo','—')} · HMI_Id = {s.get('HMI_Id','—')} · HMI_Fin = {s.get('HMI_Fin','—')}")
        o.estado("Robot",("Ocupado" if s["Ocupado"] else "Ocupado = FALSE") if "Ocupado" in s else "Sin dato")
        o.estado("Cámara","Referencia" if self.fija else ("En vivo" if self.actual is not None else
                 ("Esperando video" if vivo else "Detenida")),self.actual is not None)
        o.referencia.setText(("Referencia estática   /   " if self.fija else "")+
                             ("Workobject_5   ·   XY del agarre en mm" if self.cal.plano else "Sin calibración   ·   solo píxeles"))
        self.aviso_video.setVisible(self.sin_video)
        if self.sin_video:
            self.aviso_video.setText(f"SIN VIDEO   ·   Último fotograma hace {monotonic()-self.t_frame:.1f} s   ·   Reconectando   ·   Solo consulta")
            o.estado("Cámara","Imagen congelada",False)
            o.metricas.setText("0 FPS   ·   Sin video")
            o.referencia.setText("Última imagen disponible · detecciones históricas")
        if "ENA_Conveyor" in s and "DIR_Conveyor" in s:
            direccion,habilitada=s["DIR_Conveyor"],s["ENA_Conveyor"]
            texto=("Avance solicitado" if direccion else "Retroceso solicitado") if habilitada else "Salida deshabilitada"
            o.estado("Banda",texto, True if habilitada else None)
            etiquetas=("FWD","BWD") if o.perfil.currentIndex()==0 else ("DIR","ENA")
            o.info_banda.setText(f"{etiquetas[0]} = {direccion}   ·   {etiquetas[1]} = {habilitada}\nMotor físico sin realimentación"
                                 + ("\n"+s["problema_banda"] if s.get("problema_banda") else ""))
            o.info_banda.setToolTip("\n".join(s["banda_ids"].values()))
        else:
            o.estado("Banda","Sin control disponible")
            o.info_banda.setText(s.get("problema_banda") or "Sin lectura de salidas")
            o.info_banda.setToolTip("")
        o.estado("Gripper","Sin retorno de posición")
        pinza=s.get("pinza","DO_01" if o.perfil.currentIndex()==0 else "DO_05")
        o.estado("Señales",f"DI_01 = {s.get('DI_01','—')}   {pinza} = {s.get(pinza,'—')}")
        o.estado("Ciclo",c.estado,c.activo and not c.pausa)
        o.total.setText("Fin RAPID   ·   "+"     ".join(f"{n}  {c.contadores[i]}" for i,n in enumerate(NOMBRES)))
        if c.estado!=self.ultimo_estado:
            self.ultimo_estado=c.estado
            o.log.appendPlainText("Ciclo · "+c.estado)

    def closeEvent(self,event):
        self.timer.stop()
        self.ciclo.detener()
        workers=[w for w in (self.vision,self.camara,self.opc) if w]
        for w in workers:
            w.cerrar()
        if any(w.isRunning() for w in workers):
            event.ignore()
            self.setEnabled(False)
            self.statusBar().showMessage("Liberando cámara y conexiones…")
            QTimer.singleShot(100,self.close)
        else:
            event.accept()
