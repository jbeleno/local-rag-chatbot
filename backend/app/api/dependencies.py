"""The parts of the app that the endpoints use."""

from ipaddress import ip_address
from typing import Annotated, cast

from fastapi import Depends, Request
from fastapi.concurrency import run_in_threadpool

from app.answering.llm import Writer
from app.api.schemas import QueryRequest
from app.providers.errors import SettingsError
from app.services import Services


def get_services(request: Request) -> Services:
    return cast(Services, request.app.state.services)


ServicesDep = Annotated[Services, Depends(get_services)]


async def choose_writer(services: Services, request: QueryRequest) -> Writer:
    return await run_in_threadpool(services.providers.choose, request.provider, request.model)


def only_this_computer(request: Request) -> None:
    """Whoever opens the app from another device can ask, but not touch the keys."""
    if request.client and not _is_loopback(request.client.host):
        raise SettingsError("only_here", "This is changed from the computer that runs the app")


def _is_loopback(host: str) -> bool:
    try:
        return ip_address(host).is_loopback
    except ValueError:
        return False
