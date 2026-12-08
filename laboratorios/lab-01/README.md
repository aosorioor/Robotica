# Movimiento de huevos con patrón de caballo de ajedrez — Epson T3-401S

Práctica de Laboratorio de Robótica — Sala CAM, Universidad Nacional de Colombia.

Por: Jesus Aragon · Felipe Osorio · Jhon Vargas

## Resumen

Un robot SCARA Epson T3-401S mueve dos huevos sobre una cubeta con un movimiento en L. La gracia es que los dos huevos inicien en esquinas distintas, se muevan por turnos por las 30 casillas sin repetir ninguna y nunca ocupan el mismo hueco. La rutina se validó en el simulador de Epson RC+ y luego se ejecutó en el robot real con un gripper neumático por vacío.

## Índice

1. [Comparación con practicas anteriores](#1-comparación-con-practicas-anteriores)
2. [Configuración home del Epson T3-401S](#2-configuración-home-del-epson-t3-401s)
3. [Movimientos manuales (jog)](#3-movimientos-manuales-jog)
4. [Niveles de velocidad en movimientos manuales](#4-niveles-de-velocidad-en-movimientos-manuales)
5. [Funcionalidades de Epson RC+ 7.0 y comunicación con el manipulador](#5-funcionalidades-de-epson-rc-70-y-comunicación-con-el-manipulador)
6. [Análisis comparativo: Epson RC+ 7.0, RoboDK y RobotStudio](#6-análisis-comparativo-epson-rc-70-robodk-y-robotstudio)
7. [Diagrama de flujo de la rutina](#7-diagrama-de-flujo-de-la-rutina)
8. [Plano de planta](#8-plano-de-planta)
9. [Código en Epson RC+ 7.0](#9-código-en-epson-rc-70)
10. [Video](#10-video)
11. [Fuentes](#11-fuentes)

## 1. Comparación con practicas anteriores

En la asignatura se han trabajado varios robots industriales, si bien esta es otra arquitectura de robot, como lo es la SCARA

| Característica | Yaskawa Motoman MH6 | ABB IRB 140 | Epson T3-401S |
| :--- | :--- | :--- | :--- |
| **Tipo de robot** | Articulado (antropomórfico) | Articulado (antropomórfico) | SCARA |
| **Grados de libertad** | 6 | 6 | 4 (J1, J2 rotación; J3 lineal; J4 rotación) |
| **Carga máxima** | 6 kg | 6 kg | 3 kg (nominal 1 kg) |
| **Alcance horizontal** | 1422 mm | 810 mm (al eje 5) | 400 mm (brazos de 225 + 175 mm) |
| **Alcance / carrera vertical** | 2486 mm | — | 150 mm (J3) |
| **Repetibilidad** | ±0,08 mm | 0,03 mm | ±0,02 mm |
| **Velocidad** | Eje S 220 °/s, eje L 200 °/s | TCP máx. 2,5 m/s; ejes de 200 a 450 °/s | J1+J2 3700 mm/s; J3 1000 mm/s; J4 2600 °/s |
| **Rango de articulaciones** | S ±170°, L +155°/−90° | Eje 1: 360°, Eje 2: 200°, Eje 3: 280°, Eje 4: 400°, Eje 5: 240°, Eje 6: 800° | J1: ±132°, J2: ±141°, J3: 150 mm, J4: ±360° |

El MH6 tiene el mayor espacio de trabajo y sirve para celdas grandes. El IRB 140 es más compacto y preciso dentro de los articulados. El T3-401S es el más rápido y repetible en el plano, pero tiene el alcance y la carga más pequeños y solo puede rotar la herramienta alrededor del eje Z. El IRB 140 ya está descontinuado por ABB.

## 2. Configuración home del Epson T3-401S

La configuración de Home se puede realizar desde el menú de administrador de robot (F6), en el cual, al fondo tiene la opción de configurar home como se puede apreciar en la imagen,


<img width="791" height="550" alt="image" src="https://github.com/user-attachments/assets/12533590-a898-4b49-a1c5-49cb2aa6d1ae" />

En esta se puede apreciar que para ubicar home se deben porner los pulsod de motor distintos al cero de maquina de cada articulación, según el manual de fabrica, el robot  tiene una resolución de base de 8192 pulsos por vuelta de motor, por lo que la formula para calcular cualquier grado de alguna articulación del robot seria 

<img width="770" height="172" alt="image" src="https://github.com/user-attachments/assets/20952675-e9a5-4b8e-bcfd-9e6938c05ded" />

Posición home configurada en el robot del laboratorio:

Articulación	Tipo	Posición home	Rango
J1 (brazo 1)	Rotación	TODO °	±132°
J2 (brazo 2)	Rotación	TODO °	±141°
J3 (eje Z)	Lineal	TODO mm (arriba del todo)	0 a −150 mm
J4 (eje U)	Rotación	TODO °	±360°
Orden de retorno (Hordr)	—	TODO	—

Para obtener los valores, conecte RC+ al robot y ejecute en la ventana de comandos HomeSet y Hordr, que muestran los pulsos y el orden configurados. Luego mueva el robot a home con Home y lea los ángulos con Print Agl(1), Agl(2), Agl(3), Agl(4).

## 3. Movimientos manuales (jog)

<img width="801" height="543" alt="image" src="https://github.com/user-attachments/assets/be8e4ec2-986f-40fb-b6cb-bdad0b16630a" />


El T3-401S que esta en el laboratorio carece de teach pendant, por lo que se mueve manualmente desde Epson RC+ 7.0, en Herramientas → Administrador de robot → Mover y enseñar (Jog & Teach).

Se debe realizar los movimientos con todas las medidas de seguridad, por lo que se tiene un botón de parada de emergencia puenteado al robot, las paradas e inicios de los programas se realizan desde la opción de Run-Ejecutar (atajo la tecla F5). Desde Jog an Teach se pueden realizar movimientos articulares así como cartesianos . se puede cambiar la velocidad del movimiento, así como asignar si el robot va a realizar sus movimientos como diestro o zurdo, esto debido a que al ser un robot SCARA su plano de movimiento respecto al eje z esta limitado solo a una única articulación mientras que el resto solo se pueden desplazar en un plano, por lo que los movimientos los puede tomar como diestro u horario o por el contrario tomarlo zurdo y antihorario.

## 4. Niveles de velocidad en movimientos manuales

<img width="806" height="553" alt="image" src="https://github.com/user-attachments/assets/5cab17c1-f233-485a-809d-9c6cc3bccc51" />


En la pestaña Mover y enseñar hay dos niveles de velocidad de jog: Baja (Low) y Alta (High). Se cambia de nivel con el selector de velocidad del panel. El nivel activo queda marcado en la misma pestaña.

Para iniciar el movimiento, después de parada de emergencia se debe pulsar el botón reset, o restablecimiento como se muestra en la imagen,  de el panel de control y para iniciar el movimiento desde parada se debe seleccionar el botón de encendido de motores, con esto la aplicación nos permite seleccionar la potencia el motor, si es baja o alta.

## 5. Funcionalidades de Epson RC+ 7.0 y comunicación con el manipulador

Epson RC+ 7.0 es el entorno de desarrollo de los robots Epson. Sus funciones principales son:

Ademas de las funcionalidades de seteo de home, movimiento articular  se tienen las siguentes funcionalidades en la herramienta;

Proyectos y editor: se escriben los programas en SPEL+, con resaltado de sintaxis y ayuda (F1).
Compilación: revisa errores y genera el programa que se carga en el controlador.
Administrador de robot: movimiento manual, enseñanza de puntos, definición de herramientas (Tool), sistemas locales, rangos, peso, inercia y configuración home.
Monitor de E/S y etiquetas: permite ver y forzar entradas y salidas digitales y darles nombre.
Simulador 3D: con un controlador virtual se prueba el programa sobre modelos CAD de la celda (cubeta, herramienta, huevos) antes de usar el robot real.
Ventanas de ejecución y de comandos: para correr tareas, ver mensajes Print y ejecutar instrucciones sueltas.

<img width="507" height="127" alt="image" src="https://github.com/user-attachments/assets/e9ca34b9-e9de-4c9f-b2ae-397eb79c33fc" />


Ya en la practica, se utiliza la herramienta run, de la imagen para comenzar una simulación o una ejecución en el robot, es muy importante por motivos de seguridad ejecutar las rutinas con el boton de baja potencia encendido, pues pueden haber dimensionamientos del espacio de trabajo que no son los correctos u por lo tanto dañar o el flanche o los motores.

<img width="1112" height="723" alt="image" src="https://github.com/user-attachments/assets/505c865c-420d-4270-a900-9ae6b611d55c" />

### Funciones del Simulador 3D de Epson RC+ 7.0

El simulador permite validar la celda virtualmente antes de operar el robot real. Sus herramientas principales son:

* **Barra superior (Control y diagnóstico):**
  * **Modo (`Simulación`):** Alterna entre el entorno virtual y el robot físico conectado.
  * **Objetos y CAD:** Permite insertar figuras básicas y modelos externos (como la cubeta `CAD_1`).
  * **Temporizador (`00:00:57:908`):** Mide el tiempo exacto de ejecución del ciclo.
  * **Trazado de trayectoria:** Dibuja en líneas amarillas el recorrido del TCP para verificar los saltos en L.
  * **Detección de colisiones:** Alerta o detiene la simulación si el brazo choca con algún objeto.
  * **Ejes de coordenadas:** Muestra los ejes cartesianos ($X$ verde, $Y$ azul, $Z$ rojo) del robot y las piezas.
* **Panel izquierdo superior (`Objetos de diseño`):** Lista jerárquica de los elementos de la celda (el robot `Junior`, planos `SPlane_1` y piezas `CAD_1`) para configurar su interacción con entradas/salidas digitales (`I/O`).
* **Panel izquierdo inferior (`Propiedades`):** Permite ajustar con exactitud la **posición** ($X, Y, Z$ en mm), la **rotación** ($X, Y, Z$ en grados), la transparencia y las colisiones del objeto seleccionado.
* **Vistas (`3D View` y `2D Layout`):** Permiten inspeccionar la rutina tanto en perspectiva espacial 3D como en vista ortogonal en planta (2D) para comprobar alcances y distancias.


## 6. Análisis comparativo: Epson RC+ 7.0, RoboDK y RobotStudio

| Componente / Herramienta | Ubicación en la interfaz | Función principal | Uso en la práctica |
| :--- | :--- | :--- | :--- |
| **Selector de Modo (`Simulación`)** | Barra superior izquierda | Alterna entre el controlador virtual y el manipulador real. | Permite probar el recorrido completo sin riesgo antes de pasarlo al T3-401S físico. |
| **Objetos y modelos CAD** | Barra superior | Inserta primitivas geométricas y modelos externos en 3D. | Importar la geometría de la cubeta de $5 \times 6$ huecos (`CAD_1`) a escala real. |
| **Temporizador de ciclo** | Barra superior central | Mide el tiempo exacto de ejecución de la rutina (`00:00:57:908`). | Evaluar el rendimiento y duración total de los 29 pasos alternados. |
| **Trazado de trayectoria** | Barra superior | Dibuja líneas amarillas siguiendo el recorrido del TCP. | Verificar visualmente los saltos en L y la altura de seguridad sobre los huevos. |
| **Detección de colisiones** | Barra superior | Supervisa contactos físicos entre el brazo, la herramienta y el entorno. | Comprobar que la ventosa y los huevos no choquen contra las paredes de la cubeta. |
| **Ejes de coordenadas** | Barra superior | Muestra los sistemas cartesianos ($X$ verde, $Y$ azul, $Z$ rojo). | Validar la orientación de la cubeta y el sistema local respecto a la base del robot. |
| **Objetos de diseño** | Panel izquierdo superior | Árbol jerárquico de los elementos de la estación (`Junior`, `SPlane_1`, `CAD_1`). | Organizar las piezas de la celda y asociarlas a señales digitales (`I/O`). |
| **Propiedades** | Panel izquierdo inferior | Configura coordenadas $X, Y, Z$ (mm), rotación (°), transparencia y colisión. | Ubicar la cubeta exactamente en $(125, 165, 0)$ mm con rotación de $90°$ en $X$ y $Z$. |
| **Vistas (`3D View` / `2D Layout`)** | Área central | Alterna entre perspectiva espacial 3D y vista ortogonal en planta 2D. | Revisar alcances máximos/mínimos del SCARA y confirmar que todas las casillas sean alcanzables. |

## 7. Diagrama de flujo de la rutina

<img width="864" height="1152" alt="image" src="https://github.com/user-attachments/assets/74ded04e-ae34-4f3b-a52c-ab45d70a226b" />


Los dos recorridos se calcularon antes y quedaron escritos en el programa. Se verificó que todos los saltos son en L, que cada huevo pasa por las 30 casillas una sola vez y que, al moverse alternados, los huevos nunca coinciden en el mismo hueco.

## 8. Plano de planta

<img width="535" height="332" alt="image" src="https://github.com/user-attachments/assets/b018f2f3-47c7-4859-927f-a971e0cfb7fe" />

Figura: Plano de planta del robot en este se aprecia el espacio de trabajo.

### Plano de planta

Ubicación la cubeta respecto a centro

| Parámetro | Eje | Valor |
| :--- | :--- | :--- |
| **Posición** | X (mm) | 125.000 |
| **Posición** | Y (mm) | 165.000 |
| **Posición** | Z (mm) | 0.000 |
| **Rotación** | X (°) | 90.000 |
| **Rotación** | Y (°) | 0.000 |
| **Rotación** | Z (°) | 90.000 |

ademas se tienen medidas auxiliares para ubicar 

Elemento	Coordenadas del robot (mm)
Base del robot (origen)	(0, 0)
Esquina de la cubeta	(125, 140)
Tamaño de la cubeta	250 × 300 mm, 5 columnas × 6 filas
Paso entre huecos	50 mm en X y en Y
Huevo A — casilla 1 (col 1, fila 1)	(100, 165)
Huevo B — casilla 30 (col 5, fila 6)	(−100, 415)
Altura de toma (Z del TCP)	−70 mm

Numeración de las casillas (vista desde arriba, el robot queda abajo):

fila 6:  26 27 28 29 30
fila 5:  21 22 23 24 25
fila 4:  16 17 18 19 20
fila 3:  11 12 13 14 15
fila 2:   6  7  8  9 10
fila 1:   1  2  3  4  5
       col 1  2  3  4  5

En el plano, las columnas avanzan hacia −X: la casilla 1 queda del lado +X.

## 9. Código en Epson RC+ 7.0

El programa completo está en codigo/Main.prg. Sus partes son:

Herramienta: TLSet y Tool 1 ubican el TCP en el centro de la ventosa.
Cubeta: Pallet 2, P10, P11, P12, 5, 6 arma la matriz de 5 × 6 a partir de la esquina y el paso de 50 mm.
Alcance: para cada hueco se calcula el giro U de la herramienta que deja el eje del robot entre 170 y 380 mm de la base, y se comprueba con TargetOK antes de mover el robot.
Recorridos: 29 pasos escritos uno por uno con Call MoverHuevo(colOrigen, filaOrigen, colDestino, filaDestino), alternando huevo A y huevo B.
Función MoverHuevo: Jump al huevo, On 9, Jump al destino, Off 9. El Jump sube, se desplaza y baja, así el huevo pasa por encima del otro.

Parámetros que se ajustan al inicio de main:

Variable	Valor	Significado
XC, YC	125, 140	Esquina de la cubeta (mm)
pasoX, pasoY	50, 50	Distancia entre huecos (mm)
OX, OY, LZ	68,612; 0; 37,175	Desplazamiento del TCP de la ventosa (mm)
ESPACIO	70	Altura libre desde Z = 0 hasta los huevos (mm)

## 10. Video

Título y descripción en video/descripcion_video.txt.

TODO: agregar el enlace del video en el canal del LabSIR.

## 11. Fuentes

Epson, T3 All-in-One SCARA Robot — especificaciones: https://epson.com/For-Work/Robots/SCARA/Epson-T3-All-in-One-SCARA-Robots/p/RT3-401SS
Epson, Safety and Installation (T, VT / EPSON RC+ 7.0), especificaciones del manipulador: https://manualslib.com/manual/1903654/Epson-T3-Series.html?page=49
Epson, Teach Pendant TP2 — distancias de jog por defecto: https://www.manualslib.com/manual/2492570/Epson-Rc700.html?page=69
Yaskawa, MOTOMAN MH6 — hoja de datos: https://pdf.directindustry.com/pdf/yaskawa-europe-gmbh/mh6-enpdf/14473-229957.html y https://pdf.directindustry.com/pdf/motoman/mh6-series/18302-313197.html
ABB, IRB 140 — hoja de datos: https://library.e.abb.com/public/0ab091987347463cb06a3cc653d8ddb8/IRB_140_20211001.pdf y https://library.e.abb.com/public/272e612a246ac57b48257c6f00372ddc/PR10031EN%20R14%20LR.pdf
ABB, IRB 140 (descontinuado): https://one.robotics.abb.com/Robots/p/IRB-140
