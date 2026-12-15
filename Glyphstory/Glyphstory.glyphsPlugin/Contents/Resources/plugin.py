# encoding: utf-8
"""
Glyphstory — Photoshop's History panel, for the glyph you are drawing.

Every change to the layer in front becomes a state with a name ("Move Nodes", "Add Path",
"Add Corner"…) and a small picture of the glyph as it was. Click a state and the layer goes back
to it; the states after it turn grey, and they stay there until you do something new, as in
Photoshop. Glyphs' own Undo and Redo move along the same list, one step or many.

Hover a state and its outline shows, in orange, behind the glyph in the edit view; click the eye
column on its left to keep it there while you draw. The History Brush, as Glyphs has it: right
click a state, Restore Selected Nodes, and only the nodes you selected go back to where they
were in that state.

Snapshots sit above the states: the first one is the layer as History first saw it, named after
the glyph; the camera adds one. The first button makes a new layer from the state (Photoshop's
"new document from state"), the trash can deletes. The ☰ menu at the top has the rest: step
forward and back, copy a state to the background, clear and purge, and the options — how many
states to keep, non-linear history, the first snapshot, merging nudges into one state.

0.86: ☰ ▸ Keep History Next to the Font keeps the font's history in a file beside it too
(Takk.glyphstory), written when the font is saved or closed, so that it travels with the font.

0.87: the .glyphstory files have their own icon in the Finder.

0.84: the panel lives in the left sidebar of every Edit tab (the clock), instead of a window of
its own. On a Glyphs without that sidebar it opens as a window from Window ▸ Glyphstory, as before.

The history is kept for every layer, from the moment Glyphs starts, whether the panel is open or
not, and it is written to disk (~/Library/Application Support/es.resistenza.Glyphstory, a folder per font,
a file per layer): reopen the font tomorrow and it is all still there — also after saving it under
another name or moving it, since a layer missing from its font's folder is looked for in the others.
"Purge Old Histories" removes the fonts not touched for three months. It keeps the outlines, the
components, the anchors, the corner, cap, segment and brush components, the hints and the width.
"""
from __future__ import division, print_function, unicode_literals

import os
import sys
import time
import traceback

import objc
from AppKit import (NSAffineTransform, NSAlert, NSApplication, NSAppearanceNameAqua, NSAppearanceNameDarkAqua,
	NSAttributedString, NSBezierPath, NSColor, NSEvent, NSFont, NSFontAttributeName, NSGraphicsContext,
	NSForegroundColorAttributeName, NSImage, NSMenu, NSMenuItem, NSNotificationCenter, NSScrollView, NSTextField,
	NSTrackingArea, NSView, NSViewController, NSViewHeightSizable, NSViewMaxYMargin, NSViewMinYMargin,
	NSViewWidthSizable)
from Foundation import NSFileManager, NSMakePoint, NSMakeRect, NSMakeSize, NSObject, NSPoint, NSURL
from GlyphsApp import (GSAnchor, GSComponent, GSGuide, GSHint, GSLayer, GSNode, GSPath, Glyphs, DRAWBACKGROUND, DOCUMENTCLOSED,
	DOCUMENTWASSAVED, UPDATEINTERFACE, WINDOW_MENU)
try:
	from GlyphsApp import GSSHARP, GSSMOOTH
	PLAIN = (int(GSSHARP), int(GSSMOOTH))
except Exception:
	PLAIN = (0, 100)
from GlyphsApp.plugins import GeneralPlugin
from PyObjCTools.AppHelper import callLater

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
	sys.path.insert(0, HERE)

from history import model  # noqa: E402

def _version():
	"""The version in the bundle's Info.plist: one number to change, not two (0.83 showed 0.81)."""
	try:
		import plistlib
		with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "Info.plist"), "rb") as f:
			return str(plistlib.load(f)["CFBundleShortVersionString"])
	except Exception:
		return "?"


VERSION = _version()


def fileIcon(path):
	"""The Finder icon of a .glyphstory file: a page with the clock that reads as a G. It is kept on
	the file itself, so it is set again after every write (which replaces the file)."""
	try:
		from AppKit import NSWorkspace
		image = NSImage.alloc().initWithContentsOfFile_(os.path.join(HERE, "fileIcon.png"))
		if image is not None:
			NSWorkspace.sharedWorkspace().setIcon_forFile_options_(image, path, 0)
	except Exception:
		print("Glyphstory — icon:\n%s" % traceback.format_exc())

KEY = "com.rsztype.History."

HEADER_H = 26.0
BAR_H = 30.0
SNAP_H = 44.0           # a snapshot's row
SNAP_THUMB = 34.0
STATE_H = 26.0          # a state's row
STATE_THUMB = 20.0
LEFT = 26.0             # the column on the left: Photoshop's history brush, here the eye
GAP = 9.0               # between the snapshots and the states
STATE_CHOICES = (20, 50, 100, 200, 500)
MOUSE_POLL = 0.08       # seconds between looks while a drag goes on
MAX_LAYERS = 64         # selected layers watched at once: a transformation of many glyphs reaches each
STALE_DAYS = 90         # "Purge Old Histories": fonts whose history was not written for this long
THUMB_PAD = 1.5         # the glyph kept this far inside its square

# NSTrackingArea options: mouse moved, entered and exited, always, in the visible rect
TRACKING = 0x02 | 0x01 | 0x80 | 0x200


# ----------------------------------------------------------------------
# options, kept in Glyphs' defaults
# ----------------------------------------------------------------------
def readOptions():
	d = Glyphs.defaults

	def flag(name, default):
		v = d[KEY + name]
		return default if v is None else bool(v)

	try:
		n = int(d[KEY + "maxStates"] or 50)
	except (TypeError, ValueError):
		n = 50
	o = model.Options(maxStates=n, nonLinear=flag("nonLinear", False),
		firstSnapshot=flag("firstSnapshot", True), mergeMoves=flag("mergeMoves", False))
	o.ghost = flag("ghost", True)
	return o


def writeOption(name, value):
	Glyphs.defaults[KEY + name] = value


# ----------------------------------------------------------------------
# colours: Photoshop's greys, in the dark appearance and in the light one
# ----------------------------------------------------------------------
def isDark(view=None):
	try:
		owner = view if view is not None else NSApplication.sharedApplication()
		best = owner.effectiveAppearance().bestMatchFromAppearancesWithNames_(
			[NSAppearanceNameAqua, NSAppearanceNameDarkAqua])
		return best == NSAppearanceNameDarkAqua
	except Exception:
		return False


def grey(v, a=1.0):
	return NSColor.colorWithSRGBRed_green_blue_alpha_(v, v, v, a)


def orange(a=1.0):
	return NSColor.colorWithSRGBRed_green_blue_alpha_(1.0, 0x4D / 255.0, 0.0, a)


def palette(view=None):
	if isDark(view):
		return {"bg": grey(0.196), "selected": grey(0.33), "hover": grey(0.255), "line": grey(0.27),
			"text": grey(0.86), "dim": grey(0.47), "bar": grey(0.165), "icon": grey(0.78),
			"iconOff": grey(0.40), "thumbEdge": grey(0.08)}
	return {"bg": grey(0.94), "selected": grey(0.80), "hover": grey(0.885), "line": grey(0.83),
		"text": grey(0.12), "dim": grey(0.58), "bar": grey(0.90), "icon": grey(0.25),
		"iconOff": grey(0.68), "thumbEdge": grey(0.62)}


def drawText(text, x, y, size, colour, bold=False, right=None):
	font = NSFont.boldSystemFontOfSize_(size) if bold else NSFont.systemFontOfSize_(size)
	s = NSAttributedString.alloc().initWithString_attributes_(text, {
		NSFontAttributeName: font, NSForegroundColorAttributeName: colour})
	if right is not None:
		x = right - s.size().width
	s.drawAtPoint_(NSMakePoint(x, y))
	return s.size()


def when(t):
	"""A state's time: the hour today, the day before that."""
	if not t:
		return ""
	lt = time.localtime(t)
	if time.strftime("%Y%m%d", lt) == time.strftime("%Y%m%d"):
		return time.strftime("%H:%M:%S", lt)
	return time.strftime("%d %b %H:%M", lt)


