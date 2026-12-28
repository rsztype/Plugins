# encoding: utf-8
"""
Kinomat's HTML export: the film as a page that plays it live, in the font
itself, instead of as pictures of it.

The plugin records each frame as CoreText laid it out (every piece of text,
where it stands, its size and its axes) and this module writes those frames
down as data, beside a small player that sets them again in the browser with
the variable font, which travels in a folder next to the page. The letters
stay text: sharp at any size, and a few kilobytes where a film is megabytes.

A film that reads from the right is written down glyph by glyph instead, since
no browser sets it as the film does: each glyph has a private letter of its
own in the font beside the page, and a place of its own on the line.

Nothing here knows about Glyphs or AppKit, so it can be tested on its own.
"""
from __future__ import division, print_function, unicode_literals

import json
import os
import shutil
import unicodedata

FONT_FOLDER = "fonts"
GLYPHS_FROM = 0xE000               # Unicode's private letters, that nobody sets
GLYPHS_MOST = 6400                 # as many as there are of them
IMAGE_FOLDER = "images"
DECIMALS = 2                       # a hundredth of a pixel, of an axis unit


def _round(value):
    return round(float(value), DECIMALS)


def _escape(text):
    return (text.replace("&", "&amp;").replace("<", "&lt;")
                .replace(">", "&gt;").replace('"', "&quot;"))


def _span(text, colour, tag=None, features=None, outlines=False):
    """A run of letters in their own colour, their own stylistic set, or
    both. The colour goes where the text has its own: in the stroke of
    outlines, in the fill of the rest. A set is added to the text's features,
    which a tspan's own font-feature-settings would otherwise replace."""
    style = []
    if colour is not None:
        style.append("%s:%s" % ("stroke" if outlines else "fill", colour))
    if tag:
        wanted = dict(features or {})
        wanted[tag] = True
        style.append("font-feature-settings:%s" % featureCSS(wanted))
    if not style:
        return _escape(text)
    return '<tspan style="%s">%s</tspan>' % (
        _escape(";".join(style)), _escape(text))


def _markup(text, colours, ink, sets=None, features=None, outlines=False):
    """The inside of a <text>: the letters with a colour or a stylistic set
    of their own in a tspan, the rest left to the text's fill and features."""
    sets = list(sets or ())
    if not any(colours) and not any(sets):
        return _escape(text)
    out, run, runKey = [], "", (None, None)
    padded = list(colours) + [None] * max(0, len(text) - len(colours))
    tags = sets + [None] * max(0, len(text) - len(sets))
    for ch, colour, tag in zip(text, padded, tags):
        colour = colour if colour and colour != ink else None
        key = (colour, tag or None)
        if key != runKey and run:
            out.append(_span(run, runKey[0], runKey[1], features, outlines))
            run = ""
        run, runKey = run + ch, key
    if run:
        out.append(_span(run, runKey[0], runKey[1], features, outlines))
    return "".join(out)


def axisTags(frames, tagOf):
    """Every axis any piece of the film moves, in one order for all of them."""
    seen = []
    for frame in frames:
        for piece in frame["pieces"]:
            for ident in piece["axes"]:
                if ident not in seen:
                    seen.append(ident)
    return [(ident, tagOf(ident)) for ident in seen]


def glyphsOf(frames):
    """The glyphs a film recorded glyph by glyph is made of, each once and in
    order; None for a film of letters, or for one of too many glyphs."""
    if not any("glyphs" in piece for frame in frames
               for piece in frame["pieces"]):
        return None
    used = sorted(set(glyph[0] for frame in frames for piece in frame["pieces"]
                      for glyph in piece["glyphs"] if glyph[0] is not None))
    return used if len(used) <= GLYPHS_MOST else None


def _glyphPieces(piece, letterOf):
    """A piece set glyph by glyph, as [(text, colours, places)]: the private
    letter of each glyph, and [across, down] for each, across from the x of
    the piece. What stands alone is a piece of its own, [across, down,
    stretch], under the others: a stretched glyph, and the letters the font
    lacks, which stay letters."""
    text, colours, across, down, under = "", [], [], [], []
    for glyph, x, y, colour, letters, stretch in piece["glyphs"]:
        if glyph is None or stretch != 1.0:
            alone = letterOf.get(glyph, letters)
            under.append((alone, [colour] * len(alone),
                          [[_round(x)], [_round(-y)], round(stretch, 4)]))
            continue
        text += letterOf[glyph]
        colours.append(colour)
        across.append(_round(x))
        down.append(_round(-y))
    if text:
        under.append((text, colours, [across, down if any(down) else 0]))
    return under


