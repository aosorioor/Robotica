# Visión PVC y RobotStudio

## HMI de escritorio

Desde la carpeta Codigo en PowerShell con Python 3.13 ejecuta

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe scripts/main/hmi.py
```

La HMI inicia desconectada. Para probar sin robot, abre una foto de `ejemplos_vision/originales` y pulsa **Activar YOLO**. Para video, escribe el índice USB o la URL de la transmisión y pulsa **Iniciar cámara**. La cámara se comparte entre las pestañas. Solo se procesa el cuadro más reciente. La latencia YOLO viene del motor de inferencia y el total incluye preparación de imagen, segmentación, búsqueda de agarre y dibujo. Los FPS corresponden a resultados mostrados.

### Calibración manual

1. Abre una foto o congela un fotograma. Marca cuatro esquinas fijas y coplanares alrededor de la zona de recogida, siguiendo el perímetro. Corrige un punto pulsando P1–P4 y haciendo clic de nuevo.
2. Escribe las X e Y medidas en mm respecto a Workobject_5 para cada esquina y pulsa **Calcular homografía**. La distancia entre soportes puede diferir del ancho de 200 mm de la cinta. Las fotos del proyecto sirven para pruebas, sin medidas físicas asignadas.
3. El borde amarillo representa la calibración y el verde la zona de trabajo. El indicador +X/+Y muestra las direcciones locales en el centro. Mueve el cursor o pulsa sobre cualquiera de las vistas para consultar XY. Para restringir la zona, pulsa **Delimitar zona** y marca cuatro vértices consecutivos dentro del plano. Para eliminar esa restricción pulsa **Usar toda el área**.
4. Guarda o carga el JSON manual. Al cargar se recalcula H desde las correspondencias. La escala visual es independiente de los píxeles originales. Comprueba puntos adicionales con coordenadas conocidas. Repite si cambia resolución, posición, zoom o geometría. Las superficies elevadas sufren paralaje con cámara inclinada. La conversión representa el plano calibrado y no corrige altura ni distorsión.
5. Reinicia la cámara tras congelar. En **Ejecución** revisa el encuadre y el plano. Las cruces verdes indican agarres propuestos. La tabla deja XY vacío sin homografía o sin agarre válido. La zona restringe el centro de detección y los dedos estimados. Las dimensiones del gripper siguen siendo aproximadas.

### Pruebas con el controlador virtual

- Ambos perfiles usan el mismo gateway OPC UA. El perfil físico usa el alias de `config/hmi.json`. **Físico · solo lectura** permite diagnóstico. **Físico · operación** requiere confirmación por sesión y permite banda manual y recogida individual. DI_01 se lee del controlador. La simulación de la entrada y la recogida por lote quedan en el perfil virtual. Los campos `ip_controlador` y `system_name` identifican el equipo. La conexión usa la URL del gateway definida en `scripts/lib/comunicacion_opcua.py`. Se solicitan credenciales al conectar y se reutilizan los certificados de `certs`. No hay envío automático al conectar o reconectar.
- El Module1 original contiene un bucle activado por nivel de DI_01. Para el ciclo HMI usa exclusivamente una **copia de la estación virtual** y sustituye allí Module1 por `../RobotStudio/RAPID/virtual/Module1.mod`. Los dos módulos tienen el mismo nombre. Comprueba la compilación, límites, señales y trayectorias de la copia antes de iniciar. El original en disco se conserva.
- La variante agrega HMI_Id y HMI_Fin (num) y HMI_Listo (bool). Espera DI_01 bajo y luego alto. Mantén la entrada alta durante la localización. La HMI exige cámara en vivo, calibración cargada, YOLO reciente, perfil compatible y robot libre. Inicia explícitamente el ciclo y espera una detección. Un solo cliente debe escribir en este módulo. Cada nueva pieza necesita otro flanco.
- CAIN_Virtual usa FWD_Conveyor, BWD_Conveyor y DO_01. El físico usa DIR_Conveyor, ENA_Conveyor y DO_05. En cada grupo el orden es dirección, habilitación y pinza. RAPID controla la pinza. La HMI muestra su valor sin atribuirle posición de la pinza.
- Tras la estabilización se exige un fotograma posterior y se escoge el agarre válido de mayor confianza. Se escriben Pos_X y Pos_Y absolutos en mm y Tipo_Pieza (0 T, 1 Acople, 2 Codo). Se verifica la lectura y se escribe HMI_Id al final. Angulo queda intacto. HMI_Fin coincidente y Ocupado falso contabilizan una secuencia finalizada, sin certificar éxito físico de agarre o clasificación.
- Pausa y Detener afectan a los siguientes envíos. No cancelan trayectorias aceptadas ni sustituyen las funciones de seguridad. Ante desconexión, error o falta de confirmación, revisa el estado del controlador y los identificadores antes de iniciar otra vez. No hay reintento automático de movimientos.

Las pruebas locales se ejecutan con `.\.venv\Scripts\python.exe -m unittest discover`. Incluyen Qt fuera de pantalla, homografía y coordinación con dobles de prueba. La validación de RAPID en RobotStudio queda pendiente.

**Prueba de altura.** El origen de Workobject_5 tiene Z = −50 mm en ambos Module1. Los desplazamientos locales de agarre son −12,88 mm para acople, −13,92 mm para codo y −14,50 mm para T, con 80 mm adicionales de aproximación.

### Banda de CAIN en simulación

El cliente descubre los nodos bajo IO_System/IO_Signals por BrowseName en cada conexión. Comprueba que haya exactamente uno por señal, que sean distintos, booleanos y accesibles. La HMI registra los NodeId encontrados y los muestra al posar el cursor sobre las salidas.

| Mando en Ejecución | Método asíncrono de ABB | DIR | ENA |
|---|---|---|---|
| Avanzar | `conveyor_forward()` | 1 | 1 |
| Retroceder | `conveyor_backward()` | 0 | 1 |
| Parar banda | `conveyor_stop()` | sin cambio | 0 |
| Consultar | `conveyor_get_status()` | lectura | lectura |

En Ejecución, **Banda manual** y **Recogida virtual** son independientes. Elige dirección y duración (0,10 a 30 s). Pulsa **Deslizar banda** una vez por desplazamiento. **Parar banda** interrumpe la cuenta atrás. Se recuerda la duración.

Antes de seleccionar dirección se deshabilita ENA y se comprueba su lectura. El tiempo se mide en el cliente a partir de la lectura de habilitación y puede variar con la latencia OPC UA. Una salida leída no confirma movimiento ni reposo mecánico. Si se pierde la comunicación, comprueba el estado en el controlador porque el paro remoto puede no llegar.

Con la banda inmóvil y main en espera, pulsa **Preparar pieza · DI_01** si HMI_Listo está en falso. El botón simula 0 y luego 1 solo en CAIN virtual. Si el gateway permite únicamente lectura, cambia la señal en RobotStudio. Cuando HMI_Listo esté activo, pulsa **Recoger una pieza**. La HMI requiere un plano calibrado sin solicitar una casilla adicional. Se requiere ENA deshabilitada, DI_01 y HMI_Listo activos y robot libre. Tras estabilizacion_s se busca durante dos segundos un agarre válido en imágenes nuevas. Se prioriza la mayor confianza. Al finalizar se espera otra solicitud manual sin reactivar la banda. Module1 virtual requiere un nuevo flanco bajo-alto de DI_01 por pieza.

### Recoger todas en CAIN Virtual

Con main en espera y la banda inmóvil, pulsa **Recoger todas** y confirma una vez. El primer fotograma con agarres válidos define el lote. El sistema elige por confianza, espera HMI_Fin y robot libre, y vuelve a medir con imágenes nuevas. Prepara DI_01 cuando hace falta. Si RAPID no responde en seis segundos, detiene la secuencia. No arranca la banda.

Para evitar repeticiones en la cámara física, se compara la clase y el centro con el lote inicial usando una tolerancia de 15 mm. Dos centros muy cercanos pueden contar como una pieza. Si durante dos segundos no encuentra otra candidata válida tras la estabilización, termina el lote. **Detener** impide nuevos envíos, sin cancelar trayectorias aceptadas. Cada lote nuevo vuelve a considerar las piezas visibles.

## Organización

| Carpeta | Contenido |
|---|---|
| `scripts/main/` | Ejecutables de visión, cámara, marcadores y cliente OPC UA |
| `scripts/lib/` | Librerías reutilizables de captura, geometría, detección y comunicación |
| `scripts/hmi/` | Ventana, controles, vistas y workers Qt |
| `scripts/vision/` | Plano manual y segmentación en la zona de trabajo |
| `scripts/communication/` | Adaptador OPC UA de la HMI |
| `scripts/control/` | Estados del ciclo y coordinación de órdenes |
| `../RobotStudio/RAPID/` | Module1.mod y VisionPrueba.mod |
| `scripts/robot/` | Utilidades de certificados y pruebas manuales de RobotStudio |
| `scripts/tests/` | Pruebas automáticas sin conexión |
| `scripts/ejemplos/` | aplicar.py y agarres.py para procesar el lote de fotografías |
| `ejemplos_vision/` | Fotos y resultados de los ejemplos |
| `modelos/`, `config/`, `certs/`, `runs/` | Pesos, configuración, certificados y resultados |

## Utilidades anteriores independientes de la HMI

Para iniciar la demostración anterior con marcadores usa `.\.venv\Scripts\python.exe scripts/main/main.py`.
Para ejecutar los ejemplos usa `python scripts/ejemplos/aplicar.py` y `python scripts/ejemplos/agarres.py` con el entorno activado.
Las antiguas pruebas test_conexion.py y test_opcua.py están en `scripts/robot/` como prueba_conexion.py y prueba_opcua.py.

Ejecuta desde esta carpeta en PowerShell con Python 3.13. Para reinstalar las dependencias en el entorno virtual usa `.\.venv\Scripts\python.exe -m pip install -r requirements.txt`.

## Cámara

El visor usa CPU y carga `modelos/best.pt`. Las clases son 0 tee, 1 coupling y 2 elbow. Sustituye la dirección si cambia la IP. Usa HTTP solo en una red de confianza.

```powershell
.\.venv\Scripts\python.exe scripts/main/yolo_camara_en_vivo.py http://10.176.225.68:8080/video
```

Para una webcam local cambia la URL por el índice de cámara. Arrastra para seleccionar el área de interés. R muestra la imagen completa, B restaura el recorte inicial, M cambia de modo, S guarda una captura y Q sale.

## RobotStudio

El visor funciona de forma independiente. `scripts/robot/prueba_posicion.py` lee las articulaciones. `scripts/robot/prueba_handshake.py` y `scripts/robot/prueba_movimiento.py` escriben en RAPID. Este último solicita un desplazamiento de 10 mm en Z. No se ejecutan al iniciar el visor.

Los valores dx, dy, dz del ejemplo anterior son desplazamientos. El nuevo flujo usa posiciones absolutas en Workobject_5.

## Prueba de visión y RAPID sin movimiento

Desde Codigo con el entorno activo ejecuta `python scripts/main/main.py`. La demo usa la foto 0051, ocho marcadores sintéticos, 400 × 300 mm ficticios y desfase cero. Cada ejecución guarda entrada.png, vista.png y resultado.json en una carpeta fechada de runs/vision. En la vista, el texto indica ID y eje en el plano de 0 a 180 grados. Rojo indica pieza sin candidato. El campo Angulo es el giro de la herramienta normalizado entre −90 y 90 grados, suponiendo simetría de los dedos.

### Preparar la base

1. Imprime config/ArUco_A4.pdf al 100 %. Cada cuadrado negro mide unos 40 mm. Recorta dejando margen blanco y monta todos en el mismo plano. Para regenerar la hoja ejecuta `python scripts/main/marcadores.py`.
2. En config/calibracion.json sustituye centros_mm por los centros medidos respecto a Workobject_5 en mm. La disposición sugerida se muestra abajo. Para cuatro puntos conserva solo 0, 2, 4 y 6. Todos los IDs configurados deben ser visibles.

       6 ---- 5 ---- 4
       |             |
       7             3
       |             |
       0 ---- 1 ---- 2

3. Ejecuta `python scripts/main/main.py 0 --solo-calibrar` o cambia 0 por una foto o URL de video. Comprueba los centros en la vista. El error de ajuste no mide la precisión real. Verifica puntos independientes, especialmente con cuatro marcadores. Marca medidas_confirmadas como true solo cuando los valores sean reales.
4. Define eje_dedos_tcp_deg con el ángulo de los dedos respecto a +X hacia +Y de Workobject_5 cuando la orientación RAPID de recogida sea identidad. Con null el giro queda pendiente. roi_xywh es opcional y se expresa como [x,y,ancho,alto] en píxeles. Los ArUco siempre se buscan en la imagen completa.
5. Ejecuta `python scripts/main/main.py http://10.176.225.68:8080/video` para una captura local. La homografía se calcula de nuevo en cada prueba. Solo se proyectan candidatos dentro del contorno de calibración. Falta compensar altura de piezas, distorsión óptica y dimensiones de la pinza.

