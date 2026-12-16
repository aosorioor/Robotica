# RobotStudio · CAIN

## Qué módulo corresponde a cada prueba

| Archivo | Uso |
|---|---|
| [Module1 virtual](RAPID/virtual/Module1.mod) | Recogida desde la interfaz de Python en la copia virtual |
| [VisionPrueba](RAPID/VisionPrueba.mod) | Comprobar el intercambio de datos y el cálculo del objetivo sin ejecutar trayectorias |
| [Module1 original](RAPID/Module1.mod) | Referencia del laboratorio con la secuencia original |

Los dos archivos Module1 definen el mismo módulo. Para la interfaz se usa únicamente la variante virtual en T_ROB1. Esta carpeta contiene código RAPID. La estación 3D completa y la configuración del controlador se preparan por separado.

## Qué datos se intercambian

La interfaz escribe `Pos_X` y `Pos_Y` en milímetros respecto a `Workobject_5`. El valor de `Tipo_Pieza` es 0 para T, 1 para acople y 2 para codo. RAPID usa la altura definida para esa clase.

| Señal o variable | Significado |
|---|---|
| DI_01 | Un cambio de 0 a 1 prepara la siguiente orden virtual |
| HMI_Listo | El programa está esperando los datos |
| HMI_Id | Número de la orden enviada después de verificar las coordenadas |
| Ocupado | RAPID está ejecutando el ciclo |
| HMI_Fin | Última orden que RAPID terminó |

Si los identificadores son distintos, revisa la orden anterior y el registro del controlador antes de solicitar otra. El fin de la trayectoria no confirma que una pieza física se haya recogido.

## Señales de cada controlador

| Función | CAIN virtual | CAIN físico |
|---|---|---|
| Dirección de la banda | FWD_Conveyor | DIR_Conveyor |
| Habilitación de la banda | BWD_Conveyor | ENA_Conveyor |
| Pinza | DO_01 | DO_05 |
| Entrada | DI_01 simulada | DI_01 del sensor |

El perfil físico de operación requiere el módulo compatible con el protocolo HMI y el mapeo físico de señales. Ninguno de los dos Module1 publicados está validado para ejecutar la estación física. El módulo virtual usa DO_01 y el original no implementa el intercambio de órdenes HMI.

## Conexión local

El alias físico publicado es IRC5_CAIN_EJEMPLO. La lista de controladores autorizados en scripts/communication/abb.py, el perfil en config/hmi.json y la identificación de pantalla en scripts/hmi/ventana.py deben coincidir con la instalación local. El cliente comprueba los permisos anunciados por OPC UA. Si el servidor deniega un mando de banda, la interfaz conserva la lectura y muestra la señal rechazada.

La copia publicada usa `localhost` para el gateway. Revisa la URL de [comunicación](../Codigo/scripts/lib/comunicacion_opcua.py) y el [perfil virtual](../Codigo/config/hmi.json) de tu equipo. En la carpeta Codigo, ejecuta `python scripts/robot/generar_certificado.py` con el entorno activo para generar la identidad local. Configura la confianza del cliente en el gateway y guarda el certificado verificado del servidor como `certs/server_cert.der`. Cada equipo conserva sus propias claves.

[Volver al proyecto](../readme.md)