# ----------------------------------------------------------------------
# the pictures of the glyph
# ----------------------------------------------------------------------
def pathOf(data, font, layerId):
	"""The outline of a state as (closed, open): two NSBezierPaths in font units, built from the
	data — the closed paths to fill, the open ones to draw as lines — with the components as their
	glyphs look now. Used when the layer's own drawing of that moment is not at hand (a state read
	back from disk)."""
	filled = NSBezierPath.bezierPath()
	lines = NSBezierPath.bezierPath()
	for item in data["s"]:
		if item[0] == "p":
			nodes = item[2]
			if not nodes:
				continue
			closed = item[1]
			bez = filled if closed else lines
			if closed:
				start = nodes[-1]
				rest = nodes
			else:
				start = nodes[0]
				rest = nodes[1:]
			bez.moveToPoint_(NSMakePoint(start[0], start[1]))
			last = start
			offs = []
			for nd in rest:
				x, y, kind = nd[0], nd[1], nd[2]
				if kind == "offcurve":
					offs.append((x, y))
					continue
				if len(offs) == 2 and kind == "curve":
					bez.curveToPoint_controlPoint1_controlPoint2_(NSMakePoint(x, y),
						NSMakePoint(*offs[0]), NSMakePoint(*offs[1]))
				elif offs:
					pts = [tuple(last[:2])] + offs + [(x, y)]
					if len(pts) == 3:
						(x0, y0), (qx, qy), (x1, y1) = pts
						bez.curveToPoint_controlPoint1_controlPoint2_(NSMakePoint(x1, y1),
							NSMakePoint(x0 + 2 / 3 * (qx - x0), y0 + 2 / 3 * (qy - y0)),
							NSMakePoint(x1 + 2 / 3 * (qx - x1), y1 + 2 / 3 * (qy - y1)))
					else:
						for p in pts[1:]:
							bez.lineToPoint_(NSMakePoint(*p))
				else:
					bez.lineToPoint_(NSMakePoint(x, y))
				offs = []
				last = (x, y)
			if closed:
				bez.closePath()
		else:
			try:
				glyph = font.glyphs[item[1]]
				other = glyph.layers[layerId] if glyph is not None else None
				if other is None and glyph is not None:
					other = glyph.layers[0]
				if other is not None:
					t = NSAffineTransform.transform()
					t.setTransformStruct_(tuple(item[2]))
					for target, p in ((filled, other.completeBezierPath), (lines, openPathOf(other))):
						if p is not None:
							p = p.copy()
							p.transformUsingAffineTransform_(t)
							target.appendBezierPath_(p)
			except Exception:
				pass
	return filled, lines


def openPathOf(layer):
	"""The open paths of a layer, drawn: Glyphs keeps them apart from completeBezierPath."""
	try:
		return layer.completeOpenBezierPath
	except Exception:
		return None


def drawingOf(layer):
	"""The layer's own drawing right now, (closed, open), components and corners included."""
	o = openPathOf(layer)
	return (layer.completeBezierPath.copy(), o.copy() if o is not None else NSBezierPath.bezierPath())


def isBlank(pair):
	return pair is None or all(p is None or p.isEmpty() for p in pair)


class Thumbs(object):
	"""The outline of each state, by state. A state recorded in this session keeps the layer's own
	complete drawing of that moment — corners, caps and components included; one read from disk
	is built from its data."""

	def __init__(self):
		self.cache = {}

	def remember(self, data, layerId, bez):
		"""`bez`: (closed, open), as drawingOf gives it."""
		if bez is None:
			return
		if len(self.cache) > 2000:
			self.cache.clear()
		self.cache[(model.signature(data), layerId)] = bez

	def get(self, data, font, layerId):
		key = (model.signature(data), layerId)
		bez = self.cache.get(key)
		if bez is None:
			if len(self.cache) > 2000:
				self.cache.clear()
			bez = pathOf(data, font, layerId)
			self.cache[key] = bez
		return bez


def drawThumb(bez, width, box, upm, alpha, pal):
	"""The glyph black on a white square, as Photoshop shows its documents; in a flipped view."""
	NSColor.whiteColor().colorWithAlphaComponent_(alpha).set()
	NSBezierPath.fillRect_(box)
	pal["thumbEdge"].set()
	NSBezierPath.strokeRect_(NSMakeRect(box.origin.x + 0.5, box.origin.y + 0.5, box.size.width - 1, box.size.height - 1))
	if isBlank(bez):
		return
	filled, lines = bez
	upm = float(upm or 1000)
	H = box.size.height
	scale = H * 0.86 / upm
	rects = [p.bounds() for p in (filled, lines) if not p.isEmpty()]
	left = min(r.origin.x for r in rects)
	right = max(r.origin.x + r.size.width for r in rects)
	bottom = min(r.origin.y for r in rects)
	top = max(r.origin.y + r.size.height for r in rects)
	w = width
	if not w:
		w = left + right
	if w * scale > box.size.width * 0.9:
		scale = box.size.width * 0.9 / w
	# the baseline stays at the same height in every square; a glyph reaching higher or lower than
	# the square (tall marks, deep descenders) is made smaller to fit
	if top > 0:
		scale = min(scale, (H * 0.76 - THUMB_PAD) / top)
	if bottom < 0:
		scale = min(scale, (H * 0.24 - THUMB_PAD) / -bottom)
	NSGraphicsContext.saveGraphicsState()
	NSBezierPath.clipRect_(box)
	try:
		_drawGlyph(filled, lines, box, w, scale, alpha)
	finally:
		NSGraphicsContext.restoreGraphicsState()


def _drawGlyph(filled, lines, box, w, scale, alpha):
	t = NSAffineTransform.transform()
	t.translateXBy_yBy_(box.origin.x + box.size.width / 2 - w * scale / 2,
		box.origin.y + box.size.height * 0.76)
	t.scaleXBy_yBy_(scale, -scale)
	NSColor.blackColor().colorWithAlphaComponent_(alpha).set()
	if not filled.isEmpty():
		p = filled.copy()
		p.transformUsingAffineTransform_(t)
		# non-zero, as Glyphs draws: overlapping contours and components stay filled, and a counter
		# is a counter because it runs the other way
		p.setWindingRule_(0)
		p.fill()
	if not lines.isEmpty():
		# open paths: a line, or they would not show at all
		p = lines.copy()
		p.transformUsingAffineTransform_(t)
		p.setLineWidth_(1.0)
		p.setLineCapStyle_(1)
		p.setLineJoinStyle_(1)
		p.stroke()


# ----------------------------------------------------------------------
# the icons, drawn as Photoshop draws them
# ----------------------------------------------------------------------
def _stroke(p):
	p.setLineWidth_(1.2)
	p.stroke()


def cameraIcon(r, colour):
	colour.set()
	cx, cy = r.origin.x + r.size.width / 2, r.origin.y + r.size.height / 2
	_stroke(NSBezierPath.bezierPathWithRoundedRect_xRadius_yRadius_(NSMakeRect(cx - 7.5, cy - 4, 15, 10), 2, 2))
	NSBezierPath.bezierPathWithRect_(NSMakeRect(cx - 3, cy - 6, 6, 2)).fill()
	_stroke(NSBezierPath.bezierPathWithOvalInRect_(NSMakeRect(cx - 3, cy - 2, 6, 6)))


def trashIcon(r, colour):
	colour.set()
	cx, cy = r.origin.x + r.size.width / 2, r.origin.y + r.size.height / 2
	lid = NSBezierPath.bezierPath()
	lid.moveToPoint_(NSMakePoint(cx - 6.5, cy - 5))
	lid.lineToPoint_(NSMakePoint(cx + 6.5, cy - 5))
	lid.moveToPoint_(NSMakePoint(cx - 2, cy - 5))
	lid.lineToPoint_(NSMakePoint(cx - 2, cy - 7))
	lid.lineToPoint_(NSMakePoint(cx + 2, cy - 7))
	lid.lineToPoint_(NSMakePoint(cx + 2, cy - 5))
	_stroke(lid)
	can = NSBezierPath.bezierPath()
	can.moveToPoint_(NSMakePoint(cx - 5, cy - 3))
	can.lineToPoint_(NSMakePoint(cx - 4, cy + 7))
	can.lineToPoint_(NSMakePoint(cx + 4, cy + 7))
	can.lineToPoint_(NSMakePoint(cx + 5, cy - 3))
	can.moveToPoint_(NSMakePoint(cx - 1.5, cy - 1))
	can.lineToPoint_(NSMakePoint(cx - 1.5, cy + 5))
	can.moveToPoint_(NSMakePoint(cx + 1.5, cy - 1))
	can.lineToPoint_(NSMakePoint(cx + 1.5, cy + 5))
	_stroke(can)


