"""Ask a persona another device lends, as a persona of your own.

A tablet can't run a large model; the house can. With
ovos-PHAL-plugin-peers the house lends its ovos-persona (the `ovos.persona`
offer), and this package makes that a persona *on the device*, the OVOS way:

- **The solver** (`ovos-chat-peer-persona-plugin`, a ChatEngine): asks the
  lent persona out of band - `ovos.persona.query` -> `ovos.persona.answer`
  (OVOS-PERSONA-1 §8.5) - and takes only the lender's answer
  (`context.peers.from`), never one made on this device.
- **The PHAL plugin** (`ovos-PHAL-plugin-peer-persona`): while this device
  borrows `ovos.persona`, each persona the lender has is a persona here too -
  a file in ovos-persona's personas folder (so it is there after a restart,
  and the control panel's Personas page shows it), registered right away
  over the bus (`ovos.persona.register`) where ovos-persona can. When the
  borrowing stops, they go again. Going local only (`ovos.local_only`) stops
  the borrowing: the text of what was asked would leave the device.

The device's own ovos-persona then does the rest, as with any persona: asked
by name ("ask the house ..."), summoned, or as the default persona that
answers what nothing else on the device knew (`handle_fallback`).
"""

#: the bus the PHAL plugin runs on, for the solver when both run in one
#: process (Emkay in a browser); None: the solver connects itself (a normal
#: OVOS, where PHAL and ovos-core are separate processes)
BUS = None

SOLVER = "ovos-chat-peer-persona-plugin"
NS = "ovos.persona"
