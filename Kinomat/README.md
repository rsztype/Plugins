# 🎥 Kinomat

**Version 1.36** — for Glyphs 3 and 4, macOS 10.15 or later.

By Giuseppe Salerno co-founder of [Resistenza Type](https://rsztype.com).

A plugin for the [Glyphs font editor](https://glyphsapp.com/) that turns your variable font into a short animation. Type a word, choose which axes move and between which values, and export it as **MP4**, **GIF**, **PNG sequence** or **HTML** — ready for Instagram, a specimen, a presentation or a website. It always shows the font as it really exports, so you can watch your design in motion while you are still working on it.

**[Read the manual →](https://resistenza.es/glyphs/kinomat.html)**

<img src="Kinomat.png?v=123" alt="The Kinomat panel: the settings on the left, a K in Squadra on a blue stage, and one lane per axis underneath, Width and Weight moving." title="Kinomat screenshot" width="720">

**Exporting the film needs the Pro version**, and so do the ligatures (`liga`, `calt`, `dlig`), a background behind the word, saving and opening projects, and the Shuffle loop. Everything else is free to use. One payment, no subscription: **[get the key — €19](https://buy.stripe.com/5kQ5kD5SX38m19New9eQM05)**. The same key opens the tools at [resistenza.es/tools](https://resistenza.es/tools/).

**Privacy.** Your fonts, text and media never leave your Mac. Kinomat sends a short usage note to resistenza.es — see [Privacy](#privacy).

### Final result

<img src="Kinomat.gif" alt="A capital R in Industria Serif, widening and growing heavier over an orange photograph, back and forth." title="Kinomat — final result" width="320">

[The MP4 it was written as](Kinomat.mp4) — 1080 × 1920, 30 fps.

### Video

<a href="https://www.youtube.com/watch?v=QsPoWEuus3g"><img src="Kinomat-video.jpg?v=2" alt="Kinomat v1.18 — Plugin for Glyphs — the video, on YouTube" title="Kinomat v1.18 — Plugin for Glyphs — watch on YouTube" width="720"></a>

*Kinomat v1.18 — Plugin for Glyphs* — [watch on YouTube ↗](https://www.youtube.com/watch?v=QsPoWEuus3g)

### Installation

Unzip and double-click `Kinomat.glyphsPlugin`, or drop it into `~/Library/Application Support/Glyphs 4/Plugins/`. Restart Glyphs, then *Window ▸ Kinomat*. There is one panel at a time: choosing it again brings it to the front.

**A shortcut of your own.** Kinomat comes without one. In *Glyphs ▸ Settings ▸ Shortcuts* find **Kinomat**, click *Record shortcut* and press the keys — ⌘K, say. It stays through updates, and the *Conflicts* tab tells you if the keys are already taken.

<img src="Kinomat-shortcut.png" alt="Glyphs Settings, Shortcuts: the Shortcuts tab and the Kinomat row, with ⌘K recorded, outlined in orange." title="Kinomat — a shortcut of your own" width="620">

The Pro key goes in the top right of the panel, beside the name of the font: the button says *Insert Key* until it carries one, and what needs the key is marked **PRO** in the panel. One key opens Kinomat on **two computers**; *Deactivate*, in the same window, frees a place for another.

### The panel

The green button takes the panel to full screen, and the window's corner makes the whole of it larger or smaller.

The panel opens as you left it: every setting below is written down as you change it, a second after, and comes back the next time — however the window was closed, or Glyphs quit. Lanes return by axis tag, so a font with other axes keeps its own; media behind the word returns with the Pro key.

**PROJECT** — `Save…` and `Open…` write and read a `.rsztools` project: every setting below, the font excluded, since a project takes the font of the Glyphs file that is open. *Pro.*

**FONT** — `Export` picks which of the document's variable exports is filmed, naming each one, with the family in front where they do not all make the same one. The row appears only when there is more than one to choose. Changing it rebuilds the lanes around the new axes and carries the rest of the panel across.

A document with axes films its **variable font export** from *Font Info ▸ Exports*. A design space of one master and a **Virtual Master** (*Font Info ▸ Font ▸ Custom Parameters*), with the far end drawn in brace layers, is a variable font too: its axis gets a lane like any other. Without one, the panel opens on the static font of the master in front, with Size and Tracking for lanes, and the panel says so in orange beside the lanes. A variable export that fails — glyphs not compatible across masters — opens the same way, naming the glyphs. Bracket layers switch where their rule says, as in the Edit view, whichever layer of the master carries the rule, on the letters `calt` brings in too.

**TEXT**

| | |
|---|---|
| the box | what is filmed, one line per line. It opens on the text you typed the last time, and the first time on the font's own name. **Words between asterisks take turns**: `*Rome*Paris*Tokyo` shows one word at a time, each playing the whole animation for one Duration, so three words make a cycle three times as long. Text before the first asterisk stays put, and so does text after a closing asterisk and a space: `Superpop is *fun*bold*sweet*`. With Cycle on, the box is a list of glyphs and the asterisks are just asterisks |
| `From Edit view` | under the box, off when the panel opens: with the tick on, the text is the one of the Edit tab in front in Glyphs, and follows it as you type there. The box and `RTL text` go grey meanwhile, since the tab decides both; everything else works as ever. Take the tick off and what you had typed comes back with its colours. Glyphs with no Unicode come in as their letters: `a.ss01` as an *a* with *ss01* on, `f_i` as *f* and *i*; one that nothing spells is left out, and the panel names it. Of a tab of more than 200 letters, the line with the cursor. If the new text needs letters that are not exported yet, it comes when you go back to the panel, so Glyphs never stops while you type. A project opens with its own text |
| `RTL text` | under the box: the line is read from the right, for Arabic, Hebrew and the like. Punctuation and numbers land where that reader expects them, Letters and Words are laid out from the right, and the box itself reads from the right. With *From Edit view* it goes on by itself, for Arabic or Hebrew in a right-to-left tab. Saved in the project |
| `Size` | in points, on the canvas — with **Fit width** it is set for you, as wide as the canvas allows, and the field is hidden |
| `Leading` · `Track` | the distance between lines, as a percentage · letter-spacing, per thousand of the em, on top of the font's own kerning |
| `Rotate` · align | turns the text, in degrees, around the middle of the canvas · left, centre, right |
| `Ligatures` | **liga** standard ones, clig with them · **calt** contextual alternates, letters that change with their neighbours · **dlig** the discretionary ones. Measured as they are drawn. *Pro* |
| `Outlines` | the letters drawn as outlines only, in the Ink colour |
| `Onion` | onion skin: the frames just gone by stay behind the text as fading ghosts, one every 0.1 s — how many, 1 to 30, in the field. In the preview and in every export |
| a letter's set and colour | click a letter on the stage and its box opens. *OpenType*, when the font has stylistic sets for that letter: *Default*, *ss01*, *ss02*… switch that letter alone. *Color*: a hex to type, or any colour from the system's panel with *Color…*; an empty field gives back the Ink colour, *Clear all* does it for every letter. Both stay with the letter as the text is edited, are saved in the project and come out in every export |

**CANVAS**

| | |
|---|---|
| `Preset` | Reel / Story 9:16 · Post 1:1 · Post 4:5 · Portrait 3:4 · Post 5:4 · Landscape 16:9 · Square 2000 · Custom |
| `Size` | width × height in pixels, if none of those fits |
| `Stage`, `Ink` | the two colours, by picker or by hex. The **⇄** between them is the film in negative |
| `Opacity` | how much of the Ink shows, 0 to 100 %: the stage or the background shows through the letters, and overlapping letters do not darken |

**BACKGROUND** — *Pro.*

| | |
|---|---|
| `Media` | an image or a video behind the word — png, jpg, heic, tif, gif, bmp, webp · mov, mp4, m4v. **✕** takes it away |
| `Real time` | a video behind sets the film's length and speed; switched off, Duration and fps are yours again |
| `Zoom`, `Rotate`, `Speed` | how large the media is drawn, which way round, and how fast a video runs |
| `Colorize` | the media in two colours of your choosing — one for its darks, one for its lights — with its own **⇄** |
| `Bright`, `Contrast` | over the media only: the word is never touched |

**MOTION**

| | |
|---|---|
| `Cycle` | instead of the text, one glyph at a time: the ones typed in the box (a line each, one above the other, with more lines), or every glyph of the font with a Unicode value when the box is empty. Each glyph stays on screen 0.3 s, always forward, while the axes move as set: a long list makes the cycle longer, up to 18 s, and the panel says so beside the lanes. Glyphs whose curves cannot be made compatible between masters are left out, and the panel says how many |
| `Duration` | seconds, and `fps` frames a second |
| `Easing` | Linear · Ease In · Ease Out · Ease In-Out · Sine In-Out · Expo In-Out · Back In-Out · Elastic Out · Bounce Out |
| `Loop` | **Ping-pong** out and back · **Restart** out and from the start again · **Play once** · **Shuffle** (Pro) each letter (or word, or line) jumps on its own to random values of the ticked lanes — the field beside it is how many changes a second, **↻** draws again |
| `Animate` | **Whole** the text as one, every line together · **Words** · **Letters**, each piece a step behind the one before. A single word has nothing to divide, and the panel says so |
| `Repeat` | how many times the loop runs in the MP4. Beside it, how long the MP4 comes out: Duration × Repeat, or one loop with Play once. A GIF plays one loop, forever |

**THE LANES** — one per axis, then **Size** and **Tracking**, always. With axes those two start switched off; with none they are the whole film.

| | |
|---|---|
| the tick beside the name | this axis moves. Unticked, it stands still |
| diamond or circle | a **diamond** is an end of a movement, **from** and **to**: a ticked lane has two. A **circle** is one value: an unticked lane has one, and drags to the value the axis stands at |
| `from → to` | where the axis starts and ends. The diamonds on the track do the same by hand |
| **⇄** before `from → to` | Reverse: this lane runs from its To back to its From, orange when it is on — in every Loop, with Alternate, Random and Cycle. The fields keep what was typed |
| the number in orange | where the axis is, right now, in the frame on the stage |
| `Alternate` | the lanes one after another, each adding to the ones before |
| `Random` | every lane starts from its own point of the loop, drawn when it was ticked |
| `Show Sliders` | draws the lanes in the film itself. With it on, each lane gets a **Hide** box to leave its own slider out |
| `Instances` | the moving axes stop on the font's named instances on the way — Regular, Bold… — 0.4 s on each, a quarter of a second at least for every move. When the Duration leaves too little time the cycle grows, and the line beside the lanes says how long it runs |

**THE BAR** — `MP4`, `GIF`, `PNG sequence`, `HTML`. *Pro.*

**HTML** writes a folder named as you choose, with the page inside and a `fonts/` folder holding the variable font. The page plays the film in the font itself, frame by frame as Kinomat set it: the letters stay text, sharp at any size, and the page weighs a few kilobytes where a film weighs megabytes. It fills the browser window and loops; a click pauses it. Arabic and Hebrew stand as they do in the film, joined and coloured letter by letter, in any browser: for those the font in `fonts/` is a copy that only serves the page. Keep the folder together when you move it. A backdrop goes in `images/` beside the font; a video backdrop comes out as its first frame. Fonts travel with the page, so share it only where the licence allows.

Beside them, how large the film comes out — **1×** the canvas, 1.5×, 2× — and the codec: **H.264**, which plays everywhere, or **HEVC**, a finer edge on coloured letters and a film that plays on Apple's machines and nowhere else. The status line says what was written, how large, and in which of the two. When a newer Kinomat is out, an orange **Update Kinomat ↗** appears in the bar: update it in *Window ▸ Plugin Manager*, or click it for this page.

### Privacy

Everything Kinomat films — the font, the text, images and videos — stays on your Mac. The exports are written on your Mac too.

Kinomat goes online for three things only:

| | |
|---|---|
| **Usage note** | each time the panel opens and each time a film is exported, to `resistenza.es/tools/track.php`: the event and the plugin and Glyphs versions and, when a Pro key is entered, the key — so the use is linked to the purchase. Without a key it stays anonymous |
| **Pro key** | when a key is entered, and at most once a day after that, `resistenza.es/tools/activate.php` is asked whether it may run on this Mac. It gets the key and a one-way code made from the Mac's hardware id and the key, and answers with the name the key was sold to. For each key the site keeps the codes of its two computers, with the first and the last day they were seen; *Deactivate* erases this one |
| **Updates** | about once an hour, the version number of the latest Kinomat is read from GitHub. Nothing is sent |

Without a key, nothing tells your copy apart. With one, that code does, to count the two computers: the hardware id itself never leaves your Mac, and the code cannot be turned back into it. Nothing else is collected: no name, email, computer name or serial number, no file names, nothing about your font. Like any web request, these reach the server with your IP address, which the host keeps in its ordinary access logs.

### Requirements

Glyphs 3 or Glyphs 4, macOS 10.15 or later. MP4 and GIF are written by the system's own encoders, so nothing else has to be installed.

The **space bar** plays and pauses the film. While you write in the text box it is a space: click anywhere else in the panel and it is the film’s again.

The preview plays while the panel is the window in front, and waits where it was when you work elsewhere, so Kinomat costs nothing in the background.

### License

Copyright 2026 Giuseppe Salerno / Resistenza Type [rsztype.com](https://rsztype.com).

You may use, modify, and distribute this plugin freely. It is provided as-is, without warranty of any kind.
