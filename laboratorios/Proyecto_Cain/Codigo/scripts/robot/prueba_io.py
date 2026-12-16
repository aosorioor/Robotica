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

        base = "ns=3;s=CAIN_Virtual/IO_System/IO_Signals"

        # Detectar las señales disponibles
        contenedor = client.get_node(base)

        senales = {}

        for nodo in await contenedor.get_children():
            nombre = (await nodo.read_browse_name()).Name
            senales[nombre] = nodo

        # Seleccionar nuestras señales
        banda = senales["DO_01"]
        gripper = senales["DO_02"]
        pieza = senales["DI_01"]    

        async def escribir(nodo, valor):
            actual = (await nodo.read_data_value()).Value

            tipo = actual.VariantType
            valor = type(actual.Value)(valor)

            await nodo.write_value(
                ua.Variant(valor, tipo)
            )

        async def leer_estados():
            print("Banda:  ", await banda.read_value())
            print("Gripper:", await gripper.read_value())
            print("Pieza:  ", await pieza.read_value())

        print("\nEstados iniciales:")
        await leer_estados()

        try:
            print("\nActivando banda...")
            await escribir(banda, 1)
            await asyncio.sleep(2)
            await leer_estados()

            print("\nDesactivando banda...")
            await escribir(banda, 0)

            print("\nActivando gripper...")
            await escribir(gripper, 1)
            await asyncio.sleep(2)
            await leer_estados()

            print("\nDesactivando gripper...")
            await escribir(gripper, 0)

            print("\nEsperando cambios del sensor diPieza")
            print("Presiona Ctrl+C para finalizar")

            while True:
                print("Sensor:", await pieza.read_value())
                await asyncio.sleep(0.5)

        finally:
            await escribir(banda, 0)
            await escribir(gripper, 0)
asyncio.run(main())