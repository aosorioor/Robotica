"""Una orden por flanco aceptado por RAPID. Todos los métodos corren en el hilo Qt."""
from dataclasses import dataclass
from threading import Event
from math import isfinite, dist

HOME=3


@dataclass
class Orden:
    numero: int
    clase: int
    xy: tuple
    vence: float
    cancelada: Event
    revisar_vision: bool=False
    muestra: tuple|None=None
    activando: bool=False

    def observar_agarre(self,piezas,t):
        # Publicar una sola tupla para el hilo OPC. Una detección ambigua invalida el agarre.
        compatibles=[p for p in piezas if p["Tipo_Pieza"]==self.clase
                     and p.get("xy") is not None and dist(p["xy"],self.xy)<=2.0]
        self.muestra=(t,len(compatibles)==1)


def libre(s):
    return (s.get("Ocupado") is False and s.get("HMI_Id") is not None
            and s["HMI_Id"] == s.get("HMI_Fin"))


def disponible(s):
    return (s.get("HMI_Listo") is True
            and s.get("Ocupado") is False and "HMI_Id" in s
            and s["HMI_Id"]==s.get("HMI_Fin"))


class Ciclo:
    def __init__(self, tiempo=1.0):
        self.tiempo=max(0.5,float(tiempo))
        self.estado="Espera"
        self.activo=False
        self.pausa=False
        self.pendiente=None
        self.contadores=[0,0,0]
        self.desde=0
        self.ultimo=None
        self.paro=None
        self.individual=False
        self.lote=False

    def cancelar_paro(self):
        if self.paro is not None:
            self.paro.set()
            self.paro=None

    def iniciar(self,ahora,individual=False,lote=False,*,pulsado_desde=None):
        if self.pendiente or self.activo:
            return
        self.activo=True
        self.lote=lote
        self.restantes=None
        self.procesados=[]
        self.preparado=False
        self.individual=individual=individual or lote
        self.pausa=False
        self.desde=ahora
        self.estado="Estabilización" if individual else "Detección"
        if individual:
            # La pulsación solo se conserva mientras la HMI sigue habilitada.
            # Nunca elegir un fotograma anterior a la liberación del botón.
            inicio=ahora if pulsado_desde is None else pulsado_desde
            self.desde=max(ahora,inicio+self.tiempo)
            if self.desde==ahora:
                self.estado="Localización"

    def solicitar_home(self,s,ahora):
        if (self.activo or self.pendiente or not disponible(s) or not libre(s)
                or s.get("HMI_HomeOK") is not True or s.get("ENA_Conveyor") is not False
                or not s.get("escritura") or s.get("bloqueo_irc5")):
            return
        numero=int(s["HMI_Id"])%999999+1
        if numero==self.ultimo:
            return
        self.ultimo=numero
        self.individual=True
        self.lote=self.pausa=False
        self.estado="Retorno a Home solicitado"
        self.pendiente=Orden(numero,HOME,(),ahora+2,Event())
        return self.pendiente

    def detener(self,motivo="Espera"):
        self.cancelar_paro()
        self.activo=self.pausa=False
        self.estado=motivo
        if self.pendiente:
            self.pendiente.cancelada.set()
            self.estado="Parada solicitada · verificar orden"

    def pausar(self,ahora):
        if not self.activo:
            return
        self.cancelar_paro()
        self.pausa=not self.pausa
        if not self.pendiente:
            self.estado="Pausa" if self.pausa else ("Estabilización" if self.individual else "Detección")
            self.desde=ahora+(self.tiempo if self.individual else 0)

    def confirmar_banda(self,ahora):
        if self.estado=="Detener banda" and self.activo and not self.pausa:
            self.estado="Estabilización"
            self.desde=ahora+self.tiempo

    def fallo(self):
        self.detener()
        self.pendiente=None
        self.estado="Error · revisar antes de iniciar"

    def actualizar(self,s,ahora):
        o=self.pendiente
        if self.individual and (o or (self.activo and not self.pausa)):
            if not s.get("banda_auto"):
                self.fallo()
                raise RuntimeError("Banda sin telemetría")
            if s.get("ENA_Conveyor") is not False:
                self.fallo()
                raise RuntimeError("Habilitación de banda durante la recogida")
        if o:
            if s.get("HMI_Fin")==o.numero and libre(s):
                if s.get("HMI_Rechazo") is True:
                    self.pendiente=None
                    self.detener("Orden descartada · revisa alcance y configuración en RAPID")
                    return
                if o.clase==HOME:
                    self.pendiente=None
                    self.estado="Home confirmado por RAPID"
                    return
                self.contadores[o.clase]+=1
                self.pendiente=None
                self.estado="Pausa" if self.pausa else "Espera"
                if self.lote and self.activo:
                    if not self.restantes:
                        self.detener("Lote finalizado")
                    else:
                        self.preparado=False
                        self.desde=ahora+self.tiempo
                        self.estado="Pausa" if self.pausa else "Estabilización"
                    return
                if self.individual:
                    self.activo=self.pausa=False
                    self.estado="Espera"
                self.desde=ahora
            elif ahora>o.vence+90:
                self.fallo()
                raise TimeoutError("Orden sin confirmación. Revisar RAPID, sin reintento.")
            elif s.get("Ocupado") and s.get("HMI_Id")==o.numero:
                self.estado="Movimiento · RAPID ocupado"
            elif s.get("HMI_Id")==o.numero:
                self.estado="Esperando fin de RAPID"
        elif self.activo and not self.pausa:
            if self.individual:
                if self.lote:
                    if not libre(s) or not s.get("escritura"):
                        self.detener("Lote detenido · revisa RAPID")
                    elif self.estado=="Esperando RAPID":
                        if ahora>self.desde:
                            self.detener("Lote detenido · RAPID sin confirmar")
                        elif disponible(s):
                            self.estado="Localización"
                            self.desde=ahora
                            self.preparado=True
                    elif self.preparado and not disponible(s):
                        self.detener("Lote detenido · se perdió HMI_Listo")
                    elif ahora>self.desde+2:
                        self.detener("Lote finalizado · sin más agarres válidos")
                    elif ahora>=self.desde:
                        self.estado="Localización"
                    return
                if not disponible(s) or not libre(s):
                    self.detener("Recogida cancelada · RAPID no disponible")
                elif ahora>self.desde+2:
                    self.detener("Sin agarre válido · vuelve a solicitar la recogida")
                elif ahora>=self.desde:
                    self.estado="Localización"
                return
            if self.estado in ("Detener banda","Estabilización","Localización") and not disponible(s):
                self.cancelar_paro()
                self.estado="Detección"
                self.desde=ahora
            elif self.estado=="Detener banda" and self.paro is not None:
                if s.get("banda_detenida") is True:
                    self.cancelar_paro()
                    self.confirmar_banda(ahora)
                elif ahora-self.desde>10:
                    self.fallo()
                    raise TimeoutError("Sin confirmación de paro de banda")
            elif self.estado in ("Estabilización","Localización") and s.get("banda_detenida",True) is not True:
                self.fallo()
                raise RuntimeError("Se perdió la confirmación de banda detenida")
            elif self.estado=="Estabilización" and ahora>=self.desde:
                self.estado="Localización"
            elif self.estado=="Espera" and disponible(s):
                self.estado="Detección"

    def observar(self,piezas,instante,s,ahora):
        if (not self.activo or self.pausa or self.pendiente or instante<self.desde
                or ahora-instante>2):
            return
        if (not self.lote and not disponible(s)) or (self.individual and s.get("ENA_Conveyor") is not False):
            return
        if self.estado=="Detección" and piezas:
            self.estado="Detener banda"
            if "banda_detenida" in s:
                self.desde=ahora
                self.paro=Event()
                return self.paro
            return
        if self.estado!="Localización":
            return
        if s.get("banda_detenida",True) is not True:
            return
        self.estado="Validación"
        candidatas=[]
        for p in sorted(piezas,key=lambda p:-p["confianza"]):
            xy=p["xy"]
            if xy is None or len(xy)!=2 or not all(map(isfinite,xy)) or p["Tipo_Pieza"] not in (0,1,2):
                continue
            centro=p.get("centro_mm",xy)
            if centro is not None and all(map(isfinite,centro)):
                candidatas.append((p,tuple(centro)))
        # El robot virtual no retira los objetos de la cámara física.
        # Fijar el lote inicial y volver a medir cada agarre antes del envío.
        if self.lote and self.restantes is None and candidatas:
            self.restantes=[(p["Tipo_Pieza"],centro) for p,centro in candidatas]
        for p,centro in candidatas:
            xy=p["xy"]
            if self.lote:
                if any(dist(centro,c)<=15 for c in self.procesados):
                    continue
                coincidencias=[(dist(centro,c),i) for i,(tipo,c) in enumerate(self.restantes)
                               if tipo==p["Tipo_Pieza"] and dist(centro,c)<=15]
                if not coincidencias:
                    continue
                if not disponible(s):
                    self.estado="Esperando RAPID"
                    self.desde=ahora+6
                    return
                _,indice=min(coincidencias)
                self.restantes.pop(indice)
                self.procesados.append(centro)
            numero=int(s["HMI_Id"])%999999+1
            if numero==self.ultimo:
                self.fallo()
                raise RuntimeError("Orden anterior no conciliada")
            self.ultimo=numero
            self.pendiente=Orden(numero,p["Tipo_Pieza"],tuple(xy),instante+2,Event())
            self.estado="Envío"
            return self.pendiente
        self.estado="Localización"
