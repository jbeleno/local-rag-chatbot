"""The providers that can write the answers. One that speaks the API of OpenAI is only an entry."""

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any, Literal

Family = Literal["ollama", "openai", "anthropic"]
KeyNeed = Literal["required", "optional", "none"]

_USAGE = {"stream_options": {"include_usage": True}}


@dataclass(frozen=True, slots=True)
class Provider:
    id: str
    name: str
    family: Family = "openai"
    # Empty when only the user can know it
    base_url: str = ""
    default_model: str = ""
    key: KeyNeed = "required"
    # The page where the user gets a key
    keys_url: str = ""
    has_own_address: bool = False
    # It passes the question on to the company that runs the model
    is_gateway: bool = False
    # Where it differs from the others of its family
    limit_field: str | None = None
    body: Mapping[str, Any] = field(default_factory=dict)


CATALOG = (
    # Its address and its model come from the settings
    Provider(id="ollama", name="Ollama", family="ollama", key="none"),
    Provider(
        id="llamacpp",
        name="llama.cpp",
        base_url="http://localhost:9931/v1",
        key="optional",
        has_own_address=True,
        body=_USAGE,
    ),
    Provider(
        id="lmstudio",
        name="LM Studio",
        base_url="http://localhost:1234/v1",
        key="optional",
        has_own_address=True,
        body=_USAGE,
    ),
    Provider(
        id="vllm",
        name="vLLM",
        base_url="http://localhost:8000/v1",
        key="optional",
        has_own_address=True,
        body=_USAGE,
    ),
    Provider(
        id="deepseek",
        name="DeepSeek",
        base_url="https://api.deepseek.com",
        default_model="deepseek-flash",
        keys_url="https://platform.deepseek.com/api_keys",
        limit_field="max_tokens",
        # The passages already hold the answer: thinking only delays it
        body={**_USAGE, "thinking": {"type": "disabled"}},
    ),
    Provider(
        id="openai",
        name="OpenAI",
        base_url="https://api.openai.com/v1",
        default_model="gpt-6-luna",
        keys_url="https://platform.openai.com/api-keys",
        limit_field="max_completion_tokens",
        body=_USAGE,
    ),
    Provider(
        id="anthropic",
        name="Anthropic",
        family="anthropic",
        base_url="https://api.anthropic.com",
        default_model="claude-opus-5-6",
        keys_url="https://platform.claude.com/settings/keys",
    ),
    Provider(
        id="openrouter",
        name="OpenRouter",
        base_url="https://openrouter.ai/api/v1",
        default_model="deepseek/deepseek-v4.1-flash",
        keys_url="https://openrouter.ai/settings/keys",
        is_gateway=True,
        limit_field="max_tokens",
    ),
    Provider(
        id="groq",
        name="Groq",
        base_url="https://api.groq.com/openai/v1",
        default_model="openai/gpt-oss-120b",
        keys_url="https://console.groq.com/keys",
        limit_field="max_completion_tokens",
        body=_USAGE,
    ),
    Provider(
        id="mistral",
        name="Mistral",
        base_url="https://api.mistral.ai/v1",
        default_model="mistral-small-latest",
        keys_url="https://console.mistral.ai/api-keys",
        limit_field="max_tokens",
    ),
    Provider(id="custom", name="", key="optional", has_own_address=True, body=_USAGE),
)
