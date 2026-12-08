# Selector styles

The selector is the highlight that marks the focus (keys, a game controller, the pointer) on the launcher's pages
(Theme page, Atom Manager, Games) and in Atom Settings. Pages only say *where* the focus is
(`Selector.place`); a **style** decides how the highlight gets there.

Built in:

| id      | name  | what it does |
|---------|-------|--------------|
| `fade`  | Fade  | The default. No travel: the ring fades in on the new item (settling a few px onto it) while the old one fades out round its own item, opening a little. |
| `glide` | Glide | One ring that glides from item to item on critically damped springs (Atom's selector up to 1.2). |

Pick one on the Theme page (Launcher → Selector), or with `rice.py selector NAME` (`rice.py selector` lists them).
It's `selector.style` in `~/.config/atom-plasma/settings.json`, read live: nothing restarts.

## Making your own

A style is a folder in `~/.config/atom-plasma/selectors/<id>/` (`<id>`: lowercase letters, digits, `-`; a built-in id
always means the built-in style):

```
~/.config/atom-plasma/selectors/slow-fade/
    selector.json     {"name": "Slow fade", "description": "Fade, but calmer."}
    Motion.qml        how it moves (required)
    Mark.qml          how one ring looks (optional)
```

The quickest style reuses a built-in motion with its own timing:

```qml
// Motion.qml
import Rice
SelectorFade { inMs: 180; outMs: 320; leaveTo: 14 }      // or SelectorGlide { stiffness: 14 }
```

If it doesn't load, Atom says why in the journal and falls back to Fade.

### Motion.qml: the contract

The root is an `Item` (it stays invisible). Rice `Selector` loads it and calls it:

| it gets | |
|---|---|
| `property real unit` | one design pixel on this page (sizes like "4 px off the item" are `4 * unit`) |
| `function moveTo(r, how)` | the focus went to another item. `r` = `{x, y, w, h, radius}` (the ring's box, in the page's coordinates); `how` = `"key"` or `"pointer"` (it moved there), `"jump"` (just be there, no motion), `"appear"` (show up there: it was out of sight) |
| `function follow(r, carry)` | the SAME item moved or resized (a scroll, a layout): stay on it with no animation of your own. `carry`: your other marks are round items of the same scrolling content, move them along too |
| `function hide()` | nothing has the focus |

| it gives | |
|---|---|
| `readonly property var marks` | the rings to draw: a FIXED array of objects with live `x, y, w, h, radius, opacity` (make them once, then change their properties) |
| `property var current` | the mark on the focused item (pages put extras on it, e.g. the Theme page's wallpaper name), or null |
| `readonly property bool moving` | still animating |
| `property int settle` | ms: how fast things that react to the focus follow (a Games banner's zoom) |
| `property url mark` | your own look (`Qt.resolvedUrl("Mark.qml")`), or empty for Atom's ring |

Use `Tokens.ms(n)` for durations (it follows the system animation speed; 0 = no animations) and the `Spring` type
for anything that should keep its speed when retargeted.

### Mark.qml: the look (optional)

An `Item` drawing ONE mark. It gets two properties:

- `mark`: the motion's mark (`x, y, w, h, radius, opacity`): place yourself from it.
- `look`: the layer drawing it: `part` (`"glow"`: under the page's content, `"ring"`: over it, `"both"`), `ink`
  (the ring's colour), `line` (its width), `glow`, `blur`, `spread` (the soft light), `hairline`.

Draw the glow only when `look.part !== "ring"` and the ring only when `look.part !== "glow"`.
`qml/Rice/SelectorMark.qml` is the default one to start from.
