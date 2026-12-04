"""A tablet borrowing the house's persona through the real peers exchange,
with the real ovos-persona on the tablet too - which, having a persona of the
same name, answers the solver's own question as well."""
import json
import time

import pytest
from ovos_bus_client.message import Message
from ovos_utils.fakebus import FakeBus

import ovos_peer_persona as P
from ovos_peer_persona import chat
from ovos_peer_persona.phal import PeerPersonaPlugin
from ovos_phal_plugin_peers import offers as O
from ovos_phal_plugin_peers.exchange import Exchange
from ovos_phal_plugin_peers.link import loopback


class Bus(FakeBus):
    def __init__(self):
        super().__init__()
        self.sent = []

    def emit(self, message):
        self.sent.append(message)
        super().emit(message)

    def all(self, t):
        return [m for m in self.sent if m.msg_type == t]


class HousePersona:
    """The house's ovos-persona, out of band (OVOS-PERSONA-1 §8.5/§8.7)."""

    def __init__(self, bus):
        self.bus, self.asked, self.answer = bus, [], "Leek and potato soup. It is warm and simple."
        bus.on("ovos.persona.query", self.query)
        bus.on("ovos.persona.list", lambda m: bus.emit(m.reply(
            "ovos.persona.list.response", {"personas": [{"persona_id": "Emkay Home", "name": "Emkay Home"}]})))

    def query(self, m):
        self.asked.append(m)
        ok = m.data.get("persona_id") == "Emkay Home"
        self.bus.emit(m.reply("ovos.persona.answer", {"persona_id": m.data.get("persona_id"),
                                                      "response": self.answer if ok else None}))


class Setup:
    def __init__(self, folder, borrow=True):
        self.house_bus, self.tab_bus = Bus(), Bus()
        self.persona = HousePersona(self.house_bus)
        self.borrow = {"enabled": borrow}
        self.house = Exchange(self.house_bus, "house", "Emkay Home",
                              offers={P.NS: O.clean("ovos.persona")})
        self.tab = Exchange(self.tab_bus, "tab", "Bedroom tablet", kind="browser",
                            borrow=lambda ns: self.borrow, changed=self.changed)
        self.tab_bus.on("ovos.peers.get", lambda m: self.tab_bus.emit(m.response(self.tab.status())))
        self.tab_bus.on("ovos.peers.borrow.update", self.borrow_update)
        self.plugin = PeerPersonaPlugin(bus=self.tab_bus, config={}, folder=folder)

    def changed(self):
        self.tab_bus.emit(Message("ovos.peers.changed", self.tab.status()))

    def borrow_update(self, m):
        self.borrow = {"enabled": bool(m.data.get("borrow"))}
        self.tab.recompute()

    def connect(self):
        to_house, to_tab = loopback("tab", "house")
        self.house.add_link(to_tab)
        self.tab.add_link(to_house)
        return to_house

    def close(self):
        self.house.close()
        self.tab.close()


@pytest.fixture
def s(tmp_path):
    s = Setup(tmp_path)
    yield s
    s.close()
    P.BUS = None


def files(folder):
    return {f.name: json.loads(f.read_text()) for f in folder.glob("*.json")}


def test_a_lent_persona_becomes_one_here(s, tmp_path):
    s.connect()
    got = files(tmp_path)
    assert list(got) == ["peer-house-emkay-home.json"]
    d = got["peer-house-emkay-home.json"]
    assert d["name"] == "Emkay Home" and d["solvers"] == [P.SOLVER]
    assert d[P.SOLVER] == {"persona_id": "Emkay Home"}
    assert s.tab_bus.all("ovos.persona.register")[-1].data["persona_id"] == "Emkay Home"


def test_not_borrowed_nothing_here(tmp_path):
    s = Setup(tmp_path, borrow=None)
    s.borrow = {}                                # the offer is opt-in: nothing until turned on
    s.connect()
    assert files(tmp_path) == {}
    s.borrow = {"enabled": True}
    s.tab.recompute()
    assert list(files(tmp_path)) == ["peer-house-emkay-home.json"]
    s.close()


def test_stop_borrowing_removes_only_ours(s, tmp_path):
    (tmp_path / "Mine.json").write_text(json.dumps({"name": "Mine", "solvers": ["x"]}))
    s.connect()
    s.tab_bus.emit(Message("ovos.peers.borrow.update", {"ns": P.NS, "borrow": False}))
    assert list(files(tmp_path)) == ["Mine.json"]
    assert s.tab_bus.all("ovos.persona.deregister")[-1].data["persona_id"] == "Emkay Home"


def test_local_only_stops_borrowing(s, tmp_path):
    s.connect()
    s.tab_bus.emit(Message("ovos.local_only", {"enabled": True}))
    assert s.borrow == {"enabled": False} and s.tab.borrowed == {}
    assert files(tmp_path) == {}


def test_the_solver_asks_the_lender(s):
    s.connect()
    engine = chat.PeerPersonaChat(config={"persona_id": "Emkay Home"})
    from ovos_plugin_manager.templates.agents import AgentMessage, MessageRole
    answer = engine.continue_chat([AgentMessage(MessageRole.USER, "What can I cook with leeks?")])
    assert answer.content.startswith("Leek and potato soup.")
    assert s.persona.asked[-1].data["utterance"] == "What can I cook with leeks?"


def test_the_real_ovos_persona_here_answers_from_the_house(s, tmp_path):
    """ovos-persona on the tablet, loading the file the plugin wrote: asked
    out of band (it also has a persona called Emkay Home, so it gets the
    solver's own question too - and must not ask round in circles)."""
    from ovos_persona import PersonaService
    s.connect()
    svc = PersonaService(bus=s.tab_bus, config={"personas_path": str(tmp_path), "ignore_plugin_personas": True})
    assert "Emkay Home" in svc.personas
    t = time.time()
    answer = "".join(svc.query("What can I cook with leeks?", "Emkay Home"))
    assert "Leek and potato soup" in answer
    assert len(s.persona.asked) == 1                 # asked the house once, no loop
    assert time.time() - t < 5


def test_house_away_gives_no_answer_quickly(s):
    s.tab.learn("house", "Emkay Home", "ovos", [O.public(O.clean("ovos.persona"))])
    engine = chat.PeerPersonaChat(config={"persona_id": "Emkay Home"})
    from ovos_plugin_manager.templates.agents import AgentMessage, MessageRole
    t = time.time()
    assert engine.continue_chat([AgentMessage(MessageRole.USER, "hi")]).content == ""
    assert time.time() - t < 2