### Inspección de la comunicación

En PowerShell selecciona un resultado y una pieza por ID. La pieza 3 corresponde a un codo en la demo probada.

```powershell
$carpeta = Get-ChildItem runs/vision -Directory | Sort-Object Name -Descending | Select-Object -First 1
$archivo = Join-Path $carpeta.FullName resultado.json
python scripts/main/comunicacion_opcua.py $archivo 3
```

El comando anterior solo muestra los campos. Para probar en una copia de la estación virtual carga ../RobotStudio/RAPID/VisionPrueba.mod junto a Module1 en T_ROB1. Comprueba que el módulo compile, revisa la ruta BASE del cliente en el gateway y selecciona la rutina Probar_Vision como punto de inicio. Evita ejecutar main de Module1, que contiene movimientos activados por DI_01.

Con la rutina de prueba esperando, usa `python scripts/main/comunicacion_opcua.py $archivo 3 --probar-opc`. El cliente escribe en VisionPrueba y espera el mismo Id_Respuesta. Observa Objetivo_Prueba y Aproximacion_Prueba en RobotStudio. Aceptado solo confirma el cálculo. Las referencias deben conservar la orientación identidad de Module1. No hay comprobación de alcance ni ejecución de trayectorias.

Para repetir las pruebas locales usa `python -m unittest scripts.tests.test_vision`.
## Candidatos de agarre en fotografías

Ejecuta `.\.venv\Scripts\python.exe scripts/ejemplos/agarres.py` desde Codigo. Lee los JPG de `ejemplos_vision/originales` y genera vistas y `candidatos.json` en `ejemplos_vision/agarres`.

Cada ID es local a la foto. El primer candidato es el preferido. Centro y ancho usan píxeles de la foto original con origen superior izquierdo. Los ángulos se miden desde X hacia Y abajo, en sentido horario módulo 180°. El eje es paralelo a los dedos y el cierre perpendicular. Los rectángulos verdes representan dedos hipotéticos a escala del objeto.

El cálculo usa el contorno exterior principal de cada máscara, sin huecos. Solo comprueba espacio en la proyección 2D de las máscaras detectadas. Puede proponer puntos sobre objetos fuera de la mesa. Requiere ROI, calibración, dimensiones reales y validación de la trayectoria antes de su uso físico.