def newLayerIcon(r, colour):
	"""A page with a folded corner and a plus: new layer from state."""
	colour.set()
	cx, cy = r.origin.x + r.size.width / 2, r.origin.y + r.size.height / 2
	page = NSBezierPath.bezierPath()
	page.moveToPoint_(NSMakePoint(cx - 5, cy - 7))
	page.lineToPoint_(NSMakePoint(cx + 2, cy - 7))
	page.lineToPoint_(NSMakePoint(cx + 5, cy - 4))
	page.lineToPoint_(NSMakePoint(cx + 5, cy + 7))
	page.lineToPoint_(NSMakePoint(cx - 5, cy + 7))
	page.closePath()
	_stroke(page)
	plus = NSBezierPath.bezierPath()
	plus.moveToPoint_(NSMakePoint(cx - 2.5, cy + 1.5))
	plus.lineToPoint_(NSMakePoint(cx + 2.5, cy + 1.5))
	plus.moveToPoint_(NSMakePoint(cx, cy - 1))
	plus.lineToPoint_(NSMakePoint(cx, cy + 4))
	_stroke(plus)


def menuIcon(r, colour):
	colour.set()
	cx, cy = r.origin.x + r.size.width / 2, r.origin.y + r.size.height / 2
	for dy in (-4, 0, 4):
		NSBezierPath.fillRect_(NSMakeRect(cx - 6, cy + dy - 0.6, 12, 1.2))


def eyeIcon(r, colour, filled=True):
	colour.set()
	cx, cy = r.origin.x + r.size.width / 2, r.origin.y + r.size.height / 2
	eye = NSBezierPath.bezierPath()
	eye.moveToPoint_(NSMakePoint(cx - 7, cy))
	eye.curveToPoint_controlPoint1_controlPoint2_(NSMakePoint(cx + 7, cy), NSMakePoint(cx - 3, cy - 6), NSMakePoint(cx + 3, cy - 6))
	eye.curveToPoint_controlPoint1_controlPoint2_(NSMakePoint(cx - 7, cy), NSMakePoint(cx + 3, cy + 6), NSMakePoint(cx - 3, cy + 6))
	eye.closePath()
	_stroke(eye)
	pupil = NSBezierPath.bezierPathWithOvalInRect_(NSMakeRect(cx - 2.2, cy - 2.2, 4.4, 4.4))
	if filled:
		pupil.fill()
	else:
		_stroke(pupil)


# ----------------------------------------------------------------------
# the views
# ----------------------------------------------------------------------
class RSZHistoryListView(NSView):

	def isFlipped(self):
		return True

	def mouseDownCanMoveWindow(self):
		# a click in the glass of the sidebar must reach the list, not start a window drag
		return False

	def acceptsFirstResponder(self):
		return True

	def acceptsFirstMouse_(self, event):
		return True

	def drawRect_(self, rect):
		try:
			self.rszOwner.drawList(self.bounds())
		except Exception:
			print("Glyphstory — draw:\n%s" % traceback.format_exc())

	def updateTrackingAreas(self):
		objc.super(RSZHistoryListView, self).updateTrackingAreas()
		for area in list(self.trackingAreas()):
			self.removeTrackingArea_(area)
		self.addTrackingArea_(NSTrackingArea.alloc().initWithRect_options_owner_userInfo_(
			self.bounds(), TRACKING, self, None))

	def mouseMoved_(self, event):
		try:
			p = self.convertPoint_fromView_(event.locationInWindow(), None)
			self.rszOwner.hoverAt(p)
		except Exception:
			print("Glyphstory — hover:\n%s" % traceback.format_exc())

	def mouseExited_(self, event):
		try:
			self.rszOwner.hoverAt(None)
		except Exception:
			pass

	def mouseDown_(self, event):
		try:
			self.window().makeFirstResponder_(self)
			p = self.convertPoint_fromView_(event.locationInWindow(), None)
			self.rszOwner.listClicked(p, event.clickCount())
		except Exception:
			print("Glyphstory — click:\n%s" % traceback.format_exc())

	def keyDown_(self, event):
		try:
			if not self.rszOwner.keyPressed(event.keyCode()):
				objc.super(RSZHistoryListView, self).keyDown_(event)
		except Exception:
			print("Glyphstory — key:\n%s" % traceback.format_exc())

	def menuForEvent_(self, event):
		try:
			p = self.convertPoint_fromView_(event.locationInWindow(), None)
			return self.rszOwner.rowMenu(p)
		except Exception:
			print("Glyphstory — menu:\n%s" % traceback.format_exc())
			return None


class RSZHistoryBarView(NSView):

	def isFlipped(self):
		return True

	def mouseDownCanMoveWindow(self):
		return False

	def acceptsFirstMouse_(self, event):
		return True

	def drawRect_(self, rect):
		try:
			self.rszOwner.drawBar(self, self.bounds(), self.rszHeader)
		except Exception:
			print("Glyphstory — bar:\n%s" % traceback.format_exc())

	def mouseDown_(self, event):
		try:
			p = self.convertPoint_fromView_(event.locationInWindow(), None)
			self.rszOwner.barClicked(self, p, self.bounds(), self.rszHeader)
		except Exception:
			print("Glyphstory — bar click:\n%s" % traceback.format_exc())


class RSZHistoryMenuTarget(NSObject):
	"""Receives every menu's actions; each item carries what to do in its represented object."""

	def act_(self, sender):
		try:
			self.rszOwner.menuAction(sender.representedObject())
		except Exception:
			print("Glyphstory — menu action:\n%s" % traceback.format_exc())

	def clipResized_(self, notification):
		try:
			self.rszOwner.layout()
		except Exception:
			pass


# ----------------------------------------------------------------------
# the left sidebar of the Edit tab (Glyphs 4): one controller, and one panel, per Edit tab
# ----------------------------------------------------------------------
PLUGIN = None    # the plug-in, for the controllers Glyphs makes
SIDEBAR_CLASS = None


def sidebarClass():
	"""The controller class, made once: a second definition under the same Objective-C name fails, and the
	protocol has to be named in the class statement or Glyphs refuses it ("invalid left Sidebar
	Controller")."""
	global SIDEBAR_CLASS
	if SIDEBAR_CLASS is not None:
		return SIDEBAR_CLASS
	try:
		SIDEBAR_CLASS = objc.lookUpClass("RSZGlyphstorySidebar")
		return SIDEBAR_CLASS
	except objc.nosuchclass_error:
		pass
	proto = objc.protocolNamed("GSEditViewSidebarControllerProtocol")

	class RSZGlyphstorySidebar(NSViewController, protocols=[proto]):

		@classmethod
		def title(cls):
			return "Glyphstory"

		@classmethod
		def tabBarImage(cls):
			image = None
			try:
				image = NSImage.imageWithSystemSymbolName_accessibilityDescription_(
					"clock.arrow.circlepath", "Glyphstory")
			except Exception:
				pass
			return image

		def loadView(self):
			view = NSView.alloc().initWithFrame_(NSMakeRect(0, 0, 250, 480))
			view.setAutoresizingMask_(NSViewWidthSizable | NSViewHeightSizable)
			self.setView_(view)
			try:
				self.rszPanel = HistoryPanel(PLUGIN, view)
				PLUGIN.panels.append(self.rszPanel)
			except Exception:
				print("Glyphstory — sidebar:\n%s" % traceback.format_exc())

		def setController_(self, controller):
			self.rszController = controller
			try:
				self.setTitle_("Glyphstory")
			except Exception:
				pass

		def controller(self):
			return getattr(self, "rszController", None)

		def viewDidAppear(self):
			objc.super(RSZGlyphstorySidebar, self).viewDidAppear()
			try:
				PLUGIN.interfaceUpdated(None, force=True)
			except Exception:
				print("Glyphstory — sidebar:\n%s" % traceback.format_exc())

		def viewDidDisappear(self):
			objc.super(RSZGlyphstorySidebar, self).viewDidDisappear()
			try:
				panel = getattr(self, "rszPanel", None)
				if panel is not None:
					panel.hover = None
				PLUGIN.redraw()
				PLUGIN.saveAll()
			except Exception:
				pass

	SIDEBAR_CLASS = RSZGlyphstorySidebar
	return SIDEBAR_CLASS


