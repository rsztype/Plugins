# 🕘 Glyphstory

**Version 0.87** — for Glyphs 4, macOS 10.15 or later.

By Giuseppe Salerno co-founder of [Resistenza Type](https://rsztype.com).

**Glyphstory** (formerly *History*) is a plugin for the [Glyphs font editor](https://glyphsapp.com/): Photoshop's History panel, for the glyph you are drawing. Every change to the layer in front becomes a state with a name — *Move Nodes*, *Add Path*, *Delete Corner* — and a small picture of the glyph as it was.

<img src="Glyphstory-panel.png" alt="The Glyphstory panel in Glyphs for the glyph a: the clock tab in the left sidebar of the Edit view: a list of states with small pictures — Open, Move Nodes, Width, Add Anchor — and Purge All, snapshot and delete buttons at the bottom." title="Glyphstory screenshot" width="250">

### Installation

1. Unzip the download and double-click `Glyphstory.glyphsPlugin` — Glyphs will offer to install it. (Alternatively, drop it into `~/Library/Application Support/Glyphs 4/Plugins/`.)
2. Restart Glyphs.app.
3. Open an Edit tab: Glyphstory is a tab of the left sidebar, the clock icon. *Window ▸ Glyphstory* opens the sidebar on it (useful when the sidebar is too narrow to show every tab). On a Glyphs 4 without the left sidebar the same menu opens it as a window.

### Usage Instructions

- **Go back:** click a state and the layer returns to it. The states after it turn grey and stay until you do something new, as in Photoshop. Glyphs' own Undo and Redo move along the same list.
- **See an old outline:** hover a state and its outline shows in orange behind the glyph; click the eye column to keep it there while you draw.
- **History Brush:** right-click a state, *Restore Selected Nodes*, and only the selected nodes go back to where they were.
- **History next to the font (optional):** ☰ ▸ *Keep History Next to the Font* keeps a `Name.glyphstory` file beside `Name.glyphs`, written when you save or close the font. Move or send the two together and the history follows. The file holds the earlier versions of the drawings: leave it out when you deliver the font to someone who shouldn't see them.
- **Snapshots:** the first one is the layer as Glyphstory first saw it; the camera button adds one, the trash can deletes. A new layer from a state is in the menus (☰ and right-click on a state).
- **More** in the ☰ menu: step forward and back, copy a state to the background, clear and purge, and the options — how many states to keep, non-linear history, merging nudges into one state.

### Kept on disk

The history is kept for every layer from the moment Glyphs starts, whether the panel is open or not, and written to `~/Library/Application Support/es.resistenza.Glyphstory` — a folder per font, a file per layer, not inside the .glyphs file. (Older versions kept it in `es.resistenza.History` or `Glyphs 4/History`; it is moved over at the first launch.) Reopen the font tomorrow and it is all still there, also after saving it under another name or moving it. *Purge Old Histories* removes the fonts not touched for three months. It keeps outlines, components, anchors, corner/cap/segment/brush components, hints and the width.

### Requirements

Glyphs 4, running on macOS 10.15 or later. The bundle is universal, so it runs natively on both Apple Silicon and Intel.

### License

Copyright 2026 Giuseppe Salerno / Resistenza Type [rsztype.com](https://rsztype.com).

You may use, modify, and distribute this plugin freely. It is provided as-is, without warranty of any kind.
