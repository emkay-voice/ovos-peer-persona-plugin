"""The solver: ask a persona another device lends (ovos.persona.query)."""
import threading
import uuid
from typing import List, Optional

from ovos_bus_client.message import Message
from ovos_plugin_manager.templates.agents import AgentMessage, ChatEngine, MessageRole
from ovos_utils.log import LOG

import ovos_peer_persona as P

#: the lender's model may think a while; peers' own limit for the offer is 30 s
TIMEOUT = 32
_own_bus = None
_own_lock = threading.Lock()
#: what is being asked now: the local persona has the lent persona's name, so
#: this device's own ovos-persona answers our ovos.persona.query too - by
#: asking this solver again. That second ask is skipped, not sent on.
_asking = set()
_asking_lock = threading.Lock()


def bus():
    """The PHAL plugin's bus when it runs in this process, else one of our own."""
    global _own_bus
    if P.BUS is not None:
        return P.BUS
    with _own_lock:
        if _own_bus is None:
            from ovos_bus_client import MessageBusClient
            _own_bus = MessageBusClient()
            _own_bus.run_in_thread()
            _own_bus.connected_event.wait(10)
        return _own_bus


def ask(persona_id: str, utterance: str, timeout: float = TIMEOUT, context: dict = None) -> Optional[dict]:
    """Ask the lent persona; its ovos.persona.answer data, or None when no
    answer came from a lender in time. Peers' own answer when the lender is
    away ({"ok": false, "error"}) comes marked as the lender's too."""
    key = (persona_id.casefold(), utterance)
    with _asking_lock:
        if key in _asking:
            return None             # our own question, come round again: not sent on
        _asking.add(key)
    try:
        return _ask(persona_id, utterance, timeout, context)
    finally:
        with _asking_lock:
            _asking.discard(key)


def _ask(persona_id, utterance, timeout, context):
    b = bus()
    tag = uuid.uuid4().hex
    got = {}
    done = threading.Event()

    def on_answer(m):
        ctx = m.context or {}
        if ctx.get("peer_persona") == tag and (ctx.get("peers") or {}).get("from"):
            got["data"] = m.data or {}
            done.set()

    b.on("ovos.persona.answer", on_answer)
    try:
        ctx = dict(context or {})
        ctx["peer_persona"] = tag
        b.emit(Message("ovos.persona.query", {"persona_id": persona_id, "utterance": utterance}, ctx))
        done.wait(timeout)
    finally:
        b.remove("ovos.persona.answer", on_answer)
    return got.get("data")


class PeerPersonaChat(ChatEngine):
    """config: persona_id (the lender's persona), timeout (seconds)."""

    def continue_chat(self, messages: List[AgentMessage], session_id: str = "default",
                      lang: Optional[str] = None, units: Optional[str] = None,
                      tools=None) -> AgentMessage:
        # out of band is stateless: the question is the last thing said
        utterance = next((m.content for m in reversed(messages) if m.role == MessageRole.USER), "")
        persona_id = self.config.get("persona_id") or ""
        answer = None
        if utterance and persona_id:
            data = ask(persona_id, utterance, float(self.config.get("timeout") or TIMEOUT)) or {}
            if data.get("ok") is False:
                LOG.info(f"{P.SOLVER}: {(data.get('error') or {}).get('code')} asking {persona_id}")
            answer = data.get("response")
        # no answer: ovos-persona tries the next solver, or says it couldn't
        return AgentMessage(MessageRole.ASSISTANT, answer or "")
