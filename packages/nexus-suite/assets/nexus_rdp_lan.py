#!/usr/bin/python3 -I
"""Private-subnet TCP relay for xrdp. TLS stays end to end with xrdp.

The daemon cannot run commands or select upstream hosts. It listens only on
the approved assigned LAN IP and forwards only to 127.0.0.1:3389.
"""
import asyncio
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
import subprocess

PORT = 3389
PIN = Path("/etc/nexus-auth/rdp-lan.json")
MAX_CLIENTS = 24
CHUNK = 65536


def load_policy_module():
    spec = spec_from_file_location("_nexus_lan_policy", "/usr/lib/nexus-auth/nexus_lan.py")
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def permitted(module, policy, peer):
    try:
        return (module.peer_allowed(policy, peer) and module.read_policy() == policy and
                module.read_policy(PIN) == policy)
    except (OSError, ValueError, TypeError, KeyError, subprocess.SubprocessError):
        return False


async def pipe(reader, writer):
    while True:
        data = await reader.read(CHUNK)
        if not data:
            if writer.can_write_eof():
                writer.write_eof()
                await writer.drain()
            return
        writer.write(data)
        await writer.drain()


async def close_writer(writer):
    if writer is not None:
        writer.close()
        try:
            await asyncio.wait_for(writer.wait_closed(), timeout=2)
        except (OSError, asyncio.TimeoutError):
            pass


async def main():
    module = load_policy_module()
    policy = await asyncio.to_thread(module.read_policy, PIN)
    if not policy or not await asyncio.to_thread(permitted, module, policy, policy["address"]):
        raise ValueError("No matching RDP LAN approval")
    report = await asyncio.to_thread(module.certificate_report, "/etc/xrdp/nexus-rdp.crt", policy["address"])
    if report["state"] != "valid":
        raise ValueError("RDP certificate verification refused: " + report["state"])
    clients = set()

    async def accept(reader, writer):
        task = asyncio.current_task()
        upstream = None
        if len(clients) >= MAX_CLIENTS:
            await close_writer(writer)
            return
        clients.add(task)
        try:
            peer = writer.get_extra_info("peername")
            if not peer or not await asyncio.to_thread(permitted, module, policy, peer[0]):
                return
            upstream_reader, upstream = await asyncio.wait_for(
                asyncio.open_connection("127.0.0.1", PORT), timeout=5)
            jobs = [asyncio.create_task(pipe(reader, upstream)),
                    asyncio.create_task(pipe(upstream_reader, writer))]
            try:
                await asyncio.gather(*jobs)
            finally:
                for job in jobs:
                    job.cancel()
                await asyncio.gather(*jobs, return_exceptions=True)
        except (OSError, asyncio.TimeoutError):
            pass
        finally:
            await close_writer(upstream)
            await close_writer(writer)
            clients.discard(task)

    server = await asyncio.start_server(accept, policy["address"], PORT, limit=CHUNK,
                                        reuse_address=True, backlog=32)
    try:
        async with server:
            while True:
                # Close the listener and all sessions if the approved address,
                # subnet or interface changes. Never silently follow a DHCP IP.
                await asyncio.sleep(3)
                if not await asyncio.to_thread(permitted, module, policy, policy["address"]):
                    raise ValueError("LAN policy changed")
    finally:
        for task in list(clients):
            task.cancel()
        await asyncio.gather(*clients, return_exceptions=True)


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as exc:
        raise SystemExit("RDP LAN relay refused: " + (str(exc) if isinstance(exc, ValueError) else type(exc).__name__))
