"""What a person does with the application, from an empty library to deleting a document."""

import asyncio
import re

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


def test_a_citation_opens_the_document_at_its_sentence(page, model):
    model.reply = "La fianza es de dos mensualidades."
    expect(page.get_by_role("button", name="Elegir archivos")).to_be_visible()
    upload_ready(page)
    ask(page)
    mark = page.locator(".answer-body .cite")
    expect(mark).to_have_text("1")
    mark.click()
    expect(page.locator("#readerTitle")).to_have_text("contrato.md")
    expect(page.locator("#readerText mark")).to_have_text("La fianza es de dos mensualidades.")
    expect(page.locator("#readerText mark")).to_be_in_viewport()
    page.keyboard.press("Escape")
    expect(page.locator("#reader")).to_be_hidden()
    expect(mark).to_be_focused()


def test_what_is_not_in_the_documents_is_said(page, model):
    upload_ready(page)
    ask(page, "¿Quién ganó el mundial?")
    expect(page.locator(".answer-body")).to_have_text("No está en tus documentos.")
    expect(page.locator(".answer .sources h2")).to_have_text("Lo más parecido que hay")
    assert model.calls == []


def test_text_from_a_document_never_becomes_html(page, model):
    attack = "<img src=x onerror=\"document.title='XSS'\"> [x](javascript:alert(1)) fianza"
    model.reply = attack
    upload_ready(page, "ataque.md", f"# Fianza\n\n{attack}\n")
    ask(page)
    expect(page.locator(".answer-body")).to_contain_text("<img src=x")
    page.locator(".source").first.click()
    expect(page.locator("#readerText")).to_contain_text("<img src=x")
    assert page.locator(".answer img, #readerText img, .answer-body a").count() == 0
    assert "XSS" not in page.title()


def test_a_wrong_file_says_why(page):
    upload(page, "foto.pdf", "no soy un pdf")
    expect(page.locator(".toast")).to_contain_text("foto.pdf: el contenido no corresponde")
    expect(page.locator("#documentList")).to_contain_text("Todavía no hay documentos")


def test_the_chat_is_still_there_after_reloading(page, model):
    model.reply = "La fianza es de dos mensualidades."
    upload_ready(page)
    ask(page)
    expect(page.locator(".answer-foot")).to_be_visible()
    page.reload()
    if page.locator("#sideOpen").is_visible():
        page.click("#sideOpen")
    page.locator("#chatList .row-main").click()
    expect(page.locator(".question")).to_have_text(QUESTION)
    expect(page.locator(".answer-body .cite")).to_have_text("1")


def test_deleting_a_document_asks_first(page):
    upload_ready(page)
    if page.locator("#sideOpen").is_visible():
        page.click("#sideOpen")
    row = page.locator("#documentList .row")
    row.hover()
    row.get_by_role("button", name="Borrar contrato.md").click()
    page.keyboard.press("Escape")
    expect(row).to_have_count(1)
    row.get_by_role("button", name="Borrar contrato.md").click()
    page.get_by_role("button", name="Borrar", exact=True).click()
    expect(page.locator("#documentList")).to_contain_text("Todavía no hay documentos")


def test_deleting_the_open_document_closes_it(page):
    page.set_viewport_size({"width": 1280, "height": 800})
    upload_ready(page)
    page.locator("#documentList .row-main").click()
    expect(page.locator("#readerText")).to_contain_text("dos mensualidades")
    page.locator("#documentList .row").hover()
    page.get_by_role("button", name="Borrar contrato.md").click()
    page.get_by_role("button", name="Borrar", exact=True).click()
    expect(page.locator("#reader")).to_be_hidden()


def test_checking_the_server_does_not_steal_the_keyboard(page):
    button = page.get_by_role("button", name="Elegir archivos")
    button.focus()
    with page.expect_response("**/health"):
        page.evaluate("document.dispatchEvent(new Event('visibilitychange'))")
    page.wait_for_timeout(100)
    expect(button).to_be_focused()


def test_a_server_that_is_gone_is_said_and_not_taken_for_an_empty_library(page):
    page.route("**/health", lambda route: route.abort())
    page.route("**/api/**", lambda route: route.abort())
    page.reload()
    expect(page.locator("#banner")).to_contain_text("No hay conexión con el servidor")
    expect(page.locator("#documentList")).to_have_text("Cargando…")
    page.unroute_all()
    expect(page.get_by_role("button", name="Elegir archivos")).to_be_visible(timeout=8000)
    expect(page.locator("#banner")).to_be_hidden()


def test_a_model_that_is_not_running_is_explained_and_can_be_retried(page, model):
    upload_ready(page)
    model.model_status = "unreachable"
    page.reload()
    expect(page.locator("#banner")).to_contain_text("ollama serve")
    model.model_status = "ready"
    expect(page.locator("#banner")).to_be_hidden()


def test_the_language_changes_everything_on_screen(page):
    if page.locator("#sideOpen").is_visible():
        page.click("#sideOpen")
    page.select_option("#languageSelect", "en")
    expect(page.locator(".welcome h2")).to_have_text("Ask your own documents")
    expect(page.locator("#documentList")).to_have_text("No documents yet.")
    assert page.evaluate("document.documentElement.lang") == "en"


def test_nothing_overflows_sideways(page, model):
    model.reply = f"{'larguísima' * 40} fianza"
    upload_ready(page, f"{'nombre-largo-' * 10}.md", LEASE)
    ask(page)
    expect(page.locator(".answer-foot")).to_be_visible()
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")


def test_stopping_before_the_first_word_gives_the_question_back(page, model, monkeypatch):
    async def never(turns):
        await asyncio.sleep(30)
        yield ""

    monkeypatch.setattr(model, "stream", never)
    upload_ready(page)
    ask(page)
    expect(page.locator(".answer-status")).to_contain_text("Leyendo contrato.md")
    page.get_by_role("button", name="Parar").click()
    expect(page.locator("#question")).to_have_value(QUESTION)
    expect(page.locator(".question")).to_have_count(0)
    expect(page.get_by_role("button", name=re.compile("Enviar"))).to_be_enabled()


def test_it_also_works_from_another_device(page, server):
    """Without https nor localhost, browsers take away some functions."""
    page.goto(server.replace("127.0.0.1", "rag.test"))
    upload_ready(page)
    ask(page)
    expect(page.locator(".answer-foot")).to_be_visible()
    assert not page.evaluate("isSecureContext")
