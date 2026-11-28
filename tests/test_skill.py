"""The photo box skill (alexa\\), run with the real ask-sdk against the real listener's server."""
import importlib
import json
import sys
import threading
import uuid
from pathlib import Path

import pytest

import listen

ALEXA = Path(__file__).resolve().parent.parent / "alexa"


@pytest.fixture
def server():
    got = []
    speech = {"text": "Showing Evie."}

    def handle(body):
        got.append(body)
        return "started", speech["text"]
    srv = listen.make_server("sesame", handle, port=0)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_address[1]}", got, speech
    srv.shutdown()
    srv.server_close()


@pytest.fixture
def skill(server, monkeypatch):
    monkeypatch.syspath_prepend(str(ALEXA))
    for m in ("lambda_function", "skill_settings"):
        sys.modules.pop(m, None)
    mod = importlib.import_module("lambda_function")
    url, _, _ = server
    monkeypatch.setattr(mod, "PHOTO_URL", url + listen.PREFIX)  # through Funnel's path, as for real
    monkeypatch.setattr(mod, "PHOTO_KEY", "sesame")
    yield mod
    for m in ("lambda_function", "skill_settings"):
        sys.modules.pop(m, None)


def envelope(request, new=True):
    return {
        "version": "1.0",
        "session": {"new": new, "sessionId": "amzn1.echo-api.session.x", "application": {"applicationId": "app"},
                    "attributes": {}, "user": {"userId": "user"}},
        "context": {"System": {"application": {"applicationId": "app"}, "user": {"userId": "user"},
                               "device": {"deviceId": "amzn1.ask.device.X", "supportedInterfaces": {}},
                               "apiEndpoint": "https://api.amazonalexa.com"}},
        "request": dict(request, requestId=f"req-{uuid.uuid4()}", timestamp="2026-11-27T19:00:00Z", locale="en-GB"),
    }


def ask(skill, intent, query=None, new=True):
    slots = {"query": {"name": "query", "value": query}} if query is not None else {}
    out = skill.lambda_handler(envelope({"type": "IntentRequest", "intent": {
        "name": intent, "confirmationStatus": "NONE", "slots": slots}}, new), None)
    return out["response"]


def spoken(resp):
    return (resp.get("outputSpeech") or {}).get("ssml", "")


def model():
    return json.loads((ALEXA / "interaction_model.json").read_text(encoding="utf-8"))["interactionModel"]["languageModel"]


def test_the_model_is_photo_box_and_every_intent_has_a_handler():
    m = model()
    assert m["invocationName"] == "photo box"
    import ast
    src = (ALEXA / "lambda_function.py").read_text(encoding="utf-8")
    intents = ast.literal_eval(src.split("INTENTS = ", 1)[1].split("\n\n", 1)[0])
    custom = {i["name"] for i in m["intents"] if not i["name"].startswith("AMAZON.")}
    assert custom == set(intents), "each of the model's own intents goes to the PC, and only those"
    assert set(intents.values()) == {"open", "show", "play", "who", "stop"}, "the listener's intents"
    seen = {}
    for i in m["intents"]:
        for s in i["samples"]:
            assert s not in seen, f"{s!r} is in {seen.get(s)} and {i['name']}"
            seen[s] = i["name"]
            for slot in i.get("slots", []):
                assert slot == {"name": "query", "type": "AMAZON.SearchQuery"}
                assert s.strip() != "{query}", "a SearchQuery needs words around it"


def test_the_skill_says_the_same_help_as_the_listener(skill):
    assert skill.HELP == listen.HELP


def test_open_starts_the_show_and_says_what_the_pc_said(skill, server):
    _, got, speech = server
    speech["text"] = "Here are your photos."
    resp = skill.lambda_handler(envelope({"type": "LaunchRequest"}), None)["response"]
    assert got == [{"intent": "open", "value": ""}]
    assert "Here are your photos." in spoken(resp) and resp["shouldEndSession"] is True


def test_show_sends_the_words_heard_and_escapes_the_reply(skill, server):
    _, got, speech = server
    speech["text"] = "Showing Evie & Bear."
    resp = ask(skill, "ShowIntent", "Evie and Bear")
    assert got == [{"intent": "show", "value": "Evie and Bear"}]
    assert "Showing Evie &amp; Bear." in spoken(resp)


@pytest.mark.parametrize("intent, sent", [("PlayIntent", "play"), ("WhoIntent", "who"),
                                          ("StopShowIntent", "stop"), ("OpenIntent", "open")])
def test_each_intent_reaches_the_pc(skill, server, intent, sent):
    _, got, _ = server
    ask(skill, intent, "Christmas" if intent == "PlayIntent" else None)
    assert got[0]["intent"] == sent


def test_ask_photo_box_to_stop_ends_the_show_but_stop_mid_conversation_does_not(skill, server):
    _, got, _ = server
    ask(skill, "AMAZON.StopIntent", new=True)
    assert got == [{"intent": "stop", "value": ""}]
    resp = ask(skill, "AMAZON.StopIntent", new=False)
    assert len(got) == 1 and resp["shouldEndSession"] is True
    ask(skill, "AMAZON.CancelIntent")
    assert len(got) == 1


def test_help_and_fallback_stay_on_the_skill_and_keep_listening(skill, server):
    _, got, _ = server
    resp = ask(skill, "AMAZON.HelpIntent")
    assert "Say open" in spoken(resp) and resp["shouldEndSession"] is False
    resp = ask(skill, "AMAZON.FallbackIntent")
    assert "didn't catch" in spoken(resp) and resp["shouldEndSession"] is False
    assert got == []


def test_a_wrong_key_and_a_pc_that_is_off_say_so(skill, monkeypatch):
    monkeypatch.setattr(skill, "PHOTO_KEY", "wrong")
    assert "didn't accept the key" in spoken(ask(skill, "WhoIntent"))
    monkeypatch.setattr(skill, "PHOTO_URL", "http://127.0.0.1:1/256bit7")
    assert "isn't answering" in spoken(ask(skill, "WhoIntent"))


def test_the_settings_in_the_repo_are_placeholders():
    text = (ALEXA / "skill_settings.py").read_text(encoding="utf-8")
    assert 'PHOTO_URL = "https://YOUR-PC.YOUR-TAILNET.ts.net/256bit7"' in text
    assert 'PHOTO_KEY = "PASTE-YOUR-KEY-HERE"' in text