# ----------------------------------------------------------------------
# the window
# ----------------------------------------------------------------------
class HistoryPanel(object):
	"""
	The list, its header and its bar, built inside a host view: the view of a left sidebar tab
	(0.84, one panel per Edit tab), or, on a Glyphs without that sidebar, a floating window.
	In the sidebar no background is painted: the sidebar has its own material.
	"""

	def __init__(self, plugin, host=None):
		self.plugin = plugin
		self.font = None
		self.layer = None
		self.h = None
		self.hover = None           # ("state" | "snap", index)
		self.w = None
		self.sidebar = host is not None
		if host is None:
			import vanilla
			w = vanilla.FloatingWindow((250, 470), "Glyphstory %s" % VERSION, minSize=(210, 240),
				autosaveName="com.rsztype.History.window")
			w.bind("close", self.closed)
			self.w = w
			host = w.getNSWindow().contentView()
		self.host = host
		b = host.bounds()
		W, H = b.size.width, b.size.height
		self.list = RSZHistoryListView.alloc().initWithFrame_(NSMakeRect(0, 0, W, 400))
		self.list.rszOwner = self
		self.list.setAutoresizingMask_(NSViewWidthSizable)
		self.scroll = NSScrollView.alloc().initWithFrame_(NSMakeRect(0, BAR_H, W, max(H - HEADER_H - BAR_H, 10)))
		self.scroll.setAutoresizingMask_(NSViewWidthSizable | NSViewHeightSizable)
		self.scroll.setHasVerticalScroller_(True)
		self.scroll.setHasHorizontalScroller_(False)
		self.scroll.setAutohidesScrollers_(True)
		self.scroll.setDrawsBackground_(not self.sidebar)
		self.scroll.setDocumentView_(self.list)
		host.addSubview_(self.scroll)
		views = []
		for header, frame, mask in (
				(True, NSMakeRect(0, H - HEADER_H, W, HEADER_H), NSViewWidthSizable | NSViewMinYMargin),
				(False, NSMakeRect(0, 0, W, BAR_H), NSViewWidthSizable | NSViewMaxYMargin)):
			v = RSZHistoryBarView.alloc().initWithFrame_(frame)
			v.rszOwner = self
			v.rszHeader = header
			v.setAutoresizingMask_(mask)
			host.addSubview_(v)
			views.append(v)
		self.headerView, self.barView = views
		self.target = RSZHistoryMenuTarget.alloc().init()
		self.target.rszOwner = self
		self.scroll.contentView().setPostsFrameChangedNotifications_(True)
		self.scrollWatcher = RSZHistoryMenuTarget.alloc().init()
		self.scrollWatcher.rszOwner = self
		NSNotificationCenter.defaultCenter().addObserver_selector_name_object_(
			self.scrollWatcher, "clipResized:", "NSViewFrameDidChangeNotification", self.scroll.contentView())
		if self.w is not None:
			self.w.open()
			self.w.getNSWindow().makeFirstResponder_(self.list)

	def onScreen(self):
		"""Shown now: its tab in front, in a window. A panel of a tab behind or closed is not."""
		try:
			win = self.host.window()
			return win is not None and not self.host.isHiddenOrHasHiddenAncestor()
		except Exception:
			return False

	@property
	def options(self):
		return self.plugin.options

	# -- what is shown
	def show(self, font, layer, h, scroll=True):
		if layer is not self.layer or h is not self.h:
			self.hover = None
		self.font, self.layer, self.h = font, layer, h
		self.layout()
		if scroll:
			self.scrollToCurrent()
		self.headerView.setNeedsDisplay_(True)
		self.barView.setNeedsDisplay_(True)

	def rows(self):
		"""Every row, top to bottom: (kind, index, y, height)."""
		out = []
		y = 0.0
		if self.h is None:
			return out, y
		for i in range(len(self.h.snapshots)):
			out.append(("snap", i, y, SNAP_H))
			y += SNAP_H
		y += GAP
		for i in range(len(self.h.states)):
			out.append(("state", i, y, STATE_H))
			y += STATE_H
		return out, y

	def layout(self):
		_, height = self.rows()
		clip = self.scroll.contentView().bounds()
		self.list.setFrameSize_(NSMakeSize(clip.size.width, max(height, clip.size.height)))
		self.list.setNeedsDisplay_(True)

	def resized(self, sender=None):
		self.layout()

	def selected(self):
		if self.h is None:
			return None
		if self.h.snapshot is not None:
			return ("snap", self.h.snapshot)
		return ("state", self.h.current)

	def scrollToCurrent(self):
		sel = self.selected()
		for kind, i, y, hgt in self.rows()[0]:
			if (kind, i) == sel:
				self.list.scrollRectToVisible_(NSMakeRect(0, y, 10, hgt))
				return

	# -- drawing
	def drawList(self, bounds):
		pal = palette(self.list)
		if not self.sidebar:
			pal["bg"].set()
			NSBezierPath.fillRect_(bounds)
		if self.h is None or self.layer is None:
			drawText("Open a glyph in an Edit tab", 12, 12, 11, pal["dim"])
			drawText("to see its history.", 12, 27, 11, pal["dim"])
			return
		upm = getattr(self.font, "upm", 1000)
		layerId = self.layer.layerId
		W = bounds.size.width
		sel = self.selected()
		thumbs = self.plugin.thumbs
		for kind, i, y, hgt in self.rows()[0]:
			if kind == "snap":
				item = self.h.snapshots[i]
				dim = False
				thumb = SNAP_THUMB
			else:
				item = self.h.states[i]
				dim = self.h.dimmed(i, self.options)
				thumb = STATE_THUMB
			if (kind, i) == sel:
				pal["selected"].set()
				NSBezierPath.fillRect_(NSMakeRect(0, y, W, hgt))
			elif (kind, i) == self.hover:
				pal["hover"].set()
				NSBezierPath.fillRect_(NSMakeRect(0, y, W, hgt))
			eye = NSMakeRect(2, y + (hgt - 14) / 2, LEFT - 4, 14)
			if self.h.compare == (kind, i):
				eyeIcon(eye, orange())
			elif (kind, i) == self.hover:
				eyeIcon(eye, pal["iconOff"], filled=False)
			box = NSMakeRect(LEFT, y + (hgt - thumb) / 2, thumb, thumb)
			bez = thumbs.get(item["d"], self.font, layerId)
			drawThumb(bez, item["d"]["w"], box, upm, 0.45 if dim else 1.0, pal)
			colour = pal["dim"] if dim else pal["text"]
			drawText(item["n"], LEFT + thumb + 9, y + hgt / 2 - 8, 12, colour)
			if (kind, i) == self.hover and item.get("t"):
				drawText(when(item["t"]), 0, y + hgt / 2 - 6.5, 9.5, pal["dim"], right=W - 8)
		if self.h.snapshots:
			y = len(self.h.snapshots) * SNAP_H + GAP / 2
			pal["line"].set()
			NSBezierPath.fillRect_(NSMakeRect(0, y - 0.5, W, 1))

	def headerButton(self, bounds):
		return NSMakeRect(bounds.size.width - 30, 1, 26, 24)

	def purgeAllButton(self, bounds):
		"""The text button in the bar, left of the icons: Purge All."""
		W = bounds.size.width
		if W < 240:
			return None
		return NSMakeRect(W - 134, 5, 62, 20)

	def barButtons(self, bounds):
		W = bounds.size.width
		# 0.85: the "new layer" button is gone from the bar; the same is in the menus (☰ and the row's)
		return (NSMakeRect(W - 64, 3, 26, 24), NSMakeRect(W - 34, 3, 26, 24))

	def drawBar(self, view, bounds, header):
		pal = palette(view)
		if not self.sidebar:
			pal["bar"].set()
			NSBezierPath.fillRect_(bounds)
		pal["line"].set()
		NSBezierPath.fillRect_(NSMakeRect(0, bounds.size.height - 1 if header else 0, bounds.size.width, 1))
		if header:
			if self.layer is None:
				title = "Glyphstory"
			else:
				title = "%s  ·  %s" % (self.layer.parent.name, self.layer.name)
			drawText(title, 10, 6, 11, pal["text"], bold=True)
			menuIcon(self.headerButton(bounds), pal["icon"])
			return
		count = len(self.h.states) if self.h else 0
		drawText("%d state%s" % (count, "" if count == 1 else "s"), 10, 8, 10, pal["dim"])
		cam, trash = self.barButtons(bounds)
		on = pal["icon"] if self.h else pal["iconOff"]
		cameraIcon(cam, on)
		trashIcon(trash, pal["icon"] if self.canDelete() else pal["iconOff"])
		pa = self.purgeAllButton(bounds)
		if pa is not None:
			box = NSBezierPath.bezierPathWithRoundedRect_xRadius_yRadius_(NSMakeRect(pa.origin.x + 0.5, pa.origin.y + 0.5,
				pa.size.width - 1, pa.size.height - 1), 5, 5)
			pal["line"].set()
			box.setLineWidth_(1.0)
			box.stroke()
			label = NSAttributedString.alloc().initWithString_attributes_("Purge All", {
				NSFontAttributeName: NSFont.systemFontOfSize_(10), NSForegroundColorAttributeName: pal["dim"]})
			size = label.size()
			label.drawAtPoint_(NSMakePoint(pa.origin.x + (pa.size.width - size.width) / 2.0,
				pa.origin.y + (pa.size.height - size.height) / 2.0))

	def canDelete(self):
		return self.h is not None and (self.h.snapshot is not None or self.h.current > 0)

	# -- the mouse and the keys
	def rowAt(self, p):
		if p is None:
			return None
		for kind, i, y, hgt in self.rows()[0]:
			if y <= p.y < y + hgt:
				return (kind, i)
		return None

	def hoverAt(self, p):
		which = self.rowAt(p)
		if which != self.hover:
			self.hover = which
			self.list.setNeedsDisplay_(True)
			if self.options.ghost:
				self.plugin.redraw()

	def listClicked(self, p, clicks):
		which = self.rowAt(p)
		if which is None or self.h is None:
			return
		if p.x < LEFT:
			self.toggleCompare(which)
			return
		if which[0] == "snap" and clicks >= 2:
			self.rename(which[1])
			return
		self.go(which)

	def keyPressed(self, code):
		if self.h is None:
			return False
		if code == 126:                     # up
			self.step(-1)
		elif code == 125:                   # down
			self.step(+1)
		elif code in (51, 117):             # delete, forward delete
			self.trash()
		else:
			return False
		return True

	def barClicked(self, view, p, bounds, header):
		if header:
			if p.x >= self.headerButton(bounds).origin.x:
				menu = self.panelMenu()
				menu.popUpMenuPositioningItem_atLocation_inView_(None, NSMakePoint(bounds.size.width - 30, bounds.size.height), view)
			return
		pa = self.purgeAllButton(bounds)
		if pa is not None and pa.origin.x <= p.x < pa.origin.x + pa.size.width:
			self.purgeAll()
			return
		if self.h is None:
			return
		cam, trash = self.barButtons(bounds)
		if cam.origin.x <= p.x < cam.origin.x + cam.size.width:
			self.newSnapshot()
		elif trash.origin.x <= p.x < trash.origin.x + trash.size.width:
			self.trash()

	# -- menus
	def _item(self, menu, title, payload, state=None, enabled=True):
		item = NSMenuItem.alloc().initWithTitle_action_keyEquivalent_(title, "act:", "")
		item.setTarget_(self.target)
		item.setRepresentedObject_(payload)
		item.setEnabled_(bool(enabled))
		if state is not None:
			item.setState_(1 if state else 0)
		menu.addItem_(item)
		return item

	def panelMenu(self):
		"""The ☰ menu, as Photoshop's panel menu."""
		menu = NSMenu.alloc().init()
		menu.setAutoenablesItems_(False)
		h = self.h
		has = h is not None
		self._item(menu, "Step Forward", ["step", 1], enabled=has and h.snapshot is None and h.current + 1 < len(h.states))
		self._item(menu, "Step Backward", ["step", -1], enabled=has and h.snapshot is None and h.current > 0)
		menu.addItem_(NSMenuItem.separatorItem())
		self._item(menu, "New Snapshot", ["snapshot"], enabled=has)
		self._item(menu, "New Layer from State", ["newLayer"], enabled=has)
		self._item(menu, "Copy State to Background", ["background"], enabled=has)
		self._item(menu, "Delete", ["trash"], enabled=self.canDelete())
		self._item(menu, "Clear History", ["clear"], enabled=has)
		if has and h.compare is not None:
			menu.addItem_(NSMenuItem.separatorItem())
			self._item(menu, "Stop Comparing", ["compareOff"])
		menu.addItem_(NSMenuItem.separatorItem())
		opts = NSMenu.alloc().init()
		opts.setAutoenablesItems_(False)
		o = self.options
		states = NSMenu.alloc().init()
		states.setAutoenablesItems_(False)
		for n in STATE_CHOICES:
			self._item(states, "%d" % n, ["option", "maxStates", n], state=o.maxStates == n)
		sub = NSMenuItem.alloc().initWithTitle_action_keyEquivalent_("States to Keep", None, "")
		sub.setSubmenu_(states)
		opts.addItem_(sub)
		opts.addItem_(NSMenuItem.separatorItem())
		self._item(opts, "Automatically Create First Snapshot", ["option", "firstSnapshot", not o.firstSnapshot], state=o.firstSnapshot)
		self._item(opts, "Allow Non-Linear History", ["option", "nonLinear", not o.nonLinear], state=o.nonLinear)
		self._item(opts, "Merge Consecutive Moves", ["option", "mergeMoves", not o.mergeMoves], state=o.mergeMoves)
		self._item(opts, "Show State on Hover", ["option", "ghost", not o.ghost], state=o.ghost)
		top = NSMenuItem.alloc().initWithTitle_action_keyEquivalent_("Glyphstory Options", None, "")
		top.setSubmenu_(opts)
		menu.addItem_(top)
		menu.addItem_(NSMenuItem.separatorItem())
		side = model.sidecarPath(self.font) if self.font is not None else None
		self._item(menu, "Keep History Next to the Font" if side or self.font is None else "Keep History Next to the Font (save the font first)",
			["sidecar"], state=bool(side and os.path.isfile(side)), enabled=side is not None)
		self._item(menu, "Purge History of This Font…", ["purge"], enabled=self.font is not None)
		self._item(menu, "Purge Old Histories…", ["purgeOld"])
		self._item(menu, "Purge All Histories…", ["purgeAll"])
		self._item(menu, "Glyphstory %s" % VERSION, ["none"], enabled=False)
		return menu

	def rowMenu(self, p):
		"""The right button on a row: what can be done with that state or snapshot."""
		if self.h is None:
			return None
		which = self.rowAt(p)
		if which is None:
			return self.panelMenu()
		menu = NSMenu.alloc().init()
		menu.setAutoenablesItems_(False)
		kind, i = which
		noun = "Snapshot" if kind == "snap" else "State"
		w = [kind, i]
		self._item(menu, "Go to This " + noun, ["go"] + w)
		self._item(menu, "Stop Comparing" if self.h.compare == which else "Compare with This " + noun, ["compare"] + w)
		self._item(menu, "Restore Selected Nodes from Here", ["brush"] + w, enabled=self.hasSelectedNodes())
		menu.addItem_(NSMenuItem.separatorItem())
		self._item(menu, "New Layer from This " + noun, ["newLayer"] + w)
		self._item(menu, "Copy to Background", ["background"] + w)
		menu.addItem_(NSMenuItem.separatorItem())
		if kind == "snap":
			self._item(menu, "Rename Snapshot…", ["rename", i])
			self._item(menu, "Delete Snapshot", ["deleteSnap", i])
		else:
			self._item(menu, "New Snapshot from This State", ["snapshotFrom", i])
			self._item(menu, "Delete This State", ["deleteState", i], enabled=i != self.h.current)
		menu.addItem_(NSMenuItem.separatorItem())
		self._item(menu, "Clear History", ["clear"])
		return menu

	def menuAction(self, payload):
		if not payload or self.h is None and payload[0] not in ("option", "sidecar", "purge", "purgeOld", "purgeAll"):
			return
		payload = list(payload)
		what, args = payload[0], payload[1:]
		if what == "step":
			self.step(int(args[0]))
		elif what == "snapshot":
			self.newSnapshot()
		elif what == "snapshotFrom":
			self.h.snapshots.append({"n": "Snapshot %d" % self.h.nextSnapshotNumber(),
				"d": self.h.states[int(args[0])]["d"], "t": time.time()})
			self.changed()
		elif what == "newLayer":
			self.newLayer((str(args[0]), int(args[1])) if args else self.selected())
		elif what == "background":
			self.toBackground((str(args[0]), int(args[1])) if args else self.selected())
		elif what == "trash":
			self.trash()
		elif what == "clear":
			self.h.clear()
			self.changed(redraw=True)
		elif what == "compareOff":
			self.h.compare = None
			self.changed(redraw=True)
		elif what == "go":
			self.go((str(args[0]), int(args[1])))
		elif what == "compare":
			self.toggleCompare((str(args[0]), int(args[1])))
		elif what == "brush":
			self.brush((str(args[0]), int(args[1])))
		elif what == "rename":
			self.rename(int(args[0]))
		elif what == "deleteSnap":
			self.h.deleteSnapshot(int(args[0]))
			self.changed(redraw=True)
		elif what == "deleteState":
			self.h.deleteState(int(args[0]))
			self.changed(redraw=True)
		elif what == "option":
			value = args[1]
			self.plugin.setOption(str(args[0]), int(value) if str(args[0]) == "maxStates" else bool(value))
		elif what == "sidecar":
			self.plugin.toggleSidecar(self.font)
		elif what == "purge":
			self.purge()
		elif what == "purgeOld":
			self.purgeOld()
		elif what == "purgeAll":
			self.purgeAll()

	# -- what the clicks do
	def go(self, which):
		kind, i = which
		data = self.h.goToSnapshot(i) if kind == "snap" else self.h.goTo(i)
		self.apply(data)
		self.changed()

	def step(self, by):
		data = self.h.step(by)
		if data is not None:
			self.apply(data)
			self.changed()
			self.scrollToCurrent()

	def toggleCompare(self, which):
		self.h.compare = None if self.h.compare == which else which
		self.changed(redraw=True)

	def newSnapshot(self):
		if self.h is None:
			return
		self.h.newSnapshot()
		self.changed()
		self.list.scrollRectToVisible_(NSMakeRect(0, (len(self.h.snapshots) - 1) * SNAP_H, 10, SNAP_H))

	def trash(self):
		if not self.canDelete():
			return
		data = self.h.deleteSelected()
		if data is not None:
			self.apply(data)
		self.changed(redraw=True)

	def rename(self, i):
		alert = NSAlert.alloc().init()
		alert.setMessageText_("Rename Snapshot")
		alert.addButtonWithTitle_("OK")
		alert.addButtonWithTitle_("Cancel")
		field = NSTextField.alloc().initWithFrame_(NSMakeRect(0, 0, 220, 24))
		field.setStringValue_(self.h.snapshots[i]["n"])
		alert.setAccessoryView_(field)
		alert.window().setInitialFirstResponder_(field)
		if alert.runModal() == 1000:
			name = field.stringValue().strip()
			if name:
				self.h.snapshots[i]["n"] = name
				self.changed()

	def purge(self):
		alert = NSAlert.alloc().init()
		alert.setMessageText_("Purge the history of this font?")
		size = self.plugin.history(self.font).size()
		alert.setInformativeText_("Every state and snapshot of every glyph in “%s” goes, from memory and "
			"from disk (%.1f MB). The glyphs stay as they are. This cannot be undone." % (
				getattr(self.font, "familyName", ""), size / 1048576.0))
		alert.addButtonWithTitle_("Purge")
		alert.addButtonWithTitle_("Cancel")
		if alert.runModal() == 1000:
			self.plugin.purge(self.font)

	def purgeAll(self):
		"""Every font's history, the open ones too: from memory and from disk."""
		size = model._sizeAll()
		alert = NSAlert.alloc().init()
		alert.setMessageText_("Purge all the history?")
		alert.setInformativeText_("Every state and snapshot of every glyph, in every font, open or not, "
			"goes from memory and from disk (%.1f MB). The glyphs stay as they are. This cannot be undone."
			% (size / 1048576.0))
		alert.addButtonWithTitle_("Purge All")
		alert.addButtonWithTitle_("Cancel")
		if alert.runModal() == 1000:
			self.plugin.purgeAll()

	def purgeOld(self):
		"""The fonts whose history was not written for three months, the open ones aside."""
		keep = set(model.fontKey(f) for f in (Glyphs.fonts or []))
		old = model.stale(STALE_DAYS, keep)
		alert = NSAlert.alloc().init()
		if not old:
			alert.setMessageText_("No old histories")
			alert.setInformativeText_("Every font’s history was written in the last %d days." % STALE_DAYS)
			alert.runModal()
			return
		alert.setMessageText_("Purge %d old histor%s?" % (len(old), "y" if len(old) == 1 else "ies"))
		alert.setInformativeText_("The history of every font not opened in the last %d days goes from "
			"disk (%.1f MB). The open fonts and the glyphs stay as they are. This cannot be undone." % (
				STALE_DAYS, sum(n for _, n in old) / 1048576.0))
		alert.addButtonWithTitle_("Purge")
		alert.addButtonWithTitle_("Cancel")
		if alert.runModal() == 1000:
			model.purgeFolders([p for p, _ in old])

	# -- the layer
	def hasSelectedNodes(self):
		try:
			return any(getattr(o, "type", None) in ("line", "curve", "offcurve", "qcurve")
				for o in (self.layer.selection or []))
		except Exception:
			return False

	def apply(self, data):
		"""Put a state into the layer, as one step of Glyphs' own Undo."""
		layer = self.layer
		if layer is None or data is None:
			return
		glyph = layer.parent
		self.plugin.busy = True
		try:
			glyph.beginUndo()
			try:
				shapes, anchors = model.build(data, GSPath, GSNode, GSComponent, GSAnchor, NSPoint)
				layer.shapes = shapes
				layer.anchors = anchors
				layer.width = data["w"]
				try:
					layer.hints = model.buildHints(data, layer, GSHint, NSPoint)
				except Exception:
					print("Glyphstory — hints:\n%s" % traceback.format_exc())
				if "x" in data:
					# recorded by History 0.4 or later: guides, metrics keys and background too
					try:
						layer.guides = model.buildGuides(data, GSGuide, NSPoint)
					except Exception:
						print("Glyphstory — guides:\n%s" % traceback.format_exc())
					for attr, value in zip(("leftMetricsKey", "rightMetricsKey", "widthMetricsKey"), data.get("k") or [None] * 3):
						try:
							if getattr(layer, attr, None) != value:
								setattr(layer, attr, value)
						except Exception:
							pass
					try:
						layer.background.shapes = model.buildShapes(data, GSPath, GSNode, GSComponent, NSPoint, key="b")
					except Exception:
						print("Glyphstory — background:\n%s" % traceback.format_exc())
			finally:
				glyph.endUndo()
		finally:
			self.plugin.busy = False
		self.plugin.redraw()

	def brush(self, which):
		"""History Brush: the selected nodes back where they were in that state or snapshot. The rest
		stays. The nodes are moved in place, so the selection stays too."""
		item = self.h.item(which)
		layer = self.layer
		if item is None or layer is None:
			return
		sel = list(layer.selection or [])
		# the paths as model.capture counts them: shapes with nodes that are not components
		paths = [s for s in layer.shapes if getattr(s, "componentName", None) is None and getattr(s, "nodes", None) is not None]
		selected = set()
		for pi, path in enumerate(paths):
			for ni, node in enumerate(path.nodes):
				if any(node is s for s in sel) or node in sel:
					selected.add((pi, ni))
		moves = model.brushMoves(model.capture(layer, PLAIN), item["d"], selected)
		glyph = layer.parent
		moved = len(moves)
		self.plugin.busy = True
		try:
			glyph.beginUndo()
			try:
				for pi, ni, x, y in moves:
					paths[pi].nodes[ni].position = NSPoint(x, y)
			finally:
				glyph.endUndo()
		finally:
			self.plugin.busy = False
		self.plugin.redraw()
		self.plugin.interfaceUpdated(None)
		if not moved:
			try:
				Glyphs.showNotification("Glyphstory", "No selected node differs from “%s”, or its path has another number of nodes." % item["n"])
			except Exception:
				pass

	def _layerFromState(self, data, name):
		new = GSLayer()
		new.name = name
		new.associatedMasterId = self.layer.associatedMasterId
		self.layer.parent.layers.append(new)
		shapes, anchors = model.build(data, GSPath, GSNode, GSComponent, GSAnchor, NSPoint)
		new.shapes = shapes
		new.anchors = anchors
		new.width = data["w"]
		try:
			new.hints = model.buildHints(data, new, GSHint, NSPoint)
		except Exception:
			pass
		return new

	def newLayer(self, which):
		"""Photoshop's "new document from state": a new layer in the glyph, named after the state and
		the time, with the state in it."""
		item = self.h.item(which) if (which and self.h) else None
		if item is None or self.layer is None:
			return
		glyph = self.layer.parent
		name = "%s · %s" % (item["n"], time.strftime("%d %b %H:%M"))
		self.plugin.busy = True
		try:
			glyph.beginUndo()
			try:
				self._layerFromState(item["d"], name)
			finally:
				glyph.endUndo()
		finally:
			self.plugin.busy = False
		try:
			Glyphs.showNotification("Glyphstory", "New layer “%s” in /%s." % (name, glyph.name))
		except Exception:
			pass

	def toBackground(self, which):
		item = self.h.item(which) if (which and self.h) else None
		layer = self.layer
		if item is None or layer is None:
			return
		glyph = layer.parent
		self.plugin.busy = True
		try:
			glyph.beginUndo()
			try:
				shapes, anchors = model.build(item["d"], GSPath, GSNode, GSComponent, GSAnchor, NSPoint)
				layer.background.shapes = shapes
				layer.background.anchors = anchors
			finally:
				glyph.endUndo()
		finally:
			self.plugin.busy = False
		self.plugin.redraw()

	def changed(self, redraw=False):
		self.plugin.touched(self.font, self.layer)
		self.show(self.font, self.layer, self.h, scroll=False)
		if redraw:
			self.plugin.redraw()

	def closed(self, sender=None):
		if self in self.plugin.panels:
			self.plugin.panels.remove(self)
		try:
			NSNotificationCenter.defaultCenter().removeObserver_(self.scrollWatcher)
		except Exception:
			pass
		self.plugin.redraw()
		self.plugin.saveAll()


