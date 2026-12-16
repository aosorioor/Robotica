from pathlib import Path
import asyncio
from getpass import getpass
from http import client
from asyncua import Client, ua
from asyncua.crypto.security_policies import SecurityPolicyBasic256Sha256

URL = "opc.tcp://localhost:61510/ABB.IoTGateway"


CERTS = Path(__file__).resolve().parents[2] / "certs"


async def explorar(node, nivel=0, max_nivel=4):
    nombre = await node.read_browse_name()

    print(f"{'    ' * nivel}{nombre.Name} | {node.nodeid.to_string()}")

    if nivel < max_nivel:
        for hijo in await node.get_children():
            await explorar(hijo, nivel + 1, max_nivel)


async def main():
    client = Client(URL)
    import socket
    client.application_uri = f"urn:{socket.gethostname()}:robotica:client"

    await client.set_security(
        SecurityPolicyBasic256Sha256,
        certificate=str(CERTS / "client_cert.der"),
        private_key=str(CERTS / "client_key.pem"),
        server_certificate=str(CERTS / "server_cert.der"),
        mode=ua.MessageSecurityMode.SignAndEncrypt
    )

    client.set_user("Default User")
    client.set_password(getpass("Contraseña: "))

    async with client:
        print("Conectado correctamente")

        nodo = client.get_node(
            "ns=3;s=CAIN_Virtual/RAPID/T_ROB1/MainModule/dato_prueba"
        )

        print("Valor inicial:", await nodo.read_value())

        # Escribir en RAPID
        await nodo.write_value(
            ua.Variant(456.0, ua.VariantType.Float)
        )

        print("Valor actualizado:", await nodo.read_value())
        
asyncio.run(main())