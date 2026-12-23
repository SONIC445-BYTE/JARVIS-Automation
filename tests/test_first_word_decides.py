"""Found 23 Dec 2026 while testing the supervised agent: a verb anywhere in a note
was taken for the order. "Type close the window in notepad" closed Notepad."""
from unittest import mock

import pytest

from AgentCore.intent_router import IntentRouter


@pytest.fixture(autouse=True)
def every_app_is_installed():
    with mock.patch("platform_adapters.availability.AvailabilityChecker.is_available", return_value=True):
        yield


@pytest.mark.parametrize("note", [
    "close the window", "patient will open the file tomorrow", "close the window and open the door", "save the drain output",
    "she sent it on whatsapp", "open", "relatives will search for the old report", "quit smoking advice given", "exit wound on the left side",
    "start ceftriaxone one gram", "stop aspirin and start clopidogrel", "patient in bed four is stable", "read the consent form to him",
])
@pytest.mark.parametrize("said", ["type {} in notepad", "please type {} in notepad", "write {} in notepad", "can you type {} in notepad"])
def test_a_note_is_written_whatever_words_are_in_it(note, said):
    got = IntentRouter().classify(said.format(note)).extracted_entities.get("resolved_intent")
    assert got is not None and (got.adapter, got.action, got.message) == ("text_editor", "send_message", note)


@pytest.mark.parametrize("said,adapter,action", [
    ("open notepad", "text_editor", "open_app"), ("close notepad", "text_editor", "close_app"), ("please open notepad", "text_editor", "open_app"),
    ("open whatsapp", "whatsapp_desktop", "open_app"), ("open calculator", "calculator", "open_app"),
    ("send whatsapp message to mom saying close the door", "whatsapp_desktop", "send_message"),
    ("search google for how to open a file", "google", "send_message"),
])
def test_ordinary_orders_are_unchanged(said, adapter, action):
    got = IntentRouter().classify(said).extracted_entities["resolved_intent"]
    assert (got.adapter, got.action) == (adapter, action)
