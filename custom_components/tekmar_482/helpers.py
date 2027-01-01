"""The Tekmar Gateway 482 helpers module."""

from __future__ import annotations

import asyncio
import ipaddress

from . import const
from .const import DOMAIN_REGEX
from .trpc.msg import TrpcPacket, methodID_from_name, serviceID_from_name
from .trpc.sock import TrpcSocket


async def async_test_connection(host: str, port: int) -> str | None:
    """Check that a gateway answers through the packet server.

    Connect, request the protocol version, and wait for the reply. Return
    None on success, "cannot_connect" if the packet server cannot be reached,
    or "no_response" if it accepts the connection but no gateway answers.
    """
    sock = TrpcSocket(host, port)

    try:
        async with asyncio.timeout(const.CONNECTION_TEST_TIMEOUT):
            if not await sock.open():
                return "cannot_connect"

            await sock.write(TrpcPacket(service="Request", method="ProtocolVersion"))

            while True:
                try:
                    p = await sock.read()
                except ValueError:
                    continue  # skip a malformed packet

                if p is None:
                    if sock.at_eof:
                        return "cannot_connect"
                    continue

                if (
                    p.header["methodID"] == methodID_from_name["ProtocolVersion"]
                    and p.header["serviceID"] != serviceID_from_name["Request"]
                ):
                    return None

    except TimeoutError:
        return "no_response" if sock.is_open else "cannot_connect"

    except OSError:
        return "cannot_connect"

    finally:
        await sock.close()


def regBytes(integer):
    """Split a 16-bit register value into (high, low) bytes."""
    return divmod(integer, 0x100)


def degCtoF(degC):
    """Convert degrees Celsius to degrees Fahrenheit."""
    return (degC * 9 / 5) + 32


def degCtoE(degC):
    """Convert degrees Celsius to degE, where degE = 2 * degC."""
    return 2 * degC


def degEtoC(degE):
    """Convert degE to degrees Celsius, where degE = 2 * degC."""
    return degE / 2


def degHtoF(degH):
    """Convert degH to degrees Fahrenheit, where degH = 10 * degF + 850."""
    return (degH - 850) / 10


def degFtoC(degF):
    """Convert degrees Fahrenheit to degrees Celsius."""
    return (degF - 32) / 1.8


def degHtoC(degH):
    """Convert degH to degrees Celsius."""
    return degFtoC(degHtoF(degH))


def host_valid(host: str) -> bool:
    """Return True if hostname or IP address is valid."""
    try:
        return ipaddress.ip_address(host).version in (4, 6)
    except ValueError:
        return DOMAIN_REGEX.match(host)
