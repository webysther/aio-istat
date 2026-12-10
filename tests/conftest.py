"""Fixtures of the aioistat tests."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest
import trustme

from aioistat import IstatClient, Territory

from . import fixture_territory
from .server import FakeSituas

if TYPE_CHECKING:
    from collections.abc import AsyncIterator

    import aiohttp


@pytest.fixture(scope="session")
def ca() -> trustme.CA:
    """Return the certificate authority of the local SITUAS server."""
    return trustme.CA()


@pytest.fixture
async def situas(ca: trustme.CA) -> AsyncIterator[FakeSituas]:
    """Run a local server answering for SITUAS."""
    server = FakeSituas(ca)
    await server.start()
    yield server
    await server.close()


@pytest.fixture
async def session(situas: FakeSituas) -> AsyncIterator[aiohttp.ClientSession]:
    """Return an aiohttp session reaching the local SITUAS server."""
    async with situas.client_session() as client_session:
        yield client_session


@pytest.fixture
def client(session: aiohttp.ClientSession) -> IstatClient:
    """Return an online client using the injected session, without pauses."""
    return IstatClient(session, online=True, request_interval=0)


@pytest.fixture(scope="session")
def territory() -> Territory:
    """Return the territory of the fixtures."""
    return fixture_territory()
