"""
Root conftest.py — Windows asyncio UDP fix for pytest-asyncio 1.x

On Windows, Python 3.8+ defaults to ProactorEventLoop which does NOT support
UDP datagram sockets. CoAP uses UDP. We patch the event loop policy so
aiocoap's UDP transport works in tests.
"""
import sys
import asyncio
import pytest


if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())


@pytest.fixture(scope="module")
def event_loop_policy():
    if sys.platform == "win32":
        return asyncio.WindowsSelectorEventLoopPolicy()
    return asyncio.DefaultEventLoopPolicy()
