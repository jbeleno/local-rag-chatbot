"""What a person does in the page, shared by the browser tests."""

from playwright.sync_api import expect

LEASE = """# Contrato

## Fianza

La fianza es de dos mensualidades. Se devuelve en treinta días.

## Mascotas

Las mascotas necesitan permiso por escrito.
"""
QUESTION = "¿De cuánto es la fianza?"


def upload(page, name: str = "contrato.md", text: str = LEASE) -> None:
    files = [{"name": name, "mimeType": "", "buffer": text.encode()}]
    page.set_input_files("#fileInput", files)


def upload_ready(page, *args: str) -> None:
    upload(page, *args)
    expect(page.locator(".toast").last).to_contain_text("listo")


def ask(page, question: str = QUESTION) -> None:
    page.fill("#question", question)
    page.keyboard.press("Enter")


def open_side(page) -> None:
    """The lists are behind a button on narrow screens."""
    if page.locator("#sideOpen").is_visible():
        page.click("#sideOpen")
