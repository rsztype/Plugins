# encoding: utf-8
"""
The switch of the bracket layers, within reach of every script.

Glyphs writes the switches of the bracket layers in one feature of the variable
font and registers it for the scripts of the Languagesystems prefix only. A
Latin font that grew Arabic through "script arab;" in its features leaves
Arabic out: the letters came with their plain shape at every width, whatever
their brackets said (1.30, 27-12-2026). Here the GSUB table of the font Kinomat exported for itself is
put right: every script and language gets that feature, and calt, which
CoreText and the browsers always run, carries the switch as well.

Only tables of bytes: nothing here knows about Glyphs, and no fontTools, which
not every Glyphs has installed.
"""
from __future__ import division, print_function, unicode_literals

import struct

ALSO_IN = b"calt"                  # the feature that carries the switch too
OFFSET16_MAX = 0xFFFF
CHECKSUM_MAGIC = 0xB1B0AFBA
CONDITION_SIZE = 8                 # ConditionTable format 1, the only one read
GSUB_HEADER = 14                   # version 1.1, the one with variations


def _u16(data, at):
    return struct.unpack_from(">H", data, at)[0]


def _u32(data, at):
    return struct.unpack_from(">L", data, at)[0]


def _u16s(data, at):
    """The list of numbers at that place, its own count in front of it."""
    return list(struct.unpack_from(">%dH" % _u16(data, at), data, at + 2))


def _packed(numbers):
    return struct.pack(">%dH" % (len(numbers) + 1), len(numbers), *numbers)


def _records(data, base, at):
    """[(tag, offset from the start of data)] of a list of tagged records."""
    return [(data[at + 2 + 6 * i:at + 6 + 6 * i], base + _u16(data, at + 6 + 6 * i))
            for i in range(_u16(data, at))]


# ---- the scripts ----------------------------------------------------------

def _langSys(gsub, at, tags, switch):
    """A LangSys with the switch among its features, if it had none."""
    features = _u16s(gsub, at + 4)
    if not any(tags[i] == tags[switch] for i in features):
        features = sorted(features + [switch])
    return gsub[at:at + 4] + _packed(features)


def _script(gsub, at, tags, switch):
    default = _u16(gsub, at)
    records = _records(gsub, at, at + 2)
    head = 4 + 6 * len(records)
    body, places = b"", []
    if default:
        body = _langSys(gsub, at + default, tags, switch)
    for tag, place in records:
        places.append(struct.pack(">4sH", tag, head + len(body)))
        body += _langSys(gsub, place, tags, switch)
    return (struct.pack(">HH", head if default else 0, len(records))
            + b"".join(places) + body)


def _scriptList(gsub, tags, switch):
    base = _u16(gsub, 4)
    records = _records(gsub, base, base)
    head, body, places = 2 + 6 * len(records), b"", []
    for tag, place in records:
        places.append(struct.pack(">4sH", tag, head + len(body)))
        body += _script(gsub, place, tags, switch)
    return struct.pack(">H", len(records)) + b"".join(places) + body


# ---- the variations -------------------------------------------------------

def _conditions(gsub, at):
    """A ConditionSet, copied: ranges on the axes, and nothing else."""
    count = _u16(gsub, at)
    out = struct.pack(">H", count) + b"".join(
        struct.pack(">L", 2 + 4 * count + CONDITION_SIZE * i) for i in range(count))
    for i in range(count):
        place = at + _u32(gsub, at + 2 + 4 * i)
        if _u16(gsub, place) != 1:
            raise ValueError("a condition of a kind Kinomat does not read")
        out += gsub[place:place + CONDITION_SIZE]
    return out


def _variations(gsub):
    """[(conditions or None, {feature: its lookups there})], in their order."""
    base = _u32(gsub, 10)
    out = []
    for i in range(_u32(gsub, base + 4)):
        when, what = struct.unpack_from(">LL", gsub, base + 8 + 8 * i)
        at, swaps = base + what, {}
        for j in range(_u16(gsub, at + 4)):
            feature = _u16(gsub, at + 6 + 6 * j)
            swaps[feature] = _u16s(gsub, at + _u32(gsub, at + 8 + 6 * j) + 2)
        out.append((_conditions(gsub, base + when) if when else None, swaps))
    return out


def _packVariations(variations):
    head = 8 + 8 * len(variations)
    places, body = b"", b""
    for when, swaps in variations:
        whenAt = head + len(body) if when else 0
        body += when or b""
        whatAt = head + len(body)
        table, features = b"", b""
        for feature in sorted(swaps):
            table += struct.pack(">HL", feature, 6 + 6 * len(swaps) + len(features))
            features += struct.pack(">H", 0) + _packed(swaps[feature])
        body += struct.pack(">HHH", 1, 0, len(swaps)) + table + features
        places += struct.pack(">LL", whenAt, whatAt)
    return struct.pack(">HHL", 1, 0, len(variations)) + places + body


def _widened(swaps, features, tags):
    """The swaps of one stretch of the axes, for every feature that carries
    the switch: the lookups it has, and the ones of the switch after them."""
    extra, carrying = set(), set([ALSO_IN])
    for feature, lookups in swaps.items():
        extra |= set(lookups) - set(features[feature])
        carrying.add(tags[feature])
    out = dict((i, sorted(set(features[i]) | extra))
               for i, tag in enumerate(tags) if tag in carrying)
    out.update((i, sorted(set(lookups) | extra)) for i, lookups in swaps.items())
    return out


