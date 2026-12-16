"""Prueba local de visión. No abre conexiones OPC UA."""
# argparse interpreta los argumentos de PowerShell. json permite leer la
# configuración y guardar resultados. Path y datetime organizan las salidas.
import argparse
import json
from pathlib import Path
from datetime import datetime
# OpenCV dibuja y guarda las imágenes. NumPy maneja las coordenadas.
import cv2
import numpy as np
import sys

# Al ejecutar "python scripts/main/main.py", Python busca módulos junto
# al archivo. Añadimos la raíz Proyecto para poder importar scripts.lib.
if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

# Las librerías realizan los cálculos. Este archivo coordina su ejecución.
from scripts.lib.camara import capturar
from scripts.lib.calibracion import detectar, calibrar
from scripts.lib.transformaciones import calcular_pose
from scripts.lib.deteccion import detectar_piezas, dibujar
from scripts.lib.marcadores import demo, ROOT


def ejecutar(args):
    # 1. Leer la configuración del plano y de la herramienta.
    # centros_mm asocia cada ID ArUco con su centro físico en el WorkObject.
    # eje_dedos_tcp_deg indica la dirección de los dedos con giro RAPID cero.
    cfg = json.loads(args.config.read_text(encoding="utf8"))

    # 2. Obtener un solo fotograma y la región de interés (ROI) para YOLO.
    sim = args.fuente == "demo"
    if sim:
        # La demo rodea una foto de ejemplo con ocho marcadores sintéticos.
        # Sus ID recorren el perímetro de un plano ficticio de 400 x 300 mm,
        # comenzando abajo a la izquierda. Solo cambiamos la copia en memoria.
        img,roi = demo()
        cfg.update(centros_mm={str(i):p for i,p in enumerate(
            [(0,0),(200,0),(400,0),(400,150),(400,300),(200,300),(0,300),(0,150)])},
            eje_dedos_tcp_deg=0, medidas_confirmadas=False)
    else:
        # La fuente puede ser una foto, una URL o el índice de una cámara USB.
        # La ROI se expresa como [x, y, ancho, alto] en píxeles de la imagen.
        # Si vale null en el JSON, YOLO procesa el fotograma completo.
        img,roi = capturar(args.fuente),cfg["roi_xywh"]

    # 3. Dibujar en una copia para conservar la imagen original para YOLO.
    # Buscamos los ArUco en toda la imagen porque pueden quedar fuera de la ROI.
    vista = img.copy()
    puntos = detectar(img)

    # Este diccionario se guardará en resultado.json. La calibración queda
    # vacía hasta que podamos utilizar la transformación a milímetros.
    datos = dict(simulacion=sim, referencia=cfg["referencia"], centros_px=puntos,
                 roi=roi, calibracion=None, piezas=[])

    # k es el ID y p es el centro en píxeles. Solo redondeamos para dibujar
    # el punto rojo y su etiqueta. El ajuste usa los centros con decimales.
    for k,p in puntos.items():
        x,y = np.rint(p).astype(int)
        cv2.circle(vista,(x,y),4,(0,0,255),-1)
        cv2.putText(vista,"ID "+k,(x-24,y-34),0,.48,(20,40,230),2)
    # 4. Relacionar los centros detectados con los centros físicos por ID.
    # H transforma píxeles en coordenadas XY del plano. limite es el contorno
    # que encierra los centros en la imagen. error es el mayor residuo en mm.
    try:
        H,limite,error = calibrar(puntos,cfg)
    except ValueError as exc:
        # Si faltan marcadores o el ajuste falla, se puede seguir trabajando
        # en píxeles. Guardamos la causa para poder revisar esa captura.
        print(exc)
        datos["aviso"] = str(exc)
    else:
        # Mostrar la zona calibrada y el error sobre los puntos del ajuste.
        # Para medir la precisión real hacen falta puntos de control aparte.
        cv2.polylines(vista,[np.int32(limite)],True,(255,145,10),2)
        print(f"Error maximo de ajuste {error:.3f} mm")
        if len(cfg["centros_mm"]) == 4:
            print("Cuatro puntos no permiten comprobar el ajuste de forma independiente.")
        # 5. Autorizar la conversión en la demo o con medidas confirmadas.
        # tolist() convierte la matriz de NumPy en listas compatibles con JSON.
        if sim or cfg["medidas_confirmadas"] is True:
            datos["calibracion"] = dict(H=H.tolist(),error_max_mm=error,
                                        eje_dedos_tcp_deg=cfg["eje_dedos_tcp_deg"])
        else:
            datos["aviso"] = "Medidas sin confirmar. Solo pixeles."
            print(datos["aviso"])
    # 6. Con --solo-calibrar se omite YOLO y se guardan los marcadores.
    # En el flujo completo, YOLO segmenta cada pieza y la librería busca
    # agarres sobre su esqueleto. Devuelve los puntos en la imagen completa,
    # con el desplazamiento del recorte ya sumado.
    if not args.solo_calibrar:
        datos["piezas"] = detectar_piezas(img,roi)
        for obj in datos["piezas"]:
            # Una pieza puede tener varios agarres o ninguno. Conservamos
            # todas las alternativas para comparar su posición y orientación.
            for c in obj["candidatos"]:
                if datos["calibracion"]:
                    # 7. Proyectar el centro y dos puntos del eje de los dedos.
                    # calcular_pose obtiene el ángulo con atan2 en el plano y
                    # descuenta la orientación de referencia del TCP.
                    # Fuera del límite, plano será null. Si falta la referencia
                    # del TCP, se conservan X e Y y Angulo queda en null.
                    c["plano"] = calcular_pose(H,c,limite,cfg["eje_dedos_tcp_deg"])
            # Resumen por instancia, incluso si no hay agarres disponibles.
            print(obj["id"],obj["clase"],obj["estado"],len(obj["candidatos"]))
        # Verde indica la primera propuesta, naranja las alternativas y
        # rojo las piezas para las que no se encontró un candidato.
        dibujar(vista,datos["piezas"])

    # 8. Identificar las medidas ficticias y crear una carpeta por ejecución.
    # El nombre incluye la fecha, la hora y los microsegundos.
    if sim:
        cv2.putText(vista,"SIMULACION - medidas ficticias",(85,78),0,.62,(0,0,200),2)
    salida = ROOT/"runs"/"vision"/datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    salida.mkdir(parents=True)
    # Guardar la entrada limpia y la vista anotada para comparar ambas.
    # OpenCV devuelve False cuando no consigue escribir una imagen.
    for nombre,imagen in [("entrada.png",img),("vista.png",vista)]:
        if not cv2.imwrite(str(salida/nombre),imagen):
            raise OSError(nombre)
    # 9. Exportar los datos para inspección o lectura posterior desde el
    # cliente OPC UA. allow_nan=False impide exportar valores NaN o infinitos.
    (salida/"resultado.json").write_text(json.dumps(datos,indent=2,allow_nan=False),encoding="utf8")
    print(salida)


# Punto de entrada. Al importar este módulo desde otro script, Python deja
# disponible ejecutar() sin iniciar la captura ni interpretar argumentos.
if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    # Sin fuente se ejecuta la demo. nargs="?" permite omitir el argumento.
    parser.add_argument("fuente",nargs="?",default="demo",help="demo, foto, URL o indice USB")
    # --config permite probar otra base sin editar la configuración habitual.
    parser.add_argument("--config",type=Path,default=ROOT/"config/calibracion.json")
    # store_true activa la opción cuando aparece --solo-calibrar en el comando.
    parser.add_argument("--solo-calibrar",action="store_true")
    # parse_args() agrupa las opciones en args para iniciar el paso 1.
    ejecutar(parser.parse_args())
