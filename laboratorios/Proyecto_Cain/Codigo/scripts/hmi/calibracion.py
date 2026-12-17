from pathlib import Path
import numpy as np
import re
from PySide6.QtCore import Signal, Qt, QEvent
from PySide6.QtGui import QKeySequence
from PySide6.QtWidgets import QApplication
from PySide6.QtWidgets import (QWidget,QVBoxLayout,QHBoxLayout,QGridLayout,QLabel,QLineEdit,
    QPushButton,QFileDialog,QSplitter,QScrollArea,QComboBox)
from scripts.vision.plano import Plano
from scripts.lib.deteccion import ROOT
from .visor import Visor


def boton(texto,fn,primario=False):
    b=QPushButton(texto)
    b.setProperty("primario",primario)
    b.clicked.connect(lambda:fn())
    return b


def rotulo(texto):
    l=QLabel(texto)
    l.setWordWrap(True)
    return l


def lateral(panel):
    area=QScrollArea()
    area.setWidgetResizable(True)
    area.setMinimumWidth(320)
    area.setMaximumWidth(390)
    area.setWidget(panel)
    return area


def tabla_xy(texto):
    filas=[]
    for linea in texto.splitlines():
        if not linea.strip():
            continue
        linea=linea.strip(" \r\ufeff")
        if "\t" in linea or ";" in linea:
            partes=re.split(r"[\t;]",linea)
        elif linea.count(",")==1:
            partes=linea.split(",")
        else:
            partes=linea.split()
        filas.append([p.strip() for p in partes])
    if len(filas)==5 and [p.lower() for p in filas[0]] in (
            ["x","y"],["punto","x","y"],["punto","x · mm","y · mm"]):
        filas.pop(0)
    if len(filas)!=4:
        raise ValueError("Pega cuatro filas con X e Y en orden P1–P4.")
    for i,fila in enumerate(filas,1):
        if len(fila)==3 and fila[0].upper()==f"P{i}":
            fila.pop(0)
        if len(fila)!=2 or not all(re.fullmatch(r"[+-]?(?:\d+(?:[.,]\d*)?|[.,]\d+)(?:[eE][+-]?\d+)?",p)
                                   and np.isfinite(float(p.replace(",","."))) for p in fila):
            raise ValueError(f"Revisa P{i}. Se esperan dos valores numéricos X e Y.")
    return filas


