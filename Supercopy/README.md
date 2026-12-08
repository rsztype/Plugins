# 📋 Supercopy

**Version 1.07** — for Glyphs 4.

By Giuseppe Salerno co-founder of [Resistenza Type](https://rsztype.com).

A plugin for the [Glyphs font editor](https://glyphsapp.com/). It adds **📋 Supercopy** to the right-click menu of the Edit View and the Font View: it copies the selected glyphs as real text instead of `/glyphnames`, so they paste into another Glyphs file, where that font shapes them again, or into any other app.

<img src="SupercopyMenu.png" alt="The right-click menu of Glyphs with 📋 Supercopy at the bottom, below Copy Glyph Names" width="272">

### What it does

When you copy in an Edit tab, Glyphs writes a `/name` for every glyph without a Unicode value: ligatures, conjuncts, positional forms and alternates. Supercopy takes each of them back to the characters it is made of, reading the Unicode value, then the production name, then the glyph name.

![What ⌘C copies from a Glyphs Edit tab, next to what Supercopy copies](SupercopyScreenshot.png)

That makes it work well for **complex scripts**:

- **Arabic**: positional forms and ligatures (`beh-ar.init` → ب, `lam_alef-ar` → لا, `veh_yehbarree.ar.fina` → ڤے)
- **Hebrew**: letters with points (`shindagesh-hb` → שּ)
- **Devanagari**: half forms and conjuncts (`k-deva` → क्, `k_ssa-deva` → क्ष)
- **Bengali**: conjuncts (`k_ssa-beng` → ক্ষ)
- **Latin**: ligatures, alternates, small caps and figures (`f_f_i` → ffi, `T_h` → Th, `a.ss01` → a, `a.sc` → a, `one.tf` → 1)

Marks that only exist as components add no text; a glyph that cannot be traced back, such as `.notdef`, is skipped and named in the notification.

### Installation

1. Double-click `Supercopy.glyphsPlugin` — Glyphs will offer to install it. (Alternatively, drop it into `~/Library/Application Support/Glyphs 4/Plugins/`.)
2. Restart Glyphs.app.

Supercopy used to be a script in [rsztype/Scripts](https://github.com/rsztype/Scripts); if you still have `Supercopy.py` in your Scripts folder, you can delete it.

### Usage

1. Select letters in an Edit tab, or glyphs in the Font View.
2. Right-click and choose **📋 Supercopy**, at the bottom of the menu.
3. Paste with ⌘V in another Glyphs file or any other app.

### Requirements

Glyphs 4.

### License

Copyright 2026 Giuseppe Salerno / Resistenza Type [rsztype.com](https://rsztype.com). Free to use, modify, and distribute; provided as-is, without warranty of any kind.
