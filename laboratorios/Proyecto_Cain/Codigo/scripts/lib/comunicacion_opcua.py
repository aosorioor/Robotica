"""Cliente de prueba exclusivo para VisionPrueba. Sin órdenes de movimiento."""
import asyncio
from getpass import getpass
from pathlib import Path
import secrets
import math
from asyncua import Client, ua
from asyncua.crypto.security_policies import SecurityPolicyBasic256Sha256

CERTS = Path(__file__).resolve().parents[2]/"certs"
URL = "opc.tcp://localhost:61510/ABB.IoTGateway"
BASE = "ns=3;s=CAIN_Virtual/RAPID/T_ROB1/VisionPrueba/"


def preparar(datos, pieza, alternativa=1):
    obj = next((p for p in datos["piezas"] if p["id"] == pieza),None)
    if not obj or not 1 <= alternativa <= len(obj["candidatos"]):
        raise ValueError("Pieza o candidato no disponible")
    plano = obj["candidatos"][alternativa-1].get("plano")
    if not plano or plano["Angulo"] is None:
        raise ValueError("Falta calibración, área válida o referencia angular del TCP")
    campos = {"V_"+k:float(plano[k]) for k in ("Pos_X","Pos_Y","Angulo")}
    campos["V_Tipo_Pieza"] = float(obj["Tipo_Pieza"])
    if not all(map(math.isfinite,campos.values())) or campos["V_Tipo_Pieza"] not in (0,1,2):
        raise ValueError("Datos no válidos")
    return campos


async def intercambiar(client, campos):
    def nodo(k):
        return client.get_node(BASE+k)

    async def escribir(k,v):
        n = nodo(k)
        tipo = await n.read_data_type_as_variant_type()
        await n.write_value(ua.Variant(v,tipo))

    if await nodo("V_Ocupado").read_value() or await nodo("Nueva_Orden").read_value():
        raise RuntimeError("Prueba pendiente")
    anterior = await nodo("Id_Respuesta").read_value()
    orden = (int(anterior)+secrets.randbelow(999998)+1)%1000000
    await escribir("Terminado",False)
    for k,v in campos.items():
        await escribir(k,v)
    await escribir("Id_Orden",float(orden))
    await escribir("Nueva_Orden",True)
    for _ in range(100):
        if await nodo("Terminado").read_value() and await nodo("Id_Respuesta").read_value()==orden:
            return await nodo("Aceptado").read_value()
        await asyncio.sleep(.1)
    raise TimeoutError("Sin respuesta. Revisar Nueva_Orden en VisionPrueba antes de repetir.")


async def cliente_seguro(url, usuario, clave):
    # En asyncua el intervalo limita también la espera de la sonda de salud.
    # No cambia el límite de frescura exigido por la HMI para autorizar mandos.
    client = Client(url, watchdog_intervall=4.0)
    import socket
    client.application_uri = f"urn:{socket.gethostname()}:robotica:client"
    await client.set_security(SecurityPolicyBasic256Sha256,
        certificate=str(CERTS/"client_cert.der"),private_key=str(CERTS/"client_key.pem"),
        server_certificate=str(CERTS/"server_cert.der"),mode=ua.MessageSecurityMode.SignAndEncrypt)
    client.set_user(usuario)
    client.set_password(clave)
    return client


async def conectar(campos):
    client = await cliente_seguro(URL, "Default User", getpass("Contraseña OPC UA: "))
    async with client:
        print("Objetivo calculado en RAPID",await intercambiar(client,campos))
