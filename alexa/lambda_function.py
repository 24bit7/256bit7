"""
photo box - the Alexa skill for 256bit7.

"Alexa, open photo box"                     the show, as the screensaver runs it
"Alexa, ask photo box to show <name>"       someone's photos ("Evie", "Evie and Bear") or one of your rules
"Alexa, ask photo box to play <profile>"    the show with one of your profiles
"Alexa, ask photo box who's this"           who's on screen, and when it was taken
"Alexa, ask photo box to stop"              ends the show

The words go to 256bit7 on your PC, with your key, and 256bit7 matches them against your own
people, rules and profiles, so no names live in the skill. Alexa then says what 256bit7 said:
"Showing Evie.", "I couldn't find anyone or anything called Evan.", "That's Evie and Bear, August 2019."

In the Code tab of an Alexa-hosted (Python) skill: create skill_settings.py next to this file and
fill in your address and key there, then paste this file over lambda_function.py, Save and Deploy.
Your address and key live only in skill_settings.py, so this file can be shown or shared safely.
"""

import json
import logging
import urllib.error
import urllib.request
from xml.sax.saxutils import escape

import ask_sdk_core.utils as ask_utils
from ask_sdk_core.dispatch_components import AbstractExceptionHandler, AbstractRequestHandler
from ask_sdk_core.skill_builder import SkillBuilder

from skill_settings import PHOTO_KEY, PHOTO_URL   # your address and key

TIMEOUT = 6   # seconds; Alexa gives the whole skill about eight
# the same words as the listener's HELP (listen.py), so help works with the PC off too
HELP = ("Say open, to start the show. Show, then a name, for someone's photos or one of your rules. "
        "Play, then a profile. Who's this, for who's on screen. Or stop.")
NOT_CAUGHT = "Sorry, I didn't catch that. Say help to hear what I can do."
NOT_ANSWERING = "256bit7 isn't answering. Is the PC on?"
WRONG_KEY = "256bit7 didn't accept the key. Check the key in the skill matches the one in 256bit7."
INTENTS = {"OpenIntent": "open", "ShowIntent": "show", "PlayIntent": "play", "WhoIntent": "who",
           "StopShowIntent": "stop"}

log = logging.getLogger(__name__)
log.setLevel(logging.INFO)


def send(intent, value=""):
    """Sends one command to 256bit7. Returns what Alexa should say."""
    body = json.dumps({"intent": intent, "value": value}).encode("utf-8")
    req = urllib.request.Request(PHOTO_URL.rstrip("/") + "/command", data=body, method="POST",
                                 headers={"Content-Type": "application/json", "X-256bit7-Key": PHOTO_KEY})
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
            return json.loads(r.read()).get("speech") or NOT_ANSWERING
    except urllib.error.HTTPError as e:
        log.info("256bit7 replied HTTP %s", e.code)
        return WRONG_KEY if e.code == 401 else NOT_ANSWERING
    except Exception as e:
        log.info("256bit7 unreachable: %s", e)
        return NOT_ANSWERING


def say(handler_input, speech, listen=False):
    builder = handler_input.response_builder.speak(escape(speech))
    return builder.set_should_end_session(not listen).response


class LaunchHandler(AbstractRequestHandler):
    """"Alexa, open photo box": the show starts straight away, no question first."""
    def can_handle(self, handler_input):
        return ask_utils.is_request_type("LaunchRequest")(handler_input)

    def handle(self, handler_input):
        return say(handler_input, send("open"))


class CommandHandler(AbstractRequestHandler):
    def can_handle(self, handler_input):
        return any(ask_utils.is_intent_name(name)(handler_input) for name in INTENTS)

    def handle(self, handler_input):
        intent = INTENTS[ask_utils.get_intent_name(handler_input)]
        return say(handler_input, send(intent, ask_utils.get_slot_value(handler_input, "query") or ""))


class StopHandler(AbstractRequestHandler):
    """
    "Alexa, ask photo box to stop" arrives as Amazon's own Stop, and ends the show. A stop said in
    the middle of a conversation (after help, say) only ends the conversation, and leaves the show on.
    """
    def can_handle(self, handler_input):
        return any(ask_utils.is_intent_name(name)(handler_input)
                   for name in ("AMAZON.StopIntent", "AMAZON.CancelIntent", "AMAZON.NavigateHomeIntent"))

    def handle(self, handler_input):
        session = handler_input.request_envelope.session
        if ask_utils.is_intent_name("AMAZON.StopIntent")(handler_input) and (session is None or session.new):
            return say(handler_input, send("stop"))
        return handler_input.response_builder.set_should_end_session(True).response


class HelpHandler(AbstractRequestHandler):
    def can_handle(self, handler_input):
        return ask_utils.is_intent_name("AMAZON.HelpIntent")(handler_input)

    def handle(self, handler_input):
        return say(handler_input, HELP, listen=True)


class FallbackHandler(AbstractRequestHandler):
    def can_handle(self, handler_input):
        return ask_utils.is_intent_name("AMAZON.FallbackIntent")(handler_input)

    def handle(self, handler_input):
        return say(handler_input, NOT_CAUGHT, listen=True)


class SessionEndedHandler(AbstractRequestHandler):
    def can_handle(self, handler_input):
        return ask_utils.is_request_type("SessionEndedRequest")(handler_input)

    def handle(self, handler_input):
        return handler_input.response_builder.response


class ErrorHandler(AbstractExceptionHandler):
    def can_handle(self, handler_input, exception):
        return True

    def handle(self, handler_input, exception):
        log.error(exception, exc_info=True)
        return say(handler_input, "Sorry, something went wrong in the skill.")


sb = SkillBuilder()
for handler in (LaunchHandler(), CommandHandler(), StopHandler(), HelpHandler(), FallbackHandler(),
                SessionEndedHandler()):
    sb.add_request_handler(handler)
sb.add_exception_handler(ErrorHandler())

lambda_handler = sb.lambda_handler()
