"""Who can write the answers: its address, its key, its models and the user's consent."""

from fastapi import APIRouter, Depends

from app.api.dependencies import ServicesDep, only_this_computer
from app.api.presenters import provider_info, usage_info
from app.api.provider_schemas import (
    AddressRequest,
    ConsentRequest,
    KeyRequest,
    ModelListResponse,
    ModelOption,
    ProviderInfo,
    ProviderListResponse,
    TestRequest,
)
from app.api.schemas import ErrorResponse, ModelId, ProviderId, UsageInfo
from app.services import Services

router = APIRouter(
    prefix="/api/providers", tags=["Providers"], responses={400: {"model": ErrorResponse}}
)
_ONLY_HERE = [Depends(only_this_computer)]


@router.get("")
def list_providers(services: ServicesDep) -> ProviderListResponse:
    return ProviderListResponse(
        providers=[provider_info(state) for state in services.providers.all()],
        has_keychain=services.providers.has_keychain,
    )


@router.get("/{provider_id}")
def get_provider(
    services: ServicesDep, provider_id: ProviderId, model: ModelId | None = None
) -> ProviderInfo:
    """A provider with one of its models: who receives the questions can depend on it."""
    return provider_info(services.providers.get(provider_id, model))


@router.get("/{provider_id}/models")
async def list_models(services: ServicesDep, provider_id: ProviderId) -> ModelListResponse:
    """The models that the provider says it has now."""
    return ModelListResponse(
        models=[
            ModelOption(id=info.id, name=info.name, sends_to=sends_to)
            for info, sends_to in await services.providers.models(provider_id)
        ]
    )


@router.post("/{provider_id}/test")
async def test_provider(
    services: ServicesDep, provider_id: ProviderId, request: TestRequest
) -> UsageInfo | None:
    """Ask the model for one word. It spends a few tokens and sends nothing of the user."""
    return usage_info(await services.providers.test(provider_id, request.model))


@router.put("/{provider_id}/key", dependencies=_ONLY_HERE)
def save_key(services: ServicesDep, provider_id: ProviderId, request: KeyRequest) -> ProviderInfo:
    """Save the key in the keychain of the system. It is never returned."""
    services.providers.save_key(provider_id, request.key.get_secret_value())
    return _info(services, provider_id)


@router.delete("/{provider_id}/key", dependencies=_ONLY_HERE)
def delete_key(services: ServicesDep, provider_id: ProviderId) -> ProviderInfo:
    services.providers.delete_key(provider_id)
    return _info(services, provider_id)


@router.put("/{provider_id}/address", dependencies=_ONLY_HERE)
def change_address(
    services: ServicesDep, provider_id: ProviderId, request: AddressRequest
) -> ProviderInfo:
    """Change where the provider is. Its key belonged to the old address, so it is deleted."""
    services.providers.set_address(provider_id, request.address)
    return _info(services, provider_id)


@router.put("/{provider_id}/consent")
def accept(services: ServicesDep, provider_id: ProviderId, request: ConsentRequest) -> ProviderInfo:
    """Accept that the questions and their passages are sent to that receiver."""
    services.providers.accept(provider_id, request.model, request.sends_to)
    return provider_info(services.providers.get(provider_id, request.model))


@router.delete("/{provider_id}/consent")
def withdraw(services: ServicesDep, provider_id: ProviderId) -> ProviderInfo:
    services.providers.withdraw(provider_id)
    return _info(services, provider_id)


def _info(services: Services, provider_id: str) -> ProviderInfo:
    return provider_info(services.providers.get(provider_id))
