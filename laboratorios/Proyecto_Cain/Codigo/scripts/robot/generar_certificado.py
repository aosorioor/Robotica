import asyncio
import socket
from pathlib import Path
from asyncua.crypto.cert_gen import setup_self_signed_certificate
from cryptography.x509.oid import ExtendedKeyUsageOID

HOST = socket.gethostname()
URI = f"urn:{HOST}:robotica:client"

CERTS = Path(__file__).resolve().parents[2] / "certs"


async def main():
    CERTS.mkdir(exist_ok=True)

    await setup_self_signed_certificate(
        CERTS / "client_key.pem",
        CERTS / "client_cert.der",
        URI,
        HOST,
        [ExtendedKeyUsageOID.CLIENT_AUTH],
        {"commonName": "RoboticaPython"}
    )

    print("Certificados generados")
    print("Application URI:", URI)

asyncio.run(main())