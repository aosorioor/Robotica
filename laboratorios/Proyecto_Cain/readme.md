# CAIN · Clasificación de piezas de PVC

Una cámara observa la banda y un modelo YOLO reconoce tres tipos de piezas. La interfaz de Python muestra dónde podría sujetarlas la pinza y envía las coordenadas al robot ABB en RobotStudio. La banda se controla por separado.

## De la foto al punto de agarre

| Foto de la cámara | Detección con YOLO | Propuestas de agarre |
|---|---|---|
| ![Ocho piezas sobre la base](Codigo/ejemplos_vision/originales/PVC_20261212_212851_757890_0051.jpg) | ![Clases detectadas](Codigo/ejemplos_vision/predicciones/PVC_20261212_212851_757890_0051.jpg) | ![Espacio estimado para los dedos](Codigo/ejemplos_vision/agarres/PVC_20261212_212851_757890_0051.jpg) |

En esta foto el modelo detectó tres T, dos acoples y tres codos. La visión busca un tramo con espacio a ambos lados para los dedos. Una pieza puede estar bien identificada y aun así quedar sin propuesta de agarre.

[Comparar las seis fotos](Codigo/ejemplos_vision/comparativa.jpg) · [Consultar las detecciones](Codigo/ejemplos_vision/detecciones.csv) · [Ver los puntos propuestos](Codigo/ejemplos_vision/agarres/candidatos.json)

## Cómo está organizado

| Área | Qué contiene |
|---|---|
| [Diseño de la pinza](DiseñoGripper/CAD/) | Ensamble de la pinza neumática en Inventor |
| [Visión](Codigo/scripts/vision/) | Segmentación con el [modelo entrenado](Codigo/modelos/best.pt) y conversión de píxeles a milímetros |
| [Cálculo del agarre](Codigo/scripts/lib/seleccion_agarre.py) | Selección de tramos y espacio para los dedos |
| [Interfaz](Codigo/scripts/hmi/) | Cámara, calibración y controles de operación |
| [Secuencia](Codigo/scripts/control/ciclo.py) | Recogida individual y por lote |
| [Comunicación](Codigo/scripts/communication/) | Cliente OPC UA y señales de la banda |
| [RobotStudio](RobotStudio/) | Módulos RAPID y comunicación con el controlador virtual |
| [Pruebas](Codigo/scripts/tests/) | Comprobaciones locales sin conectar el robot |

## Probar la visión sin robot

Desde esta carpeta, con Python 3.13 en Windows, abre PowerShell y ejecuta

```powershell
cd Codigo
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe scripts/main/hmi.py
```

Pulsa **Abrir imagen**, elige una foto de [originales](Codigo/ejemplos_vision/originales/) y activa **YOLO**. Sin calibración, la interfaz muestra las detecciones en píxeles. Puedes hacer esta prueba sin cámara, certificados ni RobotStudio.

## Cómo funciona la estación virtual

1. **Calibrar.** Marca cuatro puntos de la superficie en orden perimetral. Introduce las coordenadas X e Y que corresponden a esos mismos puntos en `Workobject_5`. La homografía permite medir sobre ese plano aunque la cámara esté inclinada.
2. **Posicionar.** Elige el sentido y la duración de la banda. La interfaz muestra las salidas digitales. El sistema no mide la velocidad física del motor.
3. **Escoger.** Con la banda inmóvil, la interfaz prioriza la pieza con mayor confianza entre las que tienen un agarre válido.
4. **Clasificar.** El controlador virtual recibe X, Y y el tipo de pieza. RAPID define la altura y conserva la orientación programada. La estimación del ángulo todavía no gira la pinza.
5. **Continuar.** Con **Recoger todas**, la interfaz espera que termine cada orden y vuelve a medir la pieza siguiente. Al terminar el lote la banda sigue deshabilitada.

## Perfiles de la interfaz

| Perfil | Funciones |
|---|---|
| Virtual · CAIN | Banda manual, preparación de la entrada simulada y recogida individual o por lote |
| Físico · solo lectura | Consulta de variables RAPID y señales sin mandar movimientos |
| Físico · operación | Solicitud de banda manual y recogida individual con autorización por sesión. La entrada DI_01 proviene del sensor |

La lectura del controlador físico se comprobó en el laboratorio. El servidor rechazó la escritura de ENA_Conveyor. La operación física queda pendiente de validación. El repositorio usa un alias de ejemplo y excluye credenciales y certificados.

## Planos de calibración

[Plano de prueba](Codigo/config/plano_test1.json) usa una referencia de 200 × 500 mm. [Plano final de la toma](Codigo/config/Plano_Final_1.json) usa las coordenadas medidas para el encuadre de 1920 × 1080. No son intercambiables. Comprueba las referencias de la cámara y del robot para cada montaje.

Los dos módulos Module1 llevan el origen Z de Workobject_5 en −50 mm como ajuste temporal de prueba. Este valor requiere validación antes de cualquier uso físico.

[Guía de instalación y uso](Codigo/README.md) · [Configuración de RobotStudio](RobotStudio/README.md)
