# <img src='https://raw.githubusercontent.com/emkay-voice/ovos-peer-persona-plugin/main/icon.png' card_color='#000000' width='50' height='50' style='vertical-align:bottom'/> Peer persona – a persona another device lends, as your own

A tablet can't run a large model; the house can. With
[ovos-PHAL-plugin-peers](https://github.com/emkay-voice/ovos-PHAL-plugin-peers)
a device lends its [ovos-persona](https://github.com/OpenVoiceOS/ovos-persona)
to the others on the LAN (the `ovos.persona` offer). This package makes a
lent persona **a persona on the borrowing device**, the OVOS way – so the
device's own ovos-persona uses it like any other: asked by name, summoned,
shown on the control panel's Personas page, or as the default persona that
answers what nothing else on the device knew.

Each device keeps thinking for itself. Only what goes to the persona leaves
the device – the text of the question, to the lender, on your own network.

Made for [Emkay](https://github.com/emkay-voice/emkay) and
[Emkay Home](https://github.com/emkay-voice/emkay-home), and works on any
OpenVoiceOS with peers and ovos-persona.

## What's in it

- **A solver** for ovos-persona, `ovos-chat-peer-persona-plugin` (a
  ChatEngine): asks the lent persona out of band – `ovos.persona.query` →
  `ovos.persona.answer`, [OVOS-PERSONA-1](https://github.com/OpenVoiceOS/ovos-persona) §8.5 –
  and takes only the lender's answer (`context.peers.from`), never one made on
  the device itself.
- **A PHAL plugin**, `ovos-PHAL-plugin-peer-persona`: while the device
  borrows `ovos.persona`, each persona the lender has becomes a persona here –
  a file `peer-<lender>-<name>.json` in ovos-persona's personas folder (so it
  is there after a restart, and the control panel shows it), registered right
  away with `ovos.persona.register` where ovos-persona can. When the borrowing
  stops, they go again (only files this plugin made are ever removed).

```json
{"name": "Emkay Home",
 "solvers": ["ovos-chat-peer-persona-plugin"],
 "ovos-chat-peer-persona-plugin": {"persona_id": "Emkay Home"},
 "peer_persona": {"lender": "<device id>"}}
```

## Turning it on

The text of what is asked leaves the device, so `ovos.persona` is an
**opt-in** offer in peers: nothing is borrowed until it is turned on – peers'
control-panel page, or `ovos.peers.borrow.update {"ns": "ovos.persona",
"borrow": true}` (in Emkay: *Where should Emkay think?* → *Ask the house's
assistant when I don't know*). **Local only** (`ovos.local_only`, e.g. from
Guardian) turns the borrowing off again.

For the lent persona to answer what nothing else on the device knew, make it
the default persona and let it handle the fallback (ovos-persona's own
settings, in mycroft.conf):

```json
{"intents": {"persona": {"default_persona": "Emkay Home", "handle_fallback": true}}}
```

ovos-persona's `persona-low` stage then comes before the low fallbacks. While
nothing is lent, the default persona isn't there and the utterance goes on to
the fallbacks as before.

## Good to know

- **Stateless:** out of band, the lender gets only the question, not the
  conversation before it.
- **A persona of the same name:** this device's own ovos-persona has the lent
  persona's name, so it gets the solver's question too; the solver
  recognises its own question come round again and doesn't ask twice.
- **In one process** (Emkay in a browser) the solver uses the PHAL plugin's
  bus; on a normal OVOS, where PHAL and ovos-core are separate processes, it
  connects to the bus itself.

## Questions and ideas

Ask, share an idea or show what you made in [Emkay's discussions](https://github.com/orgs/emkay-voice/discussions) – reading needs no account. Something that doesn't work goes in this repo's [issues](https://github.com/emkay-voice/ovos-peer-persona-plugin/issues).

## License

Apache-2.0. Made by [emkay-voice](https://github.com/emkay-voice), maintained
by Andreas Lorensen.