def _asWritten(text, markup):
    """Letters among glyphs: set by the browser, in the direction they have,
    from their left edge, which is the end of a line that reads leftwards."""
    right = any(unicodedata.bidirectional(ch) in ("R", "AL") for ch in text)
    return ('<tspan style="direction:%s;unicode-bidi:isolate">%s</tspan>'
            % ("rtl;text-anchor:end" if right else "ltr", markup))


def packFilm(frames, w, h, tagOf, features=None, glyphs=None):
    """
    The frames as the player reads them: the texts once each, and per frame
    a row per piece of [x, y, size, kern, text, alpha, axis values...], with y
    measured down from the top as SVG does, not up as CoreText does. With the
    glyphs of the film, a row ends with the places of the piece's own.
    """
    axes = axisTags(frames, tagOf)
    first = frames[0]
    ink = first.get("fg") or "#000000"
    outlines = bool(first.get("outlines", False))
    letterOf = dict((glyph, chr(GLYPHS_FROM + i))
                    for i, glyph in enumerate(glyphs or ()))
    private = frozenset(letterOf.values())
    texts, index, packed = [], {}, []
    for frame in frames:
        rows = []
        for piece in frame["pieces"]:
            if glyphs is None:
                sets, kern = tuple(piece.get("sets") or ()), piece["kern"]
                parts = [(piece["text"], piece["colours"], None)]
            else:
                sets, kern = (), 0.0
                parts = _glyphPieces(piece, letterOf)
            for text, colours, places in parts:
                key = (text, tuple(colours), sets)
                if key not in index:
                    index[key] = len(texts)
                    markup = _markup(text, colours, ink, sets, features,
                                     outlines)
                    if places is not None and text[0] not in private:
                        markup = _asWritten(text, markup)
                    texts.append(markup)
                row = [_round(piece["x"]), _round(h - piece["y"]),
                       _round(piece["size"]), _round(kern),
                       index[key], _round(piece.get("alpha", 1.0))]
                row += [_round(piece["axes"].get(ident, 0.0))
                        for ident, _ in axes]
                rows.append(row if places is None else row + [places])
        sliders = [_round(s["value"]) for s in (frame.get("sliders") or ())]
        packed.append([rows, sliders])
    sliders = [{"name": str(s["name"]).upper(), "min": _round(s["min"]),
                "max": _round(s["max"])} for s in (first.get("sliders") or ())]
    return {"w": w, "h": h, "axes": [tag for _, tag in axes], "texts": texts,
            "frames": packed, "sliders": sliders,
            "angle": first.get("angle", 0.0),
            "outlines": outlines,
            "opacity": first.get("opacity", 1.0),
            "bg": first.get("bg") or "#FFFFFF", "fg": ink}


def featureCSS(features):
    """font-feature-settings out of the panel's {tag: on}."""
    if not features:
        return "normal"
    return ", ".join('"%s" %d' % (tag, 1 if on else 0)
                     for tag, on in sorted(dict(features).items()))


def sliderGeometry(w, h, count, row, width, bottom):
    """Where the sliders stand, as drawSliders puts them: rows up from the
    foot of the frame, half its width, centred. y is down from the top, and
    the first slider is the highest, as drawSliders stacks them."""
    side = min(w, h)
    rowH = side * row
    trackW = w * width
    knob = rowH * 0.22
    foot = side * bottom + knob
    label = rowH * 0.34
    rows = []
    for i in range(count):
        y = foot + (count - 1 - i) * rowH
        rows.append({"y": _round(h - y), "label": _round(h - (y + knob * 1.6))})
    return {"edge": _round((w - trackW) / 2.0), "track": _round(trackW),
            "knob": _round(knob), "label": _round(label),
            "spacing": _round(label * 0.08), "rows": rows}


PAGE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="generator" content="Kinomat %(version)s">
<title>%(title)s</title>
<style>
@font-face { font-family: "%(family)s"; src: url("%(font)s") format("%(format)s"); }
html, body { margin: 0; height: 100%%; background: %(bg)s; }
svg { display: block; width: 100vw; height: 100vh; cursor: pointer; }
#film text { font-family: "%(family)s"; white-space: pre; font-kerning: normal;
  text-rendering: geometricPrecision; font-feature-settings: %(features)s;%(order)s }
