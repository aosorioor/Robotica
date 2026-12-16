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

        base = "ns=3;s=CAIN_Virtual/RAPID/T_ROB1/MainModule/"

        dato = client.get_node(base + "dato_prueba")
        ejecutar = client.get_node(base + "ejecutar")
        terminado = client.get_node(base + "terminado")
        resultado = client.get_node(base + "resultado")

        # Comprobar que no exista una orden pendiente
        if await ejecutar.read_value():
            print("Existe una orden pendiente")
            return

        # Preparar la orden
        await terminado.write_value(
            ua.Variant(False, ua.VariantType.Boolean)
        )

        await dato.write_value(
            ua.Variant(50.0, ua.VariantType.Float)
        )

        # Enviar orden
        await ejecutar.write_value(
            ua.Variant(True, ua.VariantType.Boolean)
        )

        print("Dato enviado: 50")
        print("Esperando respuesta de RAPID...")

        # Esperar confirmacion durante un maximo de 10 segundos
        for _ in range(100):
            if await terminado.read_value():
                print("Operacion terminada")
                print("Resultado:", await resultado.read_value())
                break

            await asyncio.sleep(0.1)
        else:
            print("Tiempo de espera agotado")
asyncio.run(main())