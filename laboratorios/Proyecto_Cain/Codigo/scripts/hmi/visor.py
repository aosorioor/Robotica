from PySide6.QtCore import Qt, Signal, QRectF, QPointF
from PySide6.QtGui import QImage, QPainter, QColor, QPen, QPolygonF
from PySide6.QtWidgets import QWidget, QSizePolicy
import numpy as np
from scripts.lib.transformaciones import proyectar


class Visor(QWidget):
    pulsado=Signal(object)
    cursor=Signal(object)

    def __init__(self,texto):
        super().__init__()
        self.texto=texto
        self.img=None
        self.puntos=[]
        self.plano=None
        self.zona=[]
        self.superior=False
        self.setMouseTracking(True)
        self.setMinimumSize(150,120)
        self.setSizePolicy(QSizePolicy.Expanding,QSizePolicy.Expanding)

    def mostrar(self,img,plano=None,puntos=(),zona=(),superior=False):
        self.img=img
        self.plano=plano
        self.puntos=puntos
        self.zona=zona
        self.superior=superior
        self.update()

    def area(self):
        h,w=self.img.shape[:2]
        s=min((self.width()-24)/w,(self.height()-24)/h)
        return QRectF((self.width()-s*w)/2,(self.height()-s*h)/2,w*s,h*s)

    def original(self,pos):
        if self.img is None or not self.area().contains(pos):
            return
        r=self.area()
        h,w=self.img.shape[:2]
        xy=np.array([(pos.x()-r.left())*w/r.width()-.5,(pos.y()-r.top())*h/r.height()-.5])
        xy=np.clip(xy,0,[w-1,h-1])
        if self.superior:
            xy=proyectar(np.linalg.inv(self.plano.rect),[xy])[0]
        return xy.tolist()

    def mousePressEvent(self,event):
        xy=self.original(event.position())
        if xy is not None and event.button()==Qt.LeftButton:
            self.pulsado.emit(xy)

    def mouseMoveEvent(self,event):
        self.cursor.emit(self.original(event.position()))

    def paintEvent(self,event):
        p=QPainter(self)
        p.fillRect(self.rect(),QColor("#0b1421"))
        if self.img is None:
            p.setPen(QColor("#acbed0"))
            p.drawText(self.rect(),Qt.AlignCenter,self.texto)
            p.end()
            return
        h,w=self.img.shape[:2]
        r=self.area()
        p.setRenderHints(QPainter.Antialiasing|QPainter.SmoothPixmapTransform)
        p.drawImage(r,QImage(self.img.data,w,h,self.img.strides[0],QImage.Format_BGR888))
        def pt(xy):
            if self.superior:
                xy=proyectar(self.plano.rect,[xy])[0]
            return QPointF(r.left()+(xy[0]+.5)*r.width()/w,r.top()+(xy[1]+.5)*r.height()/h)
        def linea(lista,color):
            p.setPen(QPen(QColor(color),2))
            q=QPolygonF([pt(a) for a in lista])
            if len(q)==4:
                p.drawPolygon(q)
            elif len(q)>1:
                p.drawPolyline(q)
        if self.plano:
            linea(self.plano.zona,"#3be9b1")
        if self.plano and len(self.puntos):
            centro=self.plano.mm.mean(axis=0)
            paso=min(self.plano.extension)*.18
            for v,n,c in [([paso,0],"+X","#ff9679"),([0,paso],"+Y","#6cefff")]:
                a,b=proyectar(self.plano.inversa,[centro,centro+v])
                p.setPen(QPen(QColor(c),3))
                p.drawLine(pt(a),pt(b))
                p.drawText(pt(b),n)
        linea(self.puntos,"#ffc561")
        linea(self.zona,"#54ffba")
        for i,xy in enumerate(self.puntos,1):
            q=pt(xy)
            p.setPen(QPen(QColor("#ffcd64"),2))
            p.setBrush(QColor("#142030"))
            p.drawEllipse(q,10,10)
            p.drawText(QRectF(q.x()-10,q.y()-10,20,20),Qt.AlignCenter,str(i))
        p.end()
