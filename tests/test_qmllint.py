"""qmllint over the shell's QML, for the mistakes that break a component at load time (a missing required
property, a syntax error, a duplicate binding...): plasmashell only logs those, and a widget or the whole
launcher silently doesn't show. Fast (a few seconds); style warnings (unqualified access...) aren't failures."""
import re
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
# Qt 6's (a bare `qmllint` on PATH may be Qt 5's, which knows none of this and checks nothing)
QMLLINT = next((c for c in ("/usr/lib/qt6/bin/qmllint", "/usr/lib64/qt6/bin/qmllint", shutil.which("qmllint6"), shutil.which("qmllint-qt6"))
                if c and Path(c).exists()), None)
# the categories that are errors; everything else is off (--only-explicit-categories)
ERRORS = ["syntax", "required", "signal-handler-parameters", "duplicate-property-binding", "read-only-property",
          "alias-cycle", "inheritance-cycle", "duplicated-name"]


@unittest.skipUnless(QMLLINT, "needs qmllint (qt6-declarative)")
class QmlLint(unittest.TestCase):
    def test_no_load_errors(self):
        files = subprocess.run(["git", "ls-files", "plasmoids/*.qml", "qml/*.qml", "lnf/*.qml", "modules/*.qml"], cwd=ROOT,
                               capture_output=True, text=True, check=True).stdout.split()
        self.assertTrue(files)
        mod_qml_args = []
        for qdir in sorted((ROOT / "modules").glob("*/qml")):
            if qdir.is_dir():
                mod_qml_args += ["-I", str(qdir.relative_to(ROOT))]
        cmd = [QMLLINT, "-I", "qml", "-I", "qml/AtomSettings/skin", *mod_qml_args,
               "-I", str(Path.home() / ".local/lib/qt6/qml"),
               "-I", "/usr/lib/qt6/qml", "--only-explicit-categories"]
        for c in ERRORS:
            cmd += [f"--{c}", "error"]
        out = subprocess.run(cmd + files, cwd=ROOT, capture_output=True, text=True, timeout=300)
        text = out.stdout + out.stderr
        self.assertNotIn("Unknown option", text)            # (a qmllint too old for these options)
        errors = [l for l in text.splitlines() if l.startswith("Error")]
        self.assertEqual(errors, [], "\n" + "\n".join(errors))


class QmlTraps(unittest.TestCase):
    # Words that make a value flip INSIDE a geometry notification (a resize, a Loader's item completing).
    GEOMETRY = re.compile(r"\b(overflows?|scrolled|content(X|Y|Width|Height)|(implicit)?([Ww]idth|[Hh]eight))\b")

    def test_layer_not_toggled_by_geometry(self):
        """layer.enabled bound to a geometry-driven value SEGVs plasmashell: switching it off inside a geometry
        notification deletes the layer's ShaderEffectSource while QQuickItem::geometryChange still walks its COPY
        of the listeners (crashed ThemeStudio 2026-12-06). Defer the switch: `property bool fade`, set from
        Qt.callLater (ThemeStudio otherWrap, Stage rowsBox)."""
        bad = []
        for top in ("qml", "plasmoids", "modules", "lnf", "kwin"):
            for f in sorted((ROOT / top).rglob("*.qml")):
                for n, line in enumerate(f.read_text(errors="replace").splitlines(), 1):
                    m = re.search(r"\blayer\.enabled\s*:\s*(.+)", line)
                    if m and self.GEOMETRY.search(m.group(1).split("//")[0]):
                        bad.append(f"{f.relative_to(ROOT)}:{n}: {line.strip()}")
        self.assertEqual(bad, [], "\n" + "\n".join(bad))

    def test_gridview_width_has_slack(self):
        """GridView counts its columns as floor(width / cellWidth): sized to exactly N cells, the float division can
        land on N - 0.0001 and it lays out one column fewer than the page's own maths (the Theme page's wallpapers on
        the 1440p, 2026-12-08: 6 tiles a row, the lens on an empty 7th). Give every GridView's width a +1 px slack."""
        bad = []
        for top in ("qml", "plasmoids", "modules", "lnf"):
            for f in sorted((ROOT / top).rglob("*.qml")):
                lines = f.read_text(errors="replace").splitlines()
                for n, line in enumerate(lines):
                    if not re.match(r"\s*GridView\s*\{", line):
                        continue
                    ind = len(line) - len(line.lstrip()) + 4
                    for inner in lines[n + 1:]:
                        if inner.strip() and len(inner) - len(inner.lstrip()) < ind:
                            break
                        m = re.match(r"\s*width\s*:\s*(.+)", inner)
                        if m and len(inner) - len(inner.lstrip()) == ind:
                            if not re.search(r"\+\s*1\b", m.group(1).split("//")[0]):
                                bad.append(f"{f.relative_to(ROOT)}:{n + 1}: GridView width {m.group(1).strip()}")
                            break
        self.assertEqual(bad, [], "\n" + "\n".join(bad))


if __name__ == "__main__":
    unittest.main()
