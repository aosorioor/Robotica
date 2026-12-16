from pathlib import Path
import asyncio
from getpass import getpass
from asyncua import Client, ua
from asyncua.crypto.security_policies import SecurityPolicyBasic256Sha256

URL = "opc.tcp://127.0.0.1:61510/ABB.IoTGateway"

CERTS = Path(__file__).resolve().parents[2] / "certs"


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
    client.set_password(getpass("Contraseña RobotWare: "))

    print("Conectando al servidor...")

    async with client:
        print("¡Conexión exitosa!")

        print("\nNamespaces disponibles:")
        for i, ns in enumerate(await client.get_namespace_array()):
            print(i, ns)

        print("\nObjetos disponibles:")
        for node in await client.nodes.objects.get_children():
            print(await node.read_browse_name(), node.nodeid)

asyncio.run(main())