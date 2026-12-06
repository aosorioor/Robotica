Movimiento de huevos con patrón de caballo de ajedrez — Epson T3-401S

Práctica de Robótica Industrial — LabSIR, Universidad Nacional de Colombia.

Integrantes: Jesus Aragon · Felipe Osorio · Jhon Vargas

Un robot SCARA Epson T3-401S mueve dos huevos sobre una cubeta de 5 × 6 huecos con el salto del caballo de ajedrez (movimiento en L). El huevo A arranca en la casilla 1 y el huevo B en la casilla 30. Se mueven por turnos, cada uno pasa por las 30 casillas sin repetir ninguna y nunca ocupan el mismo hueco. La rutina se validó en el simulador de Epson RC+ 7.0 y luego se ejecutó en el robot real con un gripper neumático por vacío.

Contenido del repositorio
.
├── README.md                  ← este documento
├── codigo/
│   └── Main.prg               ← programa SPEL+ (anexo de código)
├── docs/
│   └── plano_planta.svg       ← plano de planta de la cubeta
└── video/
    └── descripcion_video.txt  ← título y descripción del video
Índice
Cuadro comparativo: Motoman MH6, ABB IRB 140 y Epson T3-401S
Configuración home del Epson T3-401S
Movimientos manuales (jog)
Niveles de velocidad en movimientos manuales
Funcionalidades de Epson RC+ 7.0 y comunicación con el manipulador
Análisis comparativo: Epson RC+ 7.0, RoboDK y RobotStudio
Diseño del gripper neumático por vacío
Diagrama de flujo de la rutina
Plano de planta
Código en Epson RC+ 7.0
Video
Fuentes
1. Cuadro comparativo: Motoman MH6, ABB IRB 140 y Epson T3-401S
Característica	Yaskawa Motoman MH6	ABB IRB 140	Epson T3-401S
Tipo de robot	Articulado (antropomórfico)	Articulado (antropomórfico)	SCARA
Grados de libertad	6	6	4 (J1, J2 rotación; J3 lineal; J4 rotación)
Carga máxima	6 kg	6 kg	3 kg (nominal 1 kg)
Alcance horizontal	1422 mm	810 mm (al eje 5)	400 mm (brazos de 225 + 175 mm)
Alcance / carrera vertical	2486 mm	—	150 mm (J3)
Repetibilidad	±0,08 mm	0,03 mm	±0,02 mm
Velocidad	Eje S 220 °/s, eje L 200 °/s	TCP máx. 2,5 m/s; ejes de 200 a 450 °/s	J1+J2 3700 mm/s; J3 1000 mm/s; J4 2600 °/s
Rango de articulaciones	S ±170°, L +155°/−90°	Eje 1: 360°, eje 2: 200°, eje 3: 280°, eje 4: ilimitado, eje 5: 240°, eje 6: ilimitado	J1 ±132°, J2 ±141°, J3 150 mm, J4 ±360°
Masa del manipulador	130 kg	98 kg	16 kg
Montaje	Piso, pared, techo	Piso, invertido, pared en cualquier ángulo	Mesa
Controlador y lenguaje	DX100 (INFORM)	IRC5 (RAPID)	Controlador integrado en la base (SPEL+)
Software de programación	Teach pendant / MotoSim	RobotStudio	Epson RC+ 7.0
Aplicaciones típicas	Manipulación, ensamble, dispensado, empaque, soldadura, alimentación de máquinas	Soldadura al arco, ensamble, alimentación de máquinas, manipulación, empaque, automatización de laboratorio	Pick and place, ensamble, inspección, alimentación de piezas

El MH6 tiene el mayor espacio de trabajo y sirve para celdas grandes. El IRB 140 es más compacto y preciso dentro de los articulados. El T3-401S es el más rápido y repetible en el plano, pero tiene el alcance y la carga más pequeños y solo puede rotar la herramienta alrededor del eje Z. El IRB 140 ya está descontinuado por ABB.

TODO: completar las velocidades de los ejes U, R, B y T del MH6 con la hoja de datos del laboratorio.

2. Configuración home del Epson T3-401S

La posición home del T3-401S se define con el comando HomeSet, que guarda la posición de cada articulación en pulsos de encoder. El comando Home lleva el robot a esa posición, y Hordr define el orden en que se mueven las articulaciones. Normalmente la articulación 3 (eje Z) sube primero, para que la herramienta no choque mientras las demás articulaciones van a su posición. La función AtHome indica si el robot ya está en home.

Posición home configurada en el robot del laboratorio:

Articulación	Tipo	Posición home	Rango
J1 (brazo 1)	Rotación	TODO °	±132°
J2 (brazo 2)	Rotación	TODO °	±141°
J3 (eje Z)	Lineal	TODO mm (arriba del todo)	0 a −150 mm
J4 (eje U)	Rotación	TODO °	±360°
Orden de retorno (Hordr)	—	TODO	—

