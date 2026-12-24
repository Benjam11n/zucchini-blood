"""Builds the faces in assets/fonts from DM Sans and the Electron app's Lucide icons.

The UI toolkit has no letter-spacing and no SVG, so tracking is baked into the
advances of each DM Sans cut and every icon becomes one glyph of an icon face.
Electron draws text with the macOS font smoothing, which thickens it, and Blood
does not, so each cut is a little heavier than its name says.

Usage: node lucide_svgs.mjs <apps/desktop> > svgs.json
       python build_fonts.py <DMSans[opsz,wght].ttf> svgs.json
Needs: fonttools shapely svgpathtools
DM Sans: https://github.com/google/fonts/tree/main/ofl/dmsans
"""

import json
import sys
import xml.etree.ElementTree as ET
from pathlib import Path
from statistics import median

from fontTools.fontBuilder import FontBuilder
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.ttLib import TTFont
from fontTools.ttLib.tables._g_l_y_f import GlyphCoordinates
from fontTools.varLib.instancer import instantiateVariableFont
from shapely import LineString, unary_union
from shapely.geometry.polygon import orient
from svgpathtools import Line, parse_path

ROOT = Path(__file__).parent.parent
FONTS = ROOT / "assets" / "fonts"

# em per character. The cuts named for numbers also give every digit the same width.
CUTS = {
    "normal": -0.01,
    "tight": -0.04,
    "tighter": -0.05,
    "wide": 0.01,
    "wider": 0.035,
    "widest": 0.08,
    "figures": -0.02,
    "metric": -0.02,
    "timer": -0.01,
    "display": -0.025,
}
TABULAR = {"figures", "metric", "timer"}
# The cuts for large text use the shapes that DM Sans draws for it.
LARGE = {"metric", "timer", "display"}
# DM Sans has larger lowercase letters than most faces, so text is drawn a little smaller.
TEXT_SCALE = 0.95
FACES = [
    (400, "normal"), (500, "normal"), (700, "normal"),
    (500, "tight"), (700, "tight"), (700, "tighter"),
    (400, "wide"), (500, "wide"), (700, "wide"), (500, "wider"), (700, "wider"), (500, "widest"), (700, "widest"),
    (400, "figures"), (500, "figures"), (700, "metric"), (700, "timer"),
    (700, "display"),
]
UNITS = 2400
FIRST_ICON = 0xE000


def use_tabular_digits(font: TTFont) -> None:
    """Gives every digit the width of a typical one, as DM Sans has no such digits of its own.
    Wider digits are narrowed to fit, and the others are centered."""
    metrics, glyf, cmap = font["hmtx"].metrics, font["glyf"], font.getBestCmap()
    digits = [cmap[code] for code in range(ord("0"), ord("9") + 1)]
    width = round(median(metrics[digit][0] for digit in digits))
    for digit in digits:
        advance = metrics[digit][0]
        fit = min(1, width / advance)
        shift = (width - advance * fit) / 2
        glyph = glyf[digit]
        glyph.coordinates = GlyphCoordinates((round(x * fit + shift), y) for x, y in glyph.coordinates)
        glyph.recalcBounds(glyf)
        metrics[digit] = (width, glyph.xMin)
    del font["GPOS"]


def text_face(source: Path, weight: int, cut: str) -> None:
    large = cut in LARGE
    location = {"opsz": 40, "wght": weight + 30} if large else {"opsz": 14, "wght": weight + 60}
    font = instantiateVariableFont(TTFont(source), location)
    if cut in TABULAR:
        use_tabular_digits(font)
    if not large:
        font["head"].unitsPerEm = round(font["head"].unitsPerEm / TEXT_SCALE)
    extra = round(CUTS[cut] * font["head"].unitsPerEm)
    metrics = font["hmtx"].metrics
    for glyph, (advance, bearing) in metrics.items():
        if advance:
            metrics[glyph] = (advance + extra, bearing)
    for record in font["name"].names:
        if record.nameID in (1, 3, 4, 6, 16):
            record.string = f"ZucchiniSans-{weight}{cut}"
    font.save(FONTS / f"dm-sans-{weight}-{cut}.ttf")


