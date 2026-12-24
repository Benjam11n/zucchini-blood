"""Builds the faces in assets/fonts from the Electron app's Satoshi and Lucide.

The UI toolkit has no letter-spacing and no SVG, so tracking is baked into the
advances of each Satoshi cut and every icon becomes one glyph of an icon face.
Electron draws text with the macOS font smoothing, which thickens it, and Blood
does not, so the strokes of each cut are thickened by about the same amount.

Usage: node lucide_svgs.mjs <apps/desktop> > svgs.json
       python build_fonts.py <apps/desktop> svgs.json
Needs: fonttools brotli shapely svgpathtools
"""

import json
import math
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

from fontTools.fontBuilder import FontBuilder
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.ttLib import TTFont
from fontTools.ttLib.tables._g_l_y_f import GlyphCoordinates
from shapely import LineString, unary_union
from shapely.geometry.polygon import orient
from svgpathtools import Line, parse_path

ROOT = Path(__file__).parent.parent
FONTS = ROOT / "assets" / "fonts"

# em per character, from the tracking-* utilities the app uses. The cuts named for
# numbers also swap in tabular digits, for the app's tabular-nums.
CUTS = {
    "normal": -0.01,
    "tight": -0.035,
    "tighter": -0.06,
    "wide": 0.015,
    "wider": 0.04,
    "widest": 0.09,
    "figures": -0.01,
    "metric": -0.035,
    "timer": -0.04,
    "display": -0.035,
}
TABULAR = {"figures", "metric", "timer"}
# em added to the width of strokes. Smoothing adds a fixed width, so less for the large cuts.
THICKEN = {"metric": 0.01, "timer": 0.01, "display": 0.01}
THICKEN_TEXT = 0.021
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
    """Points the digits straight at their tnum forms."""
    gsub = font["GSUB"].table
    feature = next(f.Feature for f in gsub.FeatureList.FeatureRecord if f.FeatureTag == "tnum")
    swaps = {}
    for index in feature.LookupListIndex:
        for table in gsub.LookupList.Lookup[index].SubTable:
            swaps |= getattr(table, "ExtSubTable", table).mapping
    for table in font["cmap"].tables:
        for digit in range(ord("0"), ord("9") + 1):
            if digit in table.cmap:
                table.cmap[digit] = swaps.get(table.cmap[digit], table.cmap[digit])


def unit(a, b):
    x, y = b[0] - a[0], b[1] - a[1]
    length = math.hypot(x, y)
    return (x / length, y / length, length) if length else None


def thicken_contour(points: list, by: float) -> list:
    """Moves each point outwards by `by`, along the line that halves its corner."""
    count, moved = len(points), []
    for i, point in enumerate(points):
        before = next((u for k in range(1, count) if (u := unit(points[i - k], point))), None)
        after = next((u for k in range(1, count) if (u := unit(point, points[(i + k) % count]))), None)
        if not before or not after:
            return points
        turn = 1 + before[0] * after[0] + before[1] * after[1]
        if turn < 0.0625:
            moved.append(point)
            continue
        dx, dy = -(before[1] + after[1]) / turn, (before[0] + after[0]) / turn
        moved.append((round(point[0] + dx * by), round(point[1] + dy * by)))
    return moved


def thicken(font: TTFont, em: float) -> None:
    by = em * font["head"].unitsPerEm / 2
    glyf = font["glyf"]
    for name in font.getGlyphOrder():
        glyph = glyf[name]
        if glyph.numberOfContours <= 0:
            continue
        start, points = 0, list(glyph.coordinates)
        for end in glyph.endPtsOfContours:
            points[start:end + 1] = thicken_contour(points[start:end + 1], by)
            start = end + 1
        glyph.coordinates = GlyphCoordinates(points)
        glyph.recalcBounds(glyf)


def text_face(source: Path, weight: int, cut: str) -> None:
    font = TTFont(source)
    if cut in TABULAR:
        use_tabular_digits(font)
    thicken(font, THICKEN.get(cut, THICKEN_TEXT))
    extra = round(CUTS[cut] * font["head"].unitsPerEm)
    metrics = font["hmtx"].metrics
    for glyph, (advance, bearing) in metrics.items():
        if advance:
            metrics[glyph] = (advance + extra, bearing)
    for record in font["name"].names:
        if record.nameID in (1, 3, 4, 6, 16):
            record.string = f"ZucchiniSatoshi-{weight}{cut}"
    font.flavor = None
    font.save(FONTS / f"satoshi-{weight}-{cut}.ttf")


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
    desktop, svg_file = Path(sys.argv[1]), Path(sys.argv[2])
    FONTS.mkdir(parents=True, exist_ok=True)
    for weight, cut in FACES:
        text_face(desktop / f"src/renderer/assets/fonts/satoshi-{weight}.woff2", weight, cut)
    svgs = json.loads(svg_file.read_text())
    icon_face(svgs)
    icon_module(list(svgs))


main()
