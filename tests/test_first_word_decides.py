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


@pytest.mark.parametrize("said,note", [  # review of 6899ab8b, B1 and F2
    ("type in notepad close the window", "close the window"), ("in notepad type close the window", "close the window"), ("in notepad, type close the window", "close the window"),
    ("i want you to type close the window in notepad", "close the window"), ("i'd like you to type close the window in notepad", "close the window"),
    ("kindly type close the window in notepad", "close the window"), ("type close the window in notepad for me", "close the window"),
    ("type into notepad exit wound on left side", "exit wound on left side"), ("write a note in notepad saying he is stable", "he is stable"),
    ("write a note saying he is stable in notepad", "he is stable"), ("make a note that he is stable in notepad", "he is stable"),
    ("make a note in notepad fever since monday", "fever since monday"), ("type the note is late in notepad", "the note is late"),
    ("make a note about the patient that he left against advice in notepad", "about the patient that he left against advice"),
    ("type the word notepad in notepad", "the word notepad"),
    ("note to calculate creatinine clearance tomorrow in notepad", "to calculate creatinine clearance tomorrow"),  # review of 4d375628, B2
    ("note to whatsapp the family in notepad", "to whatsapp the family"), ("type on whatsapp he said yes in notepad", "on whatsapp he said yes"),
    ("note to telegram dr roy in notepad", "to telegram dr roy"), ("type in google we found nothing in notepad", "in google we found nothing"),
    # Nothing is typed when it isn't clear what the note is: JARVIS says it didn't catch it.
    ("type he wrote it in notepad yesterday", ""), ("type in notepad", ""), ("write to notepad please", ""),
])
def test_other_ways_to_dictate(said, note):
    got = IntentRouter().classify(said).extracted_entities.get("resolved_intent")
    assert got is not None and (got.adapter, got.action, got.message) == ("text_editor", "send_message", note)


@pytest.mark.parametrize("said", ["open new tab in chrome", "open a new tab in the browser", "start new tab in chrome", "launch another new tab in chrome", "open new tab",
                                  "open up a new tab in chrome", "open me a new tab in chrome", "open a blank new tab in chrome", "open a brand new tab in chrome", "open one more new tab in chrome"])
def test_open_a_new_tab_is_not_open_chrome(said):  # review B2
    got = IntentRouter().classify(said).extracted_entities["resolved_intent"]
    assert (got.adapter, got.action) == ("browser", "new_tab")


@pytest.mark.parametrize("said", ["type he wrote it in notepad yesterday", "type hello in notepad and save it", "type hello in notepad and press enter"])
def test_it_says_why_nothing_was_typed(said):  # review of 4d375628, F3
    from AgentCore.odav_loop import ODAVLoop
    with mock.patch("platform_adapters.text_editor_adapter.TextEditorAdapter.send_message", side_effect=AssertionError("must not type")):
        got = ODAVLoop().execute(said)
    assert not got.success and "where the note ends" in got.message


@pytest.mark.parametrize("said,adapter,action", [  # review of a0b3f493, F1; main did open or close the app
    ("text mom close the door on whatsapp", "whatsapp_desktop", "send_message"), ("send open the door to mom on whatsapp", "whatsapp_desktop", "send_message"),
    ("tweet i will close the shop", "twitter", "send_message"), ("please message dad open the gate on telegram", "telegram_desktop", "send_message"),
    ("search open heart surgery on google", "google", "send_message"), ("close whatsapp", "whatsapp_desktop", "close_app"), ("open whatsapp", "whatsapp_desktop", "open_app"),
])
def test_the_words_of_a_message_or_a_search_are_not_orders(said, adapter, action):
    got = IntentRouter().classify(said).extracted_entities["resolved_intent"]
    assert (got.adapter, got.action) == (adapter, action)