Para obtener los valores, conecte RC+ al robot y ejecute en la ventana de comandos HomeSet y Hordr, que muestran los pulsos y el orden configurados. Luego mueva el robot a home con Home y lea los ángulos con Print Agl(1), Agl(2), Agl(3), Agl(4).

3. Movimientos manuales (jog)

El T3-401S se mueve manualmente desde Epson RC+ 7.0, en Herramientas → Administrador de robot → Mover y enseñar (Jog & Teach).

Conectar RC+ al controlador del robot y abrir el Administrador de robot.
En Panel de control, encender los motores (Motor On) y verificar el nivel de potencia.
Abrir la pestaña Mover y enseñar y elegir el modo de jog:
Joint (articulaciones): cada botón mueve una sola articulación, J1 a J4.
World (cartesiano): los botones mueven el TCP en X, Y, Z del sistema de coordenadas del robot y lo giran en U.
Tool y Local: igual que World, pero referido al sistema de la herramienta o a un sistema local definido por el usuario.
Elegir la distancia de jog: Continuo (se mueve mientras se mantiene el botón) o por pasos Largo, Medio o Corto.
Traslaciones: en modo World, los botones +X / −X, +Y / −Y y +Z / −Z desplazan el TCP en línea recta sobre cada eje.
Rotaciones: el T3-401S es un SCARA de 4 grados de libertad, así que solo puede rotar alrededor del eje Z, con los botones +U / −U. Las rotaciones alrededor de X y de Y no existen en este robot; sí existen en el MH6 y en el IRB 140, que tienen 6 ejes.
Para guardar una posición, elegir el número de punto y pulsar Enseñar (Teach).
4. Niveles de velocidad en movimientos manuales

En la pestaña Mover y enseñar hay dos niveles de velocidad de jog: Baja (Low) y Alta (High). Se cambia de nivel con el selector de velocidad del panel. El nivel activo queda marcado en la misma pestaña.

Por seguridad, el movimiento manual tiene una velocidad limitada. La velocidad de los programas se controla aparte con Power Low/High, Speed y Accel. El estado de potencia (Low/High) se ve en el Panel de control del Administrador de robot.

La distancia de jog define cuánto avanza el robot con cada pulsación en modo por pasos. Los valores por defecto en X, Y, Z son: Largo 5 mm, Medio 1 mm y Corto 0,1 mm. Se pueden cambiar en la misma pestaña.

TODO: agregar captura de la pestaña Mover y enseñar con el selector de velocidad.

5. Funcionalidades de Epson RC+ 7.0 y comunicación con el manipulador

Epson RC+ 7.0 es el entorno de desarrollo de los robots Epson. Sus funciones principales son:

Proyectos y editor: se escriben los programas en SPEL+, con resaltado de sintaxis y ayuda (F1).
Compilación: revisa errores y genera el programa que se carga en el controlador.
Administrador de robot: movimiento manual, enseñanza de puntos, definición de herramientas (Tool), sistemas locales, rangos, peso, inercia y configuración home.
Monitor de E/S y etiquetas: permite ver y forzar entradas y salidas digitales y darles nombre.
Simulador 3D: con un controlador virtual se prueba el programa sobre modelos CAD de la celda (cubeta, herramienta, huevos) antes de usar el robot real.
Ventanas de ejecución y de comandos: para correr tareas, ver mensajes Print y ejecutar instrucciones sueltas.

Comunicación: el PC se conecta al controlador por USB o Ethernet. En el T3 el controlador está integrado en la base del robot. RC+ compila el programa y lo transfiere al controlador. El controlador ejecuta las tareas de SPEL+: calcula la cinemática inversa, planifica la trayectoria (Jump, Go, Move) y controla los 4 servomotores con la retroalimentación de sus encoders. Mientras tanto, RC+ monitorea el estado del robot, las E/S y los errores.

6. Análisis comparativo: Epson RC+ 7.0, RoboDK y RobotStudio
Aspecto	Epson RC+ 7.0	RoboDK	RobotStudio
Fabricante	Epson	RoboDK (independiente)	ABB
Robots soportados	Solo Epson	Más de 50 marcas	Solo ABB
Lenguaje	SPEL+	Python / API + postprocesadores a cada marca	RAPID
Simulación	Simulador 3D con controlador virtual	Simulación 3D genérica	Controlador virtual idéntico al IRC5 real
Conexión al robot real	Directa (programa, jog, E/S, monitoreo)	Envío de programas por postprocesador; control en línea limitado	Directa con IRC5 / OmniCore
Ventajas	Entorno completo y oficial; programación, simulación y operación en una sola herramienta	Multimarca, fácil de aprender, librería grande de robots y herramientas	Simulación muy fiel al robot real; herramientas avanzadas para celdas ABB
Limitaciones	Solo para robots Epson; simulación más básica	Licencia de pago; el código generado depende del postprocesador	Solo para robots ABB; requiere licencia para funciones avanzadas
Aplicaciones	Programación y puesta en marcha de celdas Epson	Programación fuera de línea, mecanizado, celdas con varias marcas, docencia	Programación fuera de línea y puesta en marcha virtual de celdas ABB
7. Diseño del gripper neumático por vacío

