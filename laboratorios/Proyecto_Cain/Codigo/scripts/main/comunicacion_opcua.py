import argparse
import asyncio
import json
from pathlib import Path
import sys

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from scripts.lib.comunicacion_opcua import preparar, conectar

if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("resultado",type=Path)
    parser.add_argument("pieza",type=int)
    parser.add_argument("--alternativa",type=int,default=1)
    parser.add_argument("--probar-opc",action="store_true")
    args = parser.parse_args()
    datos = json.loads(args.resultado.read_text(encoding="utf8"))
    campos = preparar(datos,args.pieza,args.alternativa)
    print("SIMULACION" if datos["simulacion"] else "Plano de prueba",campos)
    if args.probar_opc:
        asyncio.run(conectar(campos))
