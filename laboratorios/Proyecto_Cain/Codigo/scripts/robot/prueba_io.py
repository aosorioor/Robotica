"""Diagnóstico de señales por lectura. La HMI y RAPID gestionan los mandos."""
from pathlib import Path
import asyncio
from getpass import getpass
from asyncua import Client
from asyncua.crypto.security_policies import SecurityPolicyBasic256Sha256

URL = "opc.tcp://localhost:61510/ABB.IoTGateway"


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
    client.set_password(getpass("Contraseña: "))

    async with client:
        print("Conectado correctamente")

        base = "ns=3;s=CAIN_Virtual/IO_System/IO_Signals"

        # Detectar las señales disponibles
        contenedor = client.get_node(base)

        nombres = ("DIR_Conveyor", "ENA_Conveyor", "DO_05", "DI_01")
        senales = {}
        for nodo in await contenedor.get_children():
            nombre = (await nodo.read_browse_name()).Name
            if nombre in nombres:
                if nombre in senales:
                    raise RuntimeError(f"Señal duplicada: {nombre}")
                senales[nombre] = nodo
        for nombre in nombres:
            if nombre not in senales:
                raise RuntimeError(f"Falta {nombre}")
            print(nombre, senales[nombre].nodeid.to_string(), await senales[nombre].read_value())

if __name__ == "__main__":
    asyncio.run(main())
