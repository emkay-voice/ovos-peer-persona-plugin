"""The PHAL plugin: while this device borrows ovos.persona, the lender's
personas are personas here too.

Only messages, never a wait (in a browser everything runs in one thread):

    ovos.peers.changed / ovos.peers.get.response   who lends ovos.persona now
    ovos.persona.list  ->  .response from the lender   which personas it has
    files in ovos-persona's personas folder, + ovos.persona.register / deregister

Each lent persona is a file ``peer-<lender>-<name>.json`` with the lent
persona's own name and this package's solver. Only files of this plugin are
ever removed (they carry ``"peer_persona"``).
"""
import json
import re
import uuid
from pathlib import Path

from ovos_bus_client.message import Message
from ovos_plugin_manager.templates.phal import PHALPlugin, PHALValidator
from ovos_utils.log import LOG

import ovos_peer_persona as P

NAME = "ovos-PHAL-plugin-peer-persona"


def personas_folder() -> Path:
    from ovos_config.locations import get_xdg_config_save_path
    return Path(get_xdg_config_save_path("ovos_persona"))


def _slug(text) -> str:
    return re.sub(r"[^a-z0-9]+", "-", str(text).casefold()).strip("-")[:40] or "x"


def definition(name: str, lender: str) -> dict:
    """The local persona for one the lender has: same name, our solver."""
    return {"name": name, "solvers": [P.SOLVER], P.SOLVER: {"persona_id": name},
            "peer_persona": {"lender": lender}}


class Validator(PHALValidator):
    @staticmethod
    def validate(config=None):
        return (config or {}).get("enabled", True) is not False


class PeerPersonaPlugin(PHALPlugin):
    validator = Validator

    def __init__(self, bus=None, config=None, folder=None):
        super().__init__(bus=bus, name=NAME, config=config or {})
        P.BUS = self.bus                     # for the solver, when it runs in this process
        self.folder = Path(folder or self.config.get("personas_path") or personas_folder())
        self.lender = None                   # the device that lends ovos.persona now
        self.online = False
        self._list_tag = None
        for topic, handler in (("ovos.peers.changed", self.handle_peers),
                               ("ovos.peers.get.response", self.handle_peers),
                               ("ovos.persona.list.response", self.handle_list),
                               ("ovos.local_only", self.handle_local_only)):
            self.bus.on(topic, handler)
        self.bus.emit(Message("ovos.peers.get"))

    # -- what peers says ----------------------------------------------------------

    def handle_peers(self, message):
        data = message.data or {}
        if "borrowing" not in data:
            return
        lender = (data.get("borrowing") or {}).get(P.NS)
        online = any(d.get("id") == lender and d.get("online") for d in data.get("devices") or [])
        came = lender != self.lender or (online and not self.online)
        self.lender, self.online = lender, bool(lender and online)
        if not lender:
            return self.sync([])
        if came and self.online:
            self._ask_list()
        # borrowed but away: the personas stay - asked, they say the lender is away

    def _ask_list(self):
        self._list_tag = uuid.uuid4().hex
        self.bus.emit(Message("ovos.persona.list", {}, {"peer_persona_list": self._list_tag}))

    def handle_list(self, message):
        ctx = message.context or {}
        if not self._list_tag or ctx.get("peer_persona_list") != self._list_tag:
            return
        if (ctx.get("peers") or {}).get("from") != self.lender:
            return                           # this device's own ovos-persona answering
        if (message.data or {}).get("ok") is False:
            return                           # the lender went away meanwhile: keep what is here
        names = [p.get("persona_id") for p in (message.data or {}).get("personas") or [] if p.get("persona_id")]
        self.sync(names)

    def handle_local_only(self, message):
        """Local only: the text of what was asked would leave the device. The
        borrowing is turned off, not paused - turned on again by hand."""
        if (message.data or {}).get("enabled") and self.lender:
            LOG.info(f"{NAME}: local only - no longer borrowing {P.NS}")
            self.bus.emit(Message("ovos.peers.borrow.update", {"ns": P.NS, "borrow": False}))

    # -- the personas here --------------------------------------------------------

    def ours(self) -> dict:
        """{file: persona name} of the personas this plugin made."""
        out = {}
        for f in self.folder.glob("peer-*.json"):
            try:
                data = json.loads(f.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            if isinstance(data, dict) and "peer_persona" in data:
                out[f] = data.get("name") or f.stem
        return out

    def sync(self, names):
        """The lender's personas as files here, and registered; the rest gone."""
        want = {self.folder / f"peer-{_slug(self.lender)}-{_slug(n)}.json": definition(n, self.lender)
                for n in names} if self.lender else {}
        for f, name in self.ours().items():
            if f not in want:
                f.unlink(missing_ok=True)
                self.bus.emit(Message("ovos.persona.deregister", {"persona_id": name}))
                LOG.info(f"{NAME}: {name} is no longer lent here")
        for f, d in want.items():
            text = json.dumps(d, indent=2, ensure_ascii=False)
            try:
                if f.exists() and f.read_text(encoding="utf-8") == text:
                    continue
                self.folder.mkdir(parents=True, exist_ok=True)
                f.write_text(text, encoding="utf-8")
            except OSError as e:
                LOG.warning(f"{NAME}: {e}")
                continue
            # right away where ovos-persona can (else from its next start)
            self.bus.emit(Message("ovos.persona.register", {"persona_id": d["name"], "persona": d}))
            LOG.info(f"{NAME}: {d['name']} is lent here")

    def shutdown(self):
        for topic, handler in (("ovos.peers.changed", self.handle_peers),
                               ("ovos.peers.get.response", self.handle_peers),
                               ("ovos.persona.list.response", self.handle_list),
                               ("ovos.local_only", self.handle_local_only)):
            self.bus.remove(topic, handler)
        super().shutdown()
