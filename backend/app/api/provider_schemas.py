"""What the API receives and returns about the providers."""

from typing import Literal

from pydantic import BaseModel, Field, SecretStr

from app.api.schemas import ModelId


class KeyInfo(BaseModel):
    """What is told about a key. The key itself never comes back."""

    need: Literal["required", "optional", "none"]
    is_saved: bool
    ends_in: str
    is_fixed: bool = Field(description="It comes from the settings of the server")


class ProviderInfo(BaseModel):
    id: str
    name: str = Field(description="Empty for the one that the user defines")
    address: str
    has_own_address: bool = Field(description="The address can be changed")
    model: str = Field(description="The usual one; empty if the user has to choose it")
    key: KeyInfo
    keys_url: str
    sends_to: str | None = Field(description="Who receives the questions; null if they stay here")
    is_accepted: bool = Field(description="The user already accepted that receiver")
    is_gateway: bool = Field(description="It passes the question on to the owner of the model")


class ProviderListResponse(BaseModel):
    providers: list[ProviderInfo]
    has_keychain: bool = Field(description="Without it, the keys come from the settings")


class ModelOption(BaseModel):
    id: str
    name: str
    sends_to: str | None


class ModelListResponse(BaseModel):
    models: list[ModelOption]


class KeyRequest(BaseModel):
    key: SecretStr


class AddressRequest(BaseModel):
    address: str | None = Field(description="Null goes back to the usual one")


class TestRequest(BaseModel):
    model: ModelId | None = None


class ConsentRequest(BaseModel):
    sends_to: str = Field(description="The receiver that was shown to the user")
    model: ModelId | None = None