class Calibracion(QWidget):
    cambio=Signal()
    mensaje=Signal(str)
    congelar=Signal()

    def __init__(self):
        super().__init__()
        self.img=self.plano=self.reemplazo=None
        self.puntos=[]
        self.zona=[]
        self.modo="puntos"
        self.fija=False
        layout=QHBoxLayout(self)
        izq=QVBoxLayout()
        layout.addLayout(izq,1)
        self.a=Visor("Inicia la cámara o abre una fotografía")
        self.b=Visor("La vista superior aparecerá al calcular")
        self.a.pulsado.connect(self.seleccion)
        self.b.pulsado.connect(self.seleccion)
        self.a.cursor.connect(self.consulta)
        self.b.cursor.connect(self.consulta)
        split=QSplitter(Qt.Horizontal)
        for nombre,visor in [("01   Imagen de referencia",self.a),("02   Plano rectificado",self.b)]:
            caja=QWidget()
            v=QVBoxLayout(caja)
            v.addWidget(QLabel(nombre))
            v.addWidget(visor,1)
            split.addWidget(caja)
        izq.addWidget(split,1)
        self.lectura=rotulo("Coordenadas · Workobject_5")
        self.fijado=rotulo("Selecciona cuatro esquinas consecutivas.")
        izq.addWidget(self.lectura)
        izq.addWidget(self.fijado)
        panel=QWidget()
        layout.addWidget(lateral(panel))
        v=QVBoxLayout(panel)
        v.addWidget(QLabel("<b>Marco de las medidas P1–P4</b>"))
        self.marco=QComboBox()
        self.marco.addItems(["Workobject_5","Base"])
        self.marco.currentIndexChanged.connect(lambda _:self.invalidar())
        v.addWidget(self.marco)
        v.addWidget(rotulo("Congela la cámara y marca las cuatro esquinas en orden perimetral. Usa P1–P4 para corregir un punto."))
        v.addWidget(boton("Congelar fotograma",self.congelar.emit))
        tabla=QGridLayout()
        self.campos=[]
        self.nombres=[]
        for j,n in enumerate(("Punto","X · mm","Y · mm")):
            tabla.addWidget(QLabel(n),0,j)
        for i in range(4):
            b=boton(f"P{i+1}",lambda i=i:self.editar(i))
            self.nombres.append(b)
            tabla.addWidget(b,i+1,0)
            fila=[]
            for j in range(2):
                campo=QLineEdit()
                campo.setPlaceholderText("—")
                campo.setMaximumWidth(103)
                campo.installEventFilter(self)
                campo.textEdited.connect(self.invalidar)
                tabla.addWidget(campo,i+1,j+1)
                fila.append(campo)
            self.campos.append(fila)
        v.addLayout(tabla)
        acciones=QHBoxLayout()
        acciones.addWidget(boton("Copiar tabla",self.copiar_tabla))
        acciones.addWidget(boton("Pegar tabla",self.pegar_tabla))
        v.addLayout(acciones)
        v.addWidget(boton("Calcular homografía",self.calcular,True))
        self.dimension=rotulo("Sin calibración")
        v.addWidget(self.dimension)
        v.addWidget(boton("Delimitar zona · 4 clics",self.delimitar))
        v.addWidget(boton("Usar toda el área",self.completa))
        v.addWidget(boton("Guardar JSON",self.guardar))
        v.addWidget(boton("Cargar JSON",self.cargar))
        v.addWidget(boton("Reiniciar referencias",self.reiniciar))
        v.addStretch()

    def eventFilter(self,obj,event):
        if event.type()==QEvent.Type.KeyPress:
            if event.matches(QKeySequence.StandardKey.Paste):
                texto=QApplication.clipboard().text()
                if "\t" in texto or len(texto.splitlines())>1:
                    self.pegar_tabla()
                    return True
            if event.matches(QKeySequence.StandardKey.Copy) and not obj.hasSelectedText():
                self.copiar_tabla()
                return True
        return super().eventFilter(obj,event)

    def copiar_tabla(self):
        texto="\n".join("\t".join(c.text().strip() for c in fila) for fila in self.campos)
        try:
            tabla_xy(texto)
        except ValueError as exc:
            return self.mensaje.emit(str(exc))
        QApplication.clipboard().setText(texto)
        self.mensaje.emit("P1–P4 copiados en dos columnas X e Y.")

    def pegar_tabla(self):
        try:
            filas=tabla_xy(QApplication.clipboard().text())
        except ValueError as exc:
            return self.mensaje.emit(str(exc))
        for campos,valores in zip(self.campos,filas):
            for campo,valor in zip(campos,valores):
                campo.setText(valor)
        self.invalidar()
        self.mensaje.emit(f"P1–P4 pegados en {self.marco.currentText()}. Revisa el marco y calcula la homografía.")

    def imagen(self,img,fija):
        self.img=img
        self.fija=fija
        if not fija:
            self.reemplazo=None
            self.modo="consulta"
            self.zona=[]
        if self.plano and img is not None and self.plano.tam!=img.shape[1::-1]:
            self.reiniciar()
            self.mensaje.emit("Resolución diferente. Repite la calibración.")
        if fija or self.isVisible():
            self.pintar()

    def pintar(self):
        self.a.mostrar(self.img,self.plano,self.puntos,self.zona)
        if self.plano and self.img is not None:
            self.b.mostrar(self.plano.superior(self.img),self.plano,self.puntos,self.zona,True)
        else:
            self.b.mostrar(None)

    def invalidar(self):
        self.plano=None
        self.dimension.setText("Sin calibración")
        self.modo="puntos"
        self.zona=[]
        self.fijado.setText("Completa los puntos y calcula de nuevo.")
        self.lectura.setText("Workobject_5 · sin conversión")
        self.cambio.emit()
        self.pintar()

    def reiniciar(self):
        self.puntos=[]
        self.reemplazo=None
        for fila in self.campos:
            for c in fila:
                c.clear()
        self.invalidar()

    def editar(self,i):
        if i>=len(self.puntos) or not self.fija:
            return self.mensaje.emit("Congela la imagen y selecciona primero los puntos.")
        self.reemplazo=i
        self.modo="puntos"
        self.fijado.setText(f"Marca la nueva posición de P{i+1}")

    def seleccion(self,xy):
        if not self.fija:
            return self.mensaje.emit("Congela el fotograma para seleccionar puntos")
        if self.modo=="zona":
            if self.plano.consultar(xy) is None:
                return self.mensaje.emit("Selecciona dentro del plano calibrado")
            self.zona.append(xy)
            if len(self.zona)==4:
                self.calcular()
            else:
                self.fijado.setText(f"Zona de recogida · {len(self.zona)} de 4")
                self.pintar()
        elif self.reemplazo is not None or len(self.puntos)<4:
            if self.reemplazo is None:
                self.puntos.append(xy)
            else:
                self.puntos[self.reemplazo]=xy
                self.reemplazo=None
            self.invalidar()
            self.fijado.setText(f"{len(self.puntos)} de 4 puntos · último clic ({xy[0]:.1f}, {xy[1]:.1f}) px")
        elif self.plano:
            self.consulta(xy,True)

    def consulta(self,xy,fijo=False):
        if self.plano is None:
            return
        mm=self.plano.consultar(xy) if xy is not None else None
        texto="Fuera del plano" if mm is None else f"Workobject_5    X  {mm[0]:.2f} mm     Y  {mm[1]:.2f} mm"
        (self.fijado if fijo else self.lectura).setText(("Consulta fija  ·  " if fijo else "")+texto)

    def delimitar(self):
        if self.plano and self.fija:
            self.modo="zona"
            self.zona=[]
            self.reemplazo=None
            self.fijado.setText("Marca 4 vértices en orden en cualquiera de las dos vistas")
            self.pintar()
        else:
            self.mensaje.emit("Primero congela y calcula la homografía")

    def completa(self):
        self.zona=[]
        self.calcular()

    def calcular(self):
        try:
            if not self.fija or len(self.puntos)!=4:
                raise ValueError("Faltan la imagen congelada o las cuatro esquinas")
            mm=[[float(c.text().replace(",",".")) for c in fila] for fila in self.campos]
            plano=Plano(self.img.shape[1::-1],self.puntos,mm,self.zona or None,self.marco.currentText())
            self.aplicar(plano)
        except (ValueError,ArithmeticError) as e:
            self.zona=[]
            self.modo="puntos"
            self.pintar()
            self.mensaje.emit(str(e))

    def aplicar(self,plano):
        self.marco.blockSignals(True)
        self.marco.setCurrentText(plano.marco)
        self.marco.blockSignals(False)
        self.plano=plano
        self.modo="consulta"
        self.reemplazo=None
        self.puntos=plano.px.tolist()
        self.zona=[]
        for fila,par in zip(self.campos,plano.medidas):
            for campo,valor in zip(fila,par):
                campo.setText(str(valor))
        lados=np.linalg.norm(plano.mm-np.roll(plano.mm,-1,axis=0),axis=1)
        self.dimension.setText("Extensión X × Y   %.1f × %.1f mm\nLados   " % tuple(plano.extension)
                               +" / ".join(f"{n:.1f}" for n in lados)+" mm")
        self.fijado.setText("Haz clic para fijar una consulta. Verifica con puntos independientes.")
        self.lectura.setText("Workobject_5 · mueve el cursor para consultar X e Y")
        self.cambio.emit()
        self.pintar()

    def guardar(self):
        if not self.plano:
            return self.mensaje.emit("Calcula primero la homografía")
        f,_=QFileDialog.getSaveFileName(self,"Guardar plano",str(ROOT/"config/plano.json"),"JSON (*.json)")
        if f:
            try:
                self.plano.guardar(Path(f))
                self.mensaje.emit("Plano guardado")
            except OSError as e:
                self.mensaje.emit(str(e))

    def cargar(self):
        f,_=QFileDialog.getOpenFileName(self,"Cargar plano",str(ROOT/"config"),"JSON (*.json)")
        if f:
            try:
                plano=Plano.cargar(Path(f))
                if self.img is not None and self.img.shape[1::-1]!=plano.tam:
                    raise ValueError("Resolución distinta de la calibrada")
                self.aplicar(plano)
                self.mensaje.emit("Verifica encuadre, zoom y puntos antes de operar")
            except Exception as e:
                self.mensaje.emit("No se pudo cargar el plano · "+str(e))