def outline(element: ET.Element):
    get = lambda key, default="0": float(element.get(key, default))
    tag = element.tag.rsplit("}")[-1]
    if tag == "path":
        return parse_path(element.get("d"))
    if tag == "line":
        return parse_path(f"M{get('x1')} {get('y1')}L{get('x2')} {get('y2')}")
    if tag == "circle":
        x, y, r = get("cx"), get("cy"), get("r")
        return parse_path(f"M{x - r} {y}a{r} {r} 0 1 0 {2 * r} 0a{r} {r} 0 1 0 {-2 * r} 0")
    x, y, w, h = get("x"), get("y"), get("width"), get("height")
    r = get("rx", element.get("ry", "0"))
    corner = lambda dx, dy: f"a{r} {r} 0 0 1 {dx} {dy}" if r else ""
    return parse_path(
        f"M{x + r} {y}h{w - 2 * r}{corner(r, r)}v{h - 2 * r}{corner(-r, r)}"
        f"h{2 * r - w}{corner(-r, -r)}v{2 * r - h}{corner(r, -r)}z"
    )


def stroked(svg: str):
    shapes = []
    for element in ET.fromstring(svg):
        for run in outline(element).continuous_subpaths():
            points = [run[0].start]
            for segment in run:
                steps = 1 if isinstance(segment, Line) else 24
                points += [segment.point(i / steps) for i in range(1, steps + 1)]
            pairs = [(p.real, 24 - p.imag) for p in points]
            if len(set(pairs)) == 1:
                pairs[-1] = (pairs[0][0] + 1e-3, pairs[0][1])
            shapes.append(LineString(pairs).buffer(1, quad_segs=12))
    shape = unary_union(shapes).simplify(0.004)
    return getattr(shape, "geoms", [shape])


def icon_face(svgs: dict[str, str]) -> None:
    scale = UNITS / 24
    glyphs = {".notdef": TTGlyphPen(None).glyph()}
    codes = {}
    for index, (name, svg) in enumerate(svgs.items()):
        pen = TTGlyphPen(None)
        for polygon in stroked(svg):
            polygon = orient(polygon, -1)
            for ring in (polygon.exterior, *polygon.interiors):
                points = [(round(x * scale), round(y * scale)) for x, y in ring.coords[:-1]]
                pen.moveTo(points[0])
                for point in points[1:]:
                    pen.lineTo(point)
                pen.closePath()
        glyphs[name] = pen.glyph()
        codes[FIRST_ICON + index] = name
    font = FontBuilder(UNITS, isTTF=True)
    font.setupGlyphOrder(list(glyphs))
    font.setupCharacterMap(codes)
    font.setupGlyf(glyphs)
    font.setupHorizontalMetrics({name: (UNITS, getattr(glyph, "xMin", 0)) for name, glyph in glyphs.items()})
    font.setupHorizontalHeader(ascent=UNITS, descent=0)
    font.setupNameTable({"familyName": "Zucchini Icons", "styleName": "Regular", "psName": "ZucchiniIcons"})
    font.setupOS2(sTypoAscender=UNITS, sTypoDescender=0, usWinAscent=UNITS, usWinDescent=0)
    font.setupPost()
    font.save(FONTS / "icons.ttf")


def icon_module(names: list[str]) -> None:
    variants = "\n".join(f"    {name}" for name in names)
    glyphs = "\n".join(f'        .{name} => "{chr(FIRST_ICON + i)}"' for i, name in enumerate(names))
    (ROOT / "kit" / "icons.blood").write_text(
        "// Generated by tools/build_fonts.py from tools/icons.json. Do not edit.\n"
        "namespace zucchini\n\n"
        "/// The Lucide icons the app draws, each one a glyph of assets/fonts/icons.ttf.\n"
        f"@derive(Copy, Eq)\npub enum Icon {{\n{variants}\n}}\n\n"
        f"pub fn Icon.glyph(icon: Icon) -> str {{\n    match icon {{\n{glyphs}\n    }}\n}}\n"
    )


def main() -> None:
    source, svg_file = Path(sys.argv[1]), Path(sys.argv[2])
    FONTS.mkdir(parents=True, exist_ok=True)
    for weight, cut in FACES:
        text_face(source, weight, cut)
    svgs = json.loads(svg_file.read_text())
    icon_face(svgs)
    icon_module(list(svgs))


main()
