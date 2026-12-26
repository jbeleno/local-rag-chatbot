"""Try a provider from the terminal: ``uv run python -m app.providers.check deepseek``.

The key is asked for without showing it and is not saved anywhere.
"""

import argparse
import asyncio
import sys
from getpass import getpass

from app.answering.llm import LanguageModel, ModelError, Turn, Usage
from app.core.config import Settings
from app.providers.address import clean_address
from app.providers.catalog import CATALOG, Provider
from app.providers.connect import connector
from app.providers.connection import Connection
from app.providers.errors import SettingsError
from app.providers.keys import clean_key

_SAMPLE = (
    "Fuente: «El código de la puerta del laboratorio es 4815.»\n\n"
    "¿Cuál es el código de la puerta? Responde con una frase corta."
)


async def check(model: LanguageModel, connection: Connection) -> None:
    """Ask for the list of models and for an answer. Raises ModelError if something fails."""
    print(f"Se conecta con {connection.sends_to or 'este ordenador'}")
    found = [info.id for info in await model.models()]
    known = "está en la lista" if connection.model in found else "no está en la lista"
    print(f"Modelos que ofrece: {len(found)}. {connection.model} {known}")
    usage = Usage()
    async for part in model.stream([Turn("user", _SAMPLE)]):
        if isinstance(part, Usage):
            usage = part
        else:
            print(part, end="", flush=True)
    print(f"\nTokens leídos: {_shown(usage.input_tokens)}, escritos: {_shown(usage.output_tokens)}")


def _shown(tokens: int | None) -> str:
    return "no lo dice" if tokens is None else str(tokens)


def _connection(provider: Provider, settings: Settings, args: argparse.Namespace) -> Connection:
    usual = settings.ollama_base_url if provider.id == "ollama" else provider.base_url
    address = clean_address(args.address) if args.address else usual
    if not address:
        raise SettingsError("address_missing", "Add --address with the address of the server")
    model = args.model or provider.default_model or settings.llm_model
    typed = "" if provider.key == "none" else getpass(f"Clave de {provider.name or address}: ")
    return Connection(provider, address, model, clean_key(typed) if typed.strip() else None)


def main() -> None:
    providers = {provider.id: provider for provider in CATALOG}
    parser = argparse.ArgumentParser(prog="python -m app.providers.check", description=__doc__)
    parser.add_argument("provider", choices=providers)
    parser.add_argument("--model", help="otro modelo que el habitual")
    parser.add_argument("--address", help="dirección del servidor, como http://localhost:1234/v1")
    args = parser.parse_args()
    settings = Settings()
    try:
        connection = _connection(providers[args.provider], settings, args)
        asyncio.run(check(connector(settings)(connection), connection))
    except (ModelError, SettingsError) as error:
        sys.exit(f"\nNo funciona ({error.code}): {error}")
    print("Funciona")


if __name__ == "__main__":
    main()
