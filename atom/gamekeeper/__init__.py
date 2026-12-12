"""Game Keeper: Atom's games package (native module `gamekeeper`, Settings > Atom > Game Keeper).

Its parts:
- The controller (bin/pad.py, unit atom-plasma-pad): the desktop from the couch, games get the pad to
  themselves; View + Menu switches the window in front between game and desktop mode.
- Tuning, this package (bin/gamekeeper, linked to ~/.local/bin/gamekeeper):
  - `gamekeeper run %command%` (a game's Steam launch options, only for games the user hands over with
    `gamekeeper adopt`): per-game tweaks from ~/.config/atom-plasma/gamekeeper.toml, evaluated against
    the Proton build the game really starts with. A game always starts: any error launches the command
    as given.
  - `gamekeeper check` (timer atom-plasma-gamekeeper, every 6 h): notices driver changes, watches
    Steam's shader caches (NVIDIA: its merged cache breaks past 4 GiB) and gives handed-over games a
    private cache, and, opt-in, keeps DW-Proton current (previous build kept for rollback) and the
    NVIDIA shader-cache environment in place.
  - A session sampler started by `run`: GPU clocks/heat/throttling, CPU load, shader compiling and
    (optionally) MangoHud fps, summarised by `gamekeeper report`.

Options: settings.json "gamekeeper" (options.py has them and their defaults); per-game profiles in the
TOML file. This package imports nothing from the rest of Atom (a game launch must never depend on it).
State ~/.local/state/rice/gamekeeper/, caches ~/.cache/rice/gamekeeper/.
"""

__version__ = "0.2.0"
