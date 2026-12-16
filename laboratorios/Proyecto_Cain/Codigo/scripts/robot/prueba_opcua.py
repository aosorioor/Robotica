import asyncio
from asyncua import Client

URL = "opc.tcp://localhost:61510/ABB.IoTGateway"

async def main():
    client = Client(URL)

    print("Buscando servidor OPC UA...")

    endpoints = await client.connect_and_get_server_endpoints()

    for ep in endpoints:
        print("-" * 60)
        print("Endpoint:", ep.EndpointUrl)
        print("Security Mode:", ep.SecurityMode.name)
        print("Security Policy:", ep.SecurityPolicyUri)

asyncio.run(main())