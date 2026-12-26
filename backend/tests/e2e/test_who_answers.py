"""Choosing the model that answers, on this computer or outside it."""

import pytest
from playwright.sync_api import expect

from app.answering.llm import ModelError, Usage
from tests.e2e.steps import QUESTION, ask, open_side, upload_ready

KEY = "sk-a-secret-of-the-tests-1234"
REPLY = "La fianza es de dos mensualidades."


@pytest.fixture(autouse=True)
def reply(model):
    model.reply = REPLY


def open_settings(page, provider: str) -> None:
    page.click("#modelButton")
    page.get_by_role("menuitem", name="Proveedores y claves").click()
    page.select_option("#providerSelect", provider)


def use_deepseek(page) -> None:
    open_settings(page, "deepseek")
    page.fill("#providerKey", KEY)
    page.keyboard.press("Enter")
    expect(page.locator("#providerBody")).to_contain_text("Guardada, termina en 1234")
    page.click("#providerUse")
    expect(page.locator("#providerDialog")).to_be_hidden()


def test_another_local_model_is_two_touches_away(page, model):
    model.installed = ("qwen2.5:7b", "llama3.2:3b")
    upload_ready(page)
    page.click("#modelButton")
    page.get_by_role("menuitemradio", name="llama3.2:3b Ollama").click()
    expect(page.locator("#modelButton")).to_have_text("llama3.2:3b")
    expect(page.locator("#composerHint")).to_have_text("Tu pregunta no sale de este ordenador")
    ask(page)
    expect(page.locator(".answer-foot")).to_contain_text("llama3.2:3b (Ollama)")
    assert model.connections[-1].model == "llama3.2:3b"
    page.reload()
    expect(page.locator("#modelButton")).to_have_text("llama3.2:3b")


def test_nothing_goes_outside_before_the_user_accepts(page, model):
    upload_ready(page)
    use_deepseek(page)
    expect(page.locator("#composerHint")).to_contain_text("se envían a DeepSeek (api.deepseek.com)")
    ask(page)
    dialog = page.locator("#confirmDialog")
    expect(dialog).to_contain_text("¿Enviar tus preguntas a DeepSeek (api.deepseek.com)?")
    dialog.get_by_role("button", name="Cancelar").click()
    expect(page.locator("#question")).to_have_value(QUESTION)
    expect(page.locator(".question")).to_have_count(0)
    assert model.calls == []

    page.click("#sendButton")
    dialog.get_by_role("button", name="Permitir y enviar").click()
    expect(page.locator(".answer-foot")).to_contain_text(
        "deepseek-flash (DeepSeek, api.deepseek.com)"
    )
    ask(page, "¿Y cuándo se devuelve la fianza?")
    expect(page.locator(".answer-foot")).to_have_count(2)


def test_an_old_chat_says_who_answered_each_message(page, model):
    model.usage = Usage(1284, 31)
    upload_ready(page)
    ask(page)
    expect(page.locator(".answer-foot")).to_have_count(1)
    use_deepseek(page)
    ask(page)
    page.click("#confirmButton")
    expect(page.locator(".answer-foot")).to_have_count(2)
    page.reload()
    open_side(page)
    page.locator("#chatList .row-main").click()
    feet = page.locator(".answer-foot")
    expect(feet.nth(0)).to_contain_text("qwen2.5:7b (Ollama)")
    expect(feet.nth(1)).to_contain_text("deepseek-flash (DeepSeek, api.deepseek.com)")
    expect(feet.nth(1)).to_contain_text("1284 tokens leídos y 31 escritos")


def test_an_error_of_the_provider_is_explained_and_keeps_the_question(page, model):
    upload_ready(page)
    use_deepseek(page)
    model.error = ModelError("no_credit", "")
    ask(page)
    page.click("#confirmButton")
    note = page.locator(".note[data-tone=error]")
    expect(note).to_contain_text("La cuenta de DeepSeek no tiene saldo")
    expect(page.locator(".question")).to_have_text(QUESTION)

    model.error = None
    page.click("#modelButton")
    page.get_by_role("menuitemradio", name="qwen2.5:7b Ollama").click()
    note.get_by_role("button", name="Reintentar").click()
    expect(page.locator(".answer-foot")).to_contain_text("qwen2.5:7b (Ollama)")


def test_a_permission_withdrawn_elsewhere_is_asked_again(page, model):
    upload_ready(page)
    use_deepseek(page)
    ask(page)
    page.click("#confirmButton")
    expect(page.locator(".answer-foot")).to_have_count(1)
    page.evaluate("fetch('/api/providers/deepseek/consent', { method: 'DELETE' })")
    ask(page, "¿Y cuándo se devuelve la fianza?")
    note = page.locator(".note[data-tone=error]")
    expect(note).to_contain_text("Falta que aceptes")
    assert len(model.calls) == 1
    note.get_by_role("button", name="Reintentar").click()
    page.click("#confirmButton")
    expect(page.locator(".answer-foot")).to_have_count(2)


def test_an_answer_that_does_not_fit_says_so(page, model):
    model.usage = Usage(1284, 8000, is_cut=True)
    upload_ready(page)
    ask(page)
    expect(page.locator(".answer .note")).to_contain_text("puede faltar el final")


def test_a_key_is_never_shown_and_can_be_tested_changed_and_deleted(page, model, models):
    model.usage = Usage(10, 2)
    open_settings(page, "deepseek")
    page.fill("#providerKey", KEY)
    page.keyboard.press("Enter")
    body = page.locator("#providerBody")
    expect(body).to_contain_text("Guardada, termina en 1234")
    assert KEY not in page.content()
    assert KEY not in page.evaluate("JSON.stringify(localStorage)")
    page.click("#providerTest")
    expect(page.locator("#providerStatus")).to_have_text("Funciona. La prueba gastó 12 tokens.")
    body.get_by_role("button", name="Cambiar").click()
    expect(page.locator("#providerKey")).to_be_focused()
    expect(page.locator("#providerKey")).to_have_value("")
    page.fill("#providerKey", "sk-another-secret-5678")
    page.keyboard.press("Enter")
    expect(body).to_contain_text("Guardada, termina en 5678")
    body.get_by_role("button", name="Borrar").click()
    expect(page.locator("#providerKey")).to_be_visible()
    assert models.vault.keys == {}


def test_the_list_works_with_the_keyboard(page, model):
    model.installed = ("qwen2.5:7b", "llama3.2:3b")
    button = page.locator("#modelButton")
    button.focus()
    page.keyboard.press("Enter")
    expect(page.get_by_role("menuitemradio", name="qwen2.5:7b Ollama")).to_be_focused()
    page.keyboard.press("Escape")
    expect(page.locator("#modelMenu")).to_be_hidden()
    expect(button).to_be_focused()
    page.keyboard.press("Enter")
    expect(page.get_by_role("menuitemradio", name="llama3.2:3b Ollama")).to_be_visible()
    page.keyboard.press("ArrowDown")
    page.keyboard.press("Enter")
    expect(button).to_have_text("llama3.2:3b")
    expect(page.locator("#question")).to_be_focused()


def test_without_ollama_another_provider_answers_without_the_warning(page, model):
    model.error = ModelError("model_unreachable", "")
    page.reload()
    banner = page.locator("#banner")
    expect(banner).to_contain_text("ollama serve")
    model.error = None
    banner.get_by_role("button", name="Usar otro modelo").click()
    page.select_option("#providerSelect", "deepseek")
    page.fill("#providerKey", KEY)
    page.keyboard.press("Enter")
    expect(page.locator("#providerBody")).to_contain_text("termina en 1234")
    model.error = ModelError("model_unreachable", "")
    page.click("#providerUse")
    expect(banner).to_be_hidden()