# ----------------------------------------------------------------------
# the plug-in
# ----------------------------------------------------------------------
class HistoryPlugin(GeneralPlugin):

	@objc.python_method
	def settings(self):
		self.name = "\U0001F558 Glyphstory"

	@objc.python_method
	def start(self):
		try:
			model.migrate()           # the histories of 0.81 and earlier, out of Glyphs' own folder
		except Exception:
			print("Glyphstory — move:\n%s" % traceback.format_exc())
		global PLUGIN
		PLUGIN = self
		self.panels = []             # HistoryPanel: one per Edit tab's sidebar (or the one window)
		self.busy = False
		self.histories = {}          # font key -> model.FontHistory
		self.sidecars = {}           # font key -> [path of the file next to the font, its mtime as last read or written]
		self.savePending = False
		self.thumbs = Thumbs()
		self.options = readOptions()
		self.undoSeen = False
		# 0.84: a tab in the left sidebar of the Edit view. Registered at launch: each window takes
		# the list of tabs when it opens. Without that sidebar (an older Glyphs) the window of before.
		self.inSidebar = False
		try:
			handler = objc.lookUpClass("GSCallbackHandler")
		except objc.nosuchclass_error:
			handler = None
		try:
			if handler is not None and handler.respondsToSelector_("addEditViewLeftSidebarController:"):
				handler.addEditViewLeftSidebarController_(sidebarClass())
				self.inSidebar = True
		except Exception:
			print("Glyphstory — sidebar:\n%s" % traceback.format_exc())
		# Window ▸ Glyphstory: the window (old Glyphs), or the sidebar opened on Glyphstory's tab. With
		# many sidebar tabs and a narrow sidebar the clock can be cut off at the right edge
		try:
			item = NSMenuItem(self.name, self.openWindow_)
			item.setTarget_(self)
			Glyphs.menu[WINDOW_MENU].append(item)
		except Exception:
			print("Glyphstory — menu:\n%s" % traceback.format_exc())
		try:
			# recording starts with Glyphs, window or not, as in Photoshop
			Glyphs.addCallback(self.interfaceUpdated, UPDATEINTERFACE)
			Glyphs.addCallback(self.drawGhost, DRAWBACKGROUND)
			# a font closed: what it changed goes to disk now, not two seconds later
			Glyphs.addCallback(self.documentClosed, DOCUMENTCLOSED)
			Glyphs.addCallback(self.documentSaved, DOCUMENTWASSAVED)
			center = NSNotificationCenter.defaultCenter()
			center.addObserver_selector_name_object_(
				self, "historyWillQuit:", "NSApplicationWillTerminateNotification", None)
			# Glyphs' own Undo and Redo: only after one of them may a layer that looks like an
			# earlier state move the current state back; any other change is a new state
			center.addObserver_selector_name_object_(self, "historyUndid:", "NSUndoManagerDidUndoChangeNotification", None)
			center.addObserver_selector_name_object_(self, "historyUndid:", "NSUndoManagerDidRedoChangeNotification", None)
		except Exception:
			print("Glyphstory — callback:\n%s" % traceback.format_exc())

	def openWindow_(self, sender):
		if self.inSidebar:
			try:
				self.showSidebarTab()
			except Exception:
				print("Glyphstory — sidebar:\n%s" % traceback.format_exc())
			return
		try:
			windows = [p for p in self.panels if p.w is not None]
			if windows:
				windows[0].w.makeKey()
			else:
				self.panels.append(HistoryPanel(self))
			self.interfaceUpdated(None, force=True)
		except Exception:
			print("Glyphstory:\n%s" % traceback.format_exc())

	@objc.python_method
	def showSidebarTab(self):
		"""The front Edit tab: its left sidebar open, on Glyphstory's tab. Without an Edit tab, one is
		opened for the selected glyphs."""
		font = Glyphs.font
		if font is None:
			return
		if font.currentTab is None:
			font.newTab("".join("/" + l.parent.name for l in (font.selectedLayers or [])[:20] if l.parent))
		evc = font.parent.windowController().activeEditViewController()
		if evc is None:
			return
		if evc.leftSidebarView().isHiddenOrHasHiddenAncestor():
			evc.toggleSidebar_(None)
		cls = sidebarClass()
		items = evc.leftSidebarTabView().tabViewItems()
		for i in range(len(items)):
			vc = items[i].viewController()
			if vc is not None and vc.isKindOfClass_(cls):
				evc.setSelectedSidebarTabBarIndex_(i)
				break
		self.interfaceUpdated(None, force=True)

	@objc.python_method
	def shown(self):
		"""The panels on screen now."""
		return [p for p in list(self.panels) if p.onScreen()]

	@objc.python_method
	def activeLayer(self):
		"""The layer the window shows: the active one in an Edit tab, the first selected in the Font
		view."""
		font = Glyphs.font
		if font is None:
			return font, None
		layers = font.selectedLayers or []
		return font, (layers[0] if len(layers) >= 1 else None)

	@objc.python_method
	def watched(self, font):
		"""Every layer to record: all the selected ones, so that a transformation or a filter on many
		glyphs goes into each glyph's history."""
		out = []
		for layer in list(font.selectedLayers or [])[:MAX_LAYERS]:
			if layer is not None and layer.parent is not None and not any(layer is l for l in out):
				out.append(layer)
		return out

	@objc.python_method
	def record(self, font, layer):
		"""Look at one layer; returns (its history, whether it changed)."""
		fh = self.history(font)
		key = model.layerKey(layer)
		data = model.capture(layer, PLAIN)
		h = fh.get(key, elsewhere=data)
		if h is None:
			h = model.LayerHistory.start(data, layer.parent.name, self.options)
			fh.put(key, h)
			changed = True
		else:
			changed = h.observe(data, self.options, undo=bool(getattr(self, "undoSeen", False)))
		if changed:
			try:
				self.thumbs.remember(data, layer.layerId, drawingOf(layer))
			except Exception:
				pass
			self.touched(font, layer)
		return h, changed

	@objc.python_method
	def history(self, font):
		key = model.fontKey(font)
		fh = self.histories.get(key)
		side = model.sidecarPath(font)
		if side is not None:
			t = model._mtime(side)
			known = self.sidecars.get(key)
			if t and (known is None or known[1] != t):
				# a file next to the font, new here or changed by the other Mac: read it in
				self.sidecars[key] = [side, t]
				try:
					self.saveAll()
					if model.importSidecar(side, os.path.join(model.folder(), key)):
						fh = None
					fileIcon(side)
				except Exception:
					print("Glyphstory — %s:\n%s" % (side, traceback.format_exc()))
			elif not t and known is not None:
				del self.sidecars[key]
		if fh is None:
			# a key not seen yet may be a font just saved for the first time or under another name:
			# what is still in memory goes to disk first, where the new key will look for it
			self.saveAll()
			fh = model.FontHistory(key)
			self.histories[key] = fh
		return fh

	@objc.python_method
	def interfaceUpdated(self, sender, force=False):
		if self.busy:
			return
		try:
			font, layer = self.activeLayer()
			if layer is None or layer.parent is None:
				for w in self.shown():
					if w.layer is not None:
						w.show(font, None, None)
				return
			# a drag in progress is one edit, recorded when the button goes up. Glyphs does not always
			# update the interface once more after the button is let go, so History looks again by
			# itself until it is
			if NSEvent.pressedMouseButtons() and not force:
				if not getattr(self, "waitingForMouse", False):
					self.waitingForMouse = True
					callLater(MOUSE_POLL, self.afterMouse)
				return
			h, changed = self.record(font, layer)
			for other in self.watched(font):
				if other is not layer:
					self.record(font, other)
			self.undoSeen = False
			for w in self.shown():
				if changed or force or w.layer is not layer or w.h is not h:
					w.show(font, layer, h)
		except Exception:
			print("Glyphstory — update:\n%s" % traceback.format_exc())

	@objc.python_method
	def afterMouse(self):
		"""The button still down: look again in a moment. Up: record what the drag did."""
		try:
			if NSEvent.pressedMouseButtons():
				callLater(MOUSE_POLL, self.afterMouse)
				return
		except Exception:
			pass
		self.waitingForMouse = False
		self.interfaceUpdated(None)

	@objc.python_method
	def drawGhost(self, layer, info):
		"""Behind the glyph in the edit view: the state under the mouse, or the one pinned with the
		eye, in orange."""
		try:
			w = None
			for p in self.shown():
				if p.h is not None and p.layer is not None and (layer is p.layer or
						model.layerKey(layer) == model.layerKey(p.layer)):
					w = p
					break
			if w is None:
				return
			which = w.hover if (w.hover is not None and self.options.ghost) else w.h.compare
			if which is None or which == w.selected():
				return
			item = w.h.item(which)
			if item is None:
				return
			bez = self.thumbs.get(item["d"], w.font, layer.layerId)
			if isBlank(bez):
				return
			filled, lines = bez
			try:
				scale = float(info["Scale"])
			except Exception:
				scale = 1.0
			if not filled.isEmpty():
				p = filled.copy()
				p.setWindingRule_(0)
				orange(0.13).set()
				p.fill()
				orange(0.85).set()
				p.setLineWidth_(1.0 / (scale or 1.0))
				p.stroke()
			if not lines.isEmpty():
				p = lines.copy()
				orange(0.85).set()
				p.setLineWidth_(1.5 / (scale or 1.0))
				p.stroke()
		except Exception:
			print("Glyphstory — ghost:\n%s" % traceback.format_exc())

	@objc.python_method
	def redraw(self):
		try:
			Glyphs.redraw()
		except Exception:
			pass

	@objc.python_method
	def setOption(self, name, value):
		writeOption(name, value)
		self.options = readOptions()
		for w in self.shown():
			w.changed(redraw=True)

	@objc.python_method
	def touched(self, font, layer=None):
		if font is None:
			return
		fh = self.history(font)
		if layer is not None:
			fh.touch(model.layerKey(layer))
		if not self.savePending:
			self.savePending = True
			callLater(2.0, self.saveAll)

	@objc.python_method
	def saveAll(self):
		self.savePending = False
		for fh in list(self.histories.values()):
			try:
				fh.save()
			except Exception:
				print("Glyphstory — save:\n%s" % traceback.format_exc())

	@objc.python_method
	def writeSidecars(self):
		"""When a font is saved or closed, and on quitting: not at every node moved, or Dropbox would
		never stop syncing."""
		self.saveAll()
		for key, known in list(self.sidecars.items()):
			path = known[0]
			if not os.path.isfile(path):
				del self.sidecars[key]
				continue
			try:
				if model.exportSidecar(os.path.join(model.folder(), key), path):
					fileIcon(path)
				known[1] = model._mtime(path)
			except Exception:
				print("Glyphstory — %s:\n%s" % (path, traceback.format_exc()))

	@objc.python_method
	def toggleSidecar(self, font):
		side = model.sidecarPath(font)
		if side is None:
			return
		self.history(font)                       # what the file has is read in before anything
		key = model.fontKey(font)
		self.saveAll()
		if os.path.isfile(side):
			# off: the history stays on this Mac, the file goes to the Trash
			ok = NSFileManager.defaultManager().trashItemAtURL_resultingItemURL_error_(
				NSURL.fileURLWithPath_(side), None, None)
			if ok and not os.path.isfile(side):
				self.sidecars.pop(key, None)
		else:
			model.exportSidecar(os.path.join(model.folder(), key), side)
			fileIcon(side)
			self.sidecars[key] = [side, model._mtime(side)]

	@objc.python_method
	def removeSidecar(self, font):
		side = model.sidecarPath(font)
		if side is not None and os.path.isfile(side):
			os.remove(side)
			self.sidecars.pop(model.fontKey(font), None)

	@objc.python_method
	def purgeAll(self):
		"""Every folder on disk goes; the fonts open now start again from "Open", and nothing comes back
		to them from elsewhere."""
		for font in (getattr(Glyphs, "fonts", None) or []):
			self.removeSidecar(font)
		model.purgeFolders(model.allFolders())
		for fh in list(self.histories.values()):
			fh.purge()
		self.thumbs = Thumbs()
		self.redraw()
		self.interfaceUpdated(None, force=True)

	@objc.python_method
	def purge(self, font):
		self.removeSidecar(font)
		self.history(font).purge()
		self.redraw()
		self.interfaceUpdated(None, force=True)

	@objc.python_method
	def documentClosed(self, notification):
		self.writeSidecars()

	@objc.python_method
	def documentSaved(self, notification):
		self.writeSidecars()

	def historyWillQuit_(self, notification):
		self.writeSidecars()

	def historyUndid_(self, notification):
		# History's own jumps are undone with Cmd-Z as well; that is an Undo like any other
		self.undoSeen = True

	@objc.python_method
	def __file__(self):
		"""Please leave this method unchanged"""
		return __file__