# ---- the table and the file -----------------------------------------------

def reachingGSUB(gsub):
    """The GSUB table with its switches in every script, or None when there is
    nothing to put right in it."""
    if len(gsub) < GSUB_HEADER or _u16(gsub, 2) < 1 or not _u32(gsub, 10):
        return None
    base = _u16(gsub, 6)
    records = _records(gsub, base, base)
    tags = [tag for tag, place in records]
    features = [_u16s(gsub, place + 2) for tag, place in records]
    variations = _variations(gsub)
    switches = sorted(set(i for when, swaps in variations for i in swaps))
    if not switches:
        return None
    scripts = _scriptList(gsub, tags, switches[0])
    scripts += b"\0" * (-len(scripts) % 4)
    # the new list goes in after the header and all the rest moves down as it
    # is: every table counts its offsets from its own start
    moved = [_u16(gsub, at) + len(scripts) for at in (6, 8)]
    if max(moved) > OFFSET16_MAX:
        raise ValueError("no room for the scripts in the GSUB table")
    rest = gsub[GSUB_HEADER:]
    rest += b"\0" * (-(GSUB_HEADER + len(scripts) + len(rest)) % 4)
    return (struct.pack(">HHHHHL", 1, 1, GSUB_HEADER, moved[0], moved[1],
                        GSUB_HEADER + len(scripts) + len(rest))
            + scripts + rest
            + _packVariations([(when, _widened(swaps, features, tags))
                               for when, swaps in variations]))


def _checksum(data):
    data += b"\0" * (-len(data) % 4)
    return sum(struct.unpack(">%dL" % (len(data) // 4), data)) & 0xFFFFFFFF


def _tablesOf(data):
    """[(tag, bytes)] of a font file, in the order of its directory."""
    tables = []
    for i in range(_u16(data, 4)):
        tag, _, at, length = struct.unpack_from(">4sLLL", data, 12 + 16 * i)
        tables.append((tag, data[at:at + length]))
    return tables


def _fontOf(kind, tables):
    """A font file of that kind (its first four bytes) out of its tables."""
    count = len(tables)
    power = count.bit_length() - 1
    header = kind + struct.pack(">HHHH", count, 16 << power, power,
                                16 * count - (16 << power))
    directory, body, headAt = b"", b"", None
    start = 12 + 16 * count
    for tag, table in tables:
        if tag == b"head":
            table = table[:8] + b"\0\0\0\0" + table[12:]
            headAt = start + len(body)
        directory += struct.pack(">4sLLL", tag, _checksum(table),
                                 start + len(body), len(table))
        body += table + b"\0" * (-len(table) % 4)
    font = header + directory + body
    if headAt is None:
        return font
    whole = struct.pack(">L", (CHECKSUM_MAGIC - _checksum(font)) & 0xFFFFFFFF)
    return font[:headAt + 8] + whole + font[headAt + 12:]


def reachingFont(data):
    """The font file with the switches of its brackets in every script, or
    None when it has none to put right. The bytes given are left alone."""
    tables = _tablesOf(data)
    gsub = dict(tables).get(b"GSUB")
    changed = reachingGSUB(gsub) if gsub else None
    if changed is None:
        return None
    return _fontOf(data[:4], [(tag, changed if tag == b"GSUB" else table)
                              for tag, table in tables])


# ---- a font asked for by glyph --------------------------------------------

# what sets a text: a font asked for by glyph is given letters already set
SETTING = frozenset((b"GSUB", b"GPOS", b"GDEF", b"BASE", b"JSTF", b"kern",
                     b"kerx", b"morx", b"mort", b"feat", b"DSIG"))


def _cmapFrom(first, glyphs):
    """A cmap that gives those glyphs to the characters from first on."""
    last = first + len(glyphs) - 1
    segments = 2                    # ours, and the one every cmap ends with
    table = struct.pack(">HHHH", 2 * segments, 4, 1, 0)
    table += struct.pack(">HHH", last, 0xFFFF, 0)
    table += struct.pack(">HH", first, 0xFFFF)
    table += struct.pack(">HH", 0, 1)
    table += struct.pack(">HH", 2 * segments, 0)     # how far on the list is
    table += struct.pack(">%dH" % len(glyphs), *glyphs)
    table = struct.pack(">HHH", 4, 6 + len(table), 0) + table
    records = b"".join(struct.pack(">HHL", platform, encoding, 4 + 8 * 2)
                       for platform, encoding in ((0, 3), (3, 1)))
    return struct.pack(">HH", 0, 2) + records + table


def glyphFont(data, first, glyphs):
    """
    The font file with those glyphs, by number, on the characters from first
    on, and nothing in it that sets a text: for a page that says which glyph
    goes where, and must not have a browser think it over (1.33, 28-12-2026).
    """
    tables = [(tag, _cmapFrom(first, glyphs) if tag == b"cmap" else table)
              for tag, table in _tablesOf(data) if tag not in SETTING]
    return _fontOf(data[:4], tables)
