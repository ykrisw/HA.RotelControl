# Upstream and modifications

The Rotel protocol and media-player implementation are based on k4Mr3's
[Rotel-RA-1572](https://github.com/k4Mr3/Rotel-RA-1572) at commit
`a6eb373cd404fa420abaa728d909c3f9774649fc`. The upstream repository contains
the Apache License 2.0 and has no separate NOTICE file. The installed
component carries the license and its attribution notice.

The supplied source reference matches upstream's `__init__.py`,
`manifest.json`, and `services.yaml`. The reference `media_player.py` adds a
modification notice, changes the source ordering and labels, and deduplicates
the display list.

- `protocol.py` retains the source ordering, source aliases, ASCII commands
  and telemetry fields. It replaces split TCP connections, write retries,
  unframed reads and optimistic state with a supervised single stream,
  framed replies, explicit confirmations and read-only resynchronization.
- `media_player.py` adapts the upstream player to HA config entries and
  registry-backed entities. The standard media player exposes the controls in
  the reference panel. The upstream extra device attributes are read when
  available. Upstream YAML configuration, playback controls, diagnostic and
  maintenance services are outside the panel's control surface.
- `frontend/panel.js` implements the supplied panel design with HA icons
  and native HTML controls. The button-card 7.1.1 release was used only to
  render the reference in an isolated comparison. Neither its code nor the
  supplied reference archive is distributed here.