El gripper es una ventosa de vacío montada en una abrazadera que se sujeta al eje J3/J4 del T3 (eje de 16 mm). La ventosa queda desplazada del eje: 68,612 mm hacia un lado y 37,175 mm hacia abajo. Ese desplazamiento define el TCP de la herramienta.

Componentes
Componente	Función	Referencia
Abrazadera para eje de 16 mm	Sujeta la herramienta al eje del robot	Pieza propia (CAD)
Placa soporte	Une la abrazadera con la ventosa	Pieza propia (CAD)
Ventosa de fuelle	Toma el huevo por la parte superior	TODO
Generador de vacío (eyector venturi)	Crea el vacío a partir del aire comprimido	TODO
Electroválvula 3/2 NC, 24 VDC	Abre o cierra el paso de aire al eyector	TODO
Vacuostato (opcional)	Confirma que el huevo quedó agarrado	TODO
Mangueras y racores	Llevan el aire por las mangueras internas del T3	TODO
Diagrama esquemático
24 VDC
señal
Suministro de airecomprimido
Unidad de mantenimientofiltro + regulador
Electroválvula 3/2 NC24 VDC
Eyector venturi
Ventosa
Vacuostatoopcional
Controlador T3Salida digital 9
Controlador T3Entrada digital
Configuración de E/S y herramienta
Señal / parámetro	Valor	Uso en el programa
Salida digital 9	ON = vacío activado, OFF = soltar	On 9 / Off 9
Entrada del vacuostato (opcional)	ON = huevo agarrado	Wait Sw(n) = On, 2
Tool 1 (TCP de la ventosa)	X = 68,612 mm, Y = 0, Z = −37,175 mm	TLSet 1, XY(OX, OY, -LZ, 0) y Tool 1

El bit 9 tuvo que quitarse de la configuración de Control remoto del controlador. Si una salida está asignada como salida remota, el programa no puede cambiarla y aparece el error 2342.

8. Diagrama de flujo de la rutina
No
Sí
No
Sí
Inicio
Motor On, Power, Speed,AccelApagar vacío: Off 9
Definir TCP de la ventosaTLSet 1 y Tool 1
Definir la cubeta 5 x 6Pallet con esquina y paso de50 mm
Calcular el giro U de laherramientapara cada una de las 30casillas
¿Las 30 casillasson alcanzables?
Mostrar casillas fuera dealcancey detener
Home
Paso k = 1
Huevo A: Jump a la casillaactualOn 9, esperar
Jump a la siguiente casilladel recorrido AOff 9, esperar
Huevo B: Jump a la casillaactualOn 9, esperar
Jump a la siguiente casilladel recorrido BOff 9, esperar
¿k = 29?
k = k + 1
Home
Fin

Los dos recorridos se calcularon antes y quedaron escritos en el programa. Se verificó que todos los saltos son en L, que cada huevo pasa por las 30 casillas una sola vez y que, al moverse alternados, los huevos nunca coinciden en el mismo hueco.

9. Plano de planta

Plano de planta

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

10. Código en Epson RC+ 7.0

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
11. Video

Título y descripción en video/descripcion_video.txt.

TODO: agregar el enlace del video en el canal del LabSIR.

12. Fuentes
Epson, T3 All-in-One SCARA Robot — especificaciones: https://epson.com/For-Work/Robots/SCARA/Epson-T3-All-in-One-SCARA-Robots/p/RT3-401SS
Epson, Safety and Installation (T, VT / EPSON RC+ 7.0), especificaciones del manipulador: https://manualslib.com/manual/1903654/Epson-T3-Series.html?page=49
Epson, Teach Pendant TP2 — distancias de jog por defecto: https://www.manualslib.com/manual/2492570/Epson-Rc700.html?page=69
Yaskawa, MOTOMAN MH6 — hoja de datos: https://pdf.directindustry.com/pdf/yaskawa-europe-gmbh/mh6-enpdf/14473-229957.html y https://pdf.directindustry.com/pdf/motoman/mh6-series/18302-313197.html
ABB, IRB 140 — hoja de datos: https://library.e.abb.com/public/0ab091987347463cb06a3cc653d8ddb8/IRB_140_20211001.pdf y https://library.e.abb.com/public/272e612a246ac57b48257c6f00372ddc/PR10031EN%20R14%20LR.pdf
ABB, IRB 140 (descontinuado): https://one.robotics.abb.com/Robots/p/IRB-140
