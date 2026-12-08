# TODO

Ideas parked for later. Short on purpose; flesh out when picked up.

## Memory (plasmashell)

Measure with `tools/memory.py` (PSS+swap); the hourly log is in `~/.local/state/rice/memory.log`.

- **Check the daily climb.** Read the log after a normal day: is the growth toward ~2 GB gone?
  To compare, run one day with `ATOM_KEEP_THP=1`.
- **Merge the Glimpse band and strip into one window** (~48 MB). Wait until the voice work on
  `plasmoids/com.viviatech.glimpse/contents/ui/main.qml` has landed.
- **Replace Panel Colorizer with Atom's own glass** (~100 MB, its helper processes). Several days of work.
- **Basic render loop (one render thread for all windows)** (~260 MB). Needs an A/B test by eye
  at 144/160 Hz for smoothness.

## Known test failures (they also fail on the base code)

- Nested tests: tray (3 checks), cover (4) and one launcher-wheel check.
- After Esc, keyboard focus doesn't go back to an app on another screen.
