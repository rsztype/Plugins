# encoding: utf-8
"""
The text of the Edit view in Glyphs, as Kinomat can film it (1.36,
31-12-2026: "il testo che animi è quello sullo stage di glyphs").

An Edit tab holds a string. A glyph with no Unicode is in it too, under a code
Glyphs makes up for as long as the document is open, from U+10FFFF down; a
film is set as text, so such a glyph comes in as the letters it is made for:
a.ss01 an a with its stylistic set on, f_i an f and an i. One that nothing
spells is left out, and its name given back to be said.

It only reads: nothing here changes the document or the tab.
"""
from __future__ import division, print_function, unicode_literals

import re
import unicodedata
from collections import namedtuple

RIGHT_TO_LEFT = 2                  # GSRTL
MADE_UP = 0x100000                 # the plane Glyphs takes its own codes from
MOST_LETTERS = 200                 # a tab with more is a proof, not a title
LINE_ENDS = "[\r\u2028\u2029]"
SET_IN_NAME = re.compile(r"\.(ss(?:0[1-9]|1[0-9]|20))(?=\.|$)")
SCRIPT_IN_NAME = re.compile(r"-[A-Za-z]+(?=\.|$)")

# what a tab says: the string, the cursor — kept only where it counts, in a
# tab too long to film — and the way it reads
Reading = namedtuple("Reading", "string cursor direction")
# what is filmed of it: the text, {place in it: "ss01"}, whether it reads from
# the right, the glyphs left out, and whether it is only a part of the tab
Filmed = namedtuple("Filmed", "text sets rtl lost cut")


def read(font):
    """The Edit tab in front in this document, or None: the Font view is in
    front, the document is closed, or there is nothing in the tab."""
    try:
        tab = font.currentTab
        if tab is None:
            return None
        string = re.sub(LINE_ENDS, "\n", str(tab.string or ""))
        if not string.strip():
            return None
        cursor = 0
        if len(string) > MOST_LETTERS:
            cursor = int(tab.graphicView().selectedRange().location)
        return Reading(string, cursor, int(tab.direction))
    except Exception:
        return None


def cursorLine(string, cursor):
    """The line the cursor is in. Glyphs counts in UTF-16 units, and the codes
    it makes up take two each."""
    before = string.encode("utf-16-le")[:2 * cursor].decode("utf-16-le", "ignore")
    start = string.rfind("\n", 0, len(before)) + 1
    end = string.find("\n", len(before))
    return string[start:] if end < 0 else string[start:end]


def shortened(line):
    """As much of a line as is filmed, ending at a word where there is one."""
    if len(line) <= MOST_LETTERS:
        return line
    space = line.rfind(" ", 0, MOST_LETTERS + 1)
    return line[:space if space > 0 else MOST_LETTERS]


def lettersOf(font, name):
    """The letters a glyph with no Unicode is made for, or None. The script at
    the end of the name goes for every part of it: teh_yeh-ar is teh-ar and
    yeh-ar, and two.circled-ar the Arabic two."""
    script = SCRIPT_IN_NAME.search(name)
    letters = []
    for part in name.split(".")[0].split("_"):
        if not part:
            return None
        names = [part]
        if script and "-" not in part:
            names.insert(0, part + script.group(0))
        found = [glyph for glyph in (font.glyphs[each] for each in names)
                 if glyph is not None and glyph.unicode]
        if not found:
            return None
        letters.append(chr(int(str(found[0].unicode), 16)))
    return "".join(letters)


def spelled(font, char):
    """(letters, set, name) of one character of the tab: the letters are None
    when nothing spells the glyph."""
    if ord(char) < MADE_UP:
        return char, None, None
    glyph = font.glyphForCharacter_(ord(char))
    if glyph is None:
        return None, None, None
    if glyph.unicode:
        return char, None, None
    name = str(glyph.name)
    chosen = SET_IN_NAME.search(name)
    return lettersOf(font, name), chosen.group(1) if chosen else None, name


def readsFromRight(text):
    return any(unicodedata.bidirectional(char) in ("R", "AL") for char in text)


def filmed(font, reading):
    """What of the tab is filmed. A long one is a proof, or a spacing string:
    of that the line the cursor is in, so the film neither shrinks to nothing
    nor keeps Glyphs busy."""
    string = reading.string.strip("\n")
    cut = len(string) > MOST_LETTERS
    if cut:
        string = shortened(cursorLine(reading.string, reading.cursor))
    text, sets, lost = "", {}, []
    for char in string:
        letters, chosen, name = spelled(font, char)
        if letters is None:
            if name and name not in lost:
                lost.append(name)
            continue
        if chosen:
            sets.update((len(text) + i, chosen) for i in range(len(letters)))
        text += letters
    # a tab can be set right to left with Latin in it: that reads as ever
    rtl = reading.direction == RIGHT_TO_LEFT and readsFromRight(text)
    return Filmed(text, sets, rtl, lost, cut)