#sliders text { font-family: Monologo, "Helvetica Neue", Helvetica, Arial, sans-serif; }
</style>
</head>
<body>
<svg id="stage" viewBox="0 0 %(w)s %(h)s" preserveAspectRatio="xMidYMid meet"%(label)s
  xmlns="http://www.w3.org/2000/svg">
<rect width="%(w)s" height="%(h)s" fill="%(bg)s"/>%(backdrop)s
<g id="film" transform="rotate(%(angle)s %(cx)s %(cy)s)" opacity="%(opacity)s"></g>
<g id="sliders" fill="%(fg)s"></g>
</svg>
<script>
// Made by Kinomat %(version)s: each frame of the film, set again in the font.
// Click the film to pause it, and again to play it on.
const FILM = %(data)s;
const SLIDERS = %(geometry)s;
const FPS = %(fps)s;
(function () {
  const NS = "http://www.w3.org/2000/svg";
  const film = document.getElementById("film");
  const pool = [];
  const look = FILM.outlines
    ? { fill: "none", stroke: FILM.fg, width: Math.max(1, Math.min(FILM.w, FILM.h) * 0.003) }
    : { fill: FILM.fg, stroke: "none", width: 0 };
  function piece(i) {
    while (pool.length <= i) {
      const t = document.createElementNS(NS, "text");
      t.setAttribute("fill", look.fill);
      t.setAttribute("stroke", look.stroke);
      if (look.width) t.setAttribute("stroke-width", look.width);
      film.appendChild(t);
      pool.push({ el: t, text: -1, shown: true });
    }
    return pool[i];
  }
  const knobs = [];
  const group = document.getElementById("sliders");
  FILM.sliders.forEach(function (s, i) {
    const row = SLIDERS.rows[i];
    const track = document.createElementNS(NS, "rect");
    track.setAttribute("x", SLIDERS.edge);
    track.setAttribute("y", row.y - 0.5);
    track.setAttribute("width", SLIDERS.track);
    track.setAttribute("height", 1);
    const knob = document.createElementNS(NS, "circle");
    knob.setAttribute("cy", row.y);
    knob.setAttribute("r", SLIDERS.knob);
    const label = document.createElementNS(NS, "text");
    label.setAttribute("x", SLIDERS.edge);
    label.setAttribute("y", row.label);
    label.setAttribute("font-size", SLIDERS.label);
    label.setAttribute("letter-spacing", SLIDERS.spacing);
    label.textContent = s.name;
    group.append(track, knob, label);
    knobs.push(knob);
  });
  function show(k) {
    const frame = FILM.frames[k];
    const rows = frame[0];
    rows.forEach(function (r, i) {
      const p = piece(i);
      const t = p.el;
      const places = r[6 + FILM.axes.length];   // each glyph's own, or none
      const wide = places && places[2];         // a join as wide as its gap
      if (wide) {
        t.setAttribute("transform", "translate(" + (r[0] + places[0][0]) + " " +
          (r[1] + places[1][0]) + ") scale(" + wide + " 1)");
        t.setAttribute("x", 0);
        t.setAttribute("y", 0);
      } else {
        t.removeAttribute("transform");
        t.setAttribute("x", places ? places[0].map(function (d) {
          return (r[0] + d).toFixed(2); }).join(" ") : r[0]);
        t.setAttribute("y", places && places[1] ? places[1].map(function (d) {
          return (r[1] + d).toFixed(2); }).join(" ") : r[1]);
      }
      t.style.fontSize = r[2] + "px";
      t.style.letterSpacing = r[3] ? r[3] + "px" : "";
      t.setAttribute("opacity", r[5]);
      if (FILM.axes.length) {
        t.style.fontVariationSettings = FILM.axes.map(function (tag, a) {
          return '"' + tag + '" ' + r[6 + a];
        }).join(", ");
      }
      if (p.text !== r[4]) { t.innerHTML = FILM.texts[r[4]]; p.text = r[4]; }
      if (!p.shown) { t.style.display = ""; p.shown = true; }
    });
    for (let i = rows.length; i < pool.length; i++) {
      if (pool[i].shown) { pool[i].el.style.display = "none"; pool[i].shown = false; }
    }
    frame[1].forEach(function (value, i) {
      const s = FILM.sliders[i];
      const t = Math.max(0, Math.min(1, (value - s.min) / Math.max(1e-9, s.max - s.min)));
      knobs[i].setAttribute("cx", SLIDERS.edge + SLIDERS.track * t);
    });
  }
  const count = FILM.frames.length;
  let start = null, paused = null, last = -1;
  function tick(now) {
    if (start === null) start = now;
    if (paused === null) {
      const k = Math.floor((now - start) / 1000 * FPS) %% count;
      if (k !== last) { show(k); last = k; }
    }
    requestAnimationFrame(tick);
  }
  document.getElementById("stage").addEventListener("click", function () {
    const now = performance.now();
    if (paused === null) { paused = now; }
    else { start += now - paused; paused = null; }
  });
  // a page can show one frame, as a still: kinomat.html#frame=12
  const asked = /frame=(\\d+)/.exec(location.hash);
  if (asked) { show(Math.min(count - 1, +asked[1])); return; }
  show(0);
  document.fonts.load('10px "%(family)s"').then(function () {
    requestAnimationFrame(tick);
  }, function () { requestAnimationFrame(tick); });
})();
</script>
</body>
</html>
"""


def fontFormat(path):
    ext = os.path.splitext(path)[1].lower()
    return {".otf": "opentype", ".woff": "woff", ".woff2": "woff2"}.get(ext, "truetype")


def _copyBeside(source, folder, sub, stem):
    """source copied into folder/sub, named after the page; its name back."""
    target = os.path.join(folder, sub)
    if not os.path.isdir(target):
        os.makedirs(target)
    name = stem + os.path.splitext(source)[1].lower()
    shutil.copyfile(source, os.path.join(target, name))
    return name


def writePage(path, frames, w, h, fps, fontPath, tagOf, features=None,
              backdropPath=None, sliderLayout=(0.052, 0.50, 0.0643),
              version="", title=None, label="", glyphFont=None):
    """
    The page at path, its font in a folder beside it, and the backdrop if
    there is one. frames are the records renderFrame filled, at the canvas
    size w × h. For a film recorded glyph by glyph, glyphFont(data, first
    letter, glyphs) makes the font of the page, and label is what the film
    says, for whoever cannot see it. Returns the paths written, the page first.
    """
    if not frames:
        raise ValueError("No frames to write.")
    folder = os.path.dirname(os.path.abspath(path))
    stem = os.path.splitext(os.path.basename(path))[0]
    fontName = _copyBeside(fontPath, folder, FONT_FOLDER, stem)
    written = [path, os.path.join(folder, FONT_FOLDER, fontName)]
    glyphs = glyphsOf(frames) if glyphFont is not None else None
    if glyphs:
        with open(fontPath, "rb") as source:
            font = glyphFont(source.read(), GLYPHS_FROM, glyphs)
        with open(written[1], "wb") as out:
            out.write(font)

    backdrop = ""
    if backdropPath:
        imageName = _copyBeside(backdropPath, folder, IMAGE_FOLDER, stem)
        written.append(os.path.join(folder, IMAGE_FOLDER, imageName))
        backdrop = ('\n<image href="%s/%s" width="%s" height="%s" '
                    'preserveAspectRatio="none"/>'
                    % (IMAGE_FOLDER, _escape(imageName), w, h))

    data = packFilm(frames, w, h, tagOf, features, glyphs)
    geometry = sliderGeometry(w, h, len(data["sliders"]), *sliderLayout)
    page = PAGE % {
        "version": _escape(version or ""), "title": _escape(title or stem),
        "family": _escape("Kinomat " + stem.replace('"', "").replace("'", "")),
        "font": "%s/%s" % (FONT_FOLDER, _escape(fontName)),
        "format": fontFormat(fontPath), "bg": data["bg"], "fg": data["fg"],
        "features": featureCSS(features if glyphs is None else None),
        "order": "" if glyphs is None
                 else " direction: ltr; unicode-bidi: bidi-override;",
        "label": "" if glyphs is None
                 else ' role="img" aria-label="%s"' % _escape(label or ""),
        "w": w, "h": h,
        "cx": w / 2.0, "cy": h / 2.0,
        "angle": _round(data["angle"]), "opacity": _round(data["opacity"]),
        "backdrop": backdrop, "fps": float(fps),
        # "</" cannot close the script from inside a string
        "data": json.dumps(data, separators=(",", ":"),
                           ensure_ascii=False).replace("</", "<\\/"),
        "geometry": json.dumps(geometry, separators=(",", ":")),
    }
    with open(path, "w", encoding="utf-8") as out:
        out.write(page)
    return written
