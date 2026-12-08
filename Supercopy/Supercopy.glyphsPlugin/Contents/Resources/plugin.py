# encoding: utf-8
"""
Supercopy — puts 📋 Supercopy in the right-click menu of Font View and Edit View, at the bottom
below a line (above 👽 Clonator, if that is installed too). It copies the selected glyphs as real text;
the copying itself lives in supercopy_core.py.
"""
from __future__ import division, print_function, unicode_literals

import os
import sys
import traceback

import objc
from AppKit import NSMenuItem
from GlyphsApp import Glyphs, GSCallbackHandler
from GlyphsApp.plugins import GeneralPlugin

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
	sys.path.insert(0, HERE)

import supercopy_core as C  # noqa: E402

VERSION = C.VERSIONE
TITLE = "📋 Supercopy"
CLONATOR = "👽 Clonator"                   # Clonator.glyphsPlugin: same group, below us
CONTEXT_MENU = "GSContextMenuCallbackName"  # GlyphsApp.CONTEXTMENUCALLBACK


def chiave(layers):
	"""Which layers a list holds, independent of the Python wrappers and of repeats
	(the text "aab" may come with the menu as just a and b): a set of (glyph, layer id)."""
	return {(l.parent.name, str(l.layerId)) for l in layers if l is not None and l.parent is not None}


def layer_del_menu(font, layers):
	"""What to copy when the menu was opened on `layers`. In Edit View Glyphs passes the selected
	glyphs; we take them from the tab instead, which keeps their order and line breaks. In Font View
	Glyphs passes nothing (tried in Glyphs 4): there the selection is the font's own."""
	passati = [l for l in (layers or []) if l is not None]
	scelti = C.layer_scelti(font) if font is not None else []
	if not passati:
		return scelti
	if scelti and chiave(scelti) == chiave(passati):
		return scelti
	return passati


def font_della_finestra(oggetto):
	"""The font of the window an NSWindow or a controller belongs to, or None."""
	try:
		documento = oggetto.windowController().document()
		return documento.font if documento is not None else None
	except Exception:
		return None


def dove_aperto(menu, event):
	"""Where the menu was opened: the window clicked (Edit View passes the click), the menu's delegate,
	then the targets of its items. Font View passes no click and sets its delegate only after the
	callback (tried in Glyphs 4), but Glyphs' own items there already point at that window's
	GSFontViewController."""
	if event is not None:
		yield event.window()
	if menu is not None:
		yield menu.delegate()
		for item in menu.itemArray():
			yield item.target()


def font_di(layers, event=None, menu=None):
	"""The font the menu belongs to: the window it was opened in, else the layers' font, else the
	front one."""
	for origine in dove_aperto(menu, event):
		font = font_della_finestra(origine)
		if font is not None:
			return font
	for layer in layers or []:
		glifo = getattr(layer, "parent", None)
		if glifo is not None and glifo.parent is not None:
			return glifo.parent
	return Glyphs.font


def metti_in_fondo(menu, item):
	"""At the bottom below a line; if 👽 Clonator is already there (its callback ran first), right
	above it, in the same group."""
	clonator = menu.indexOfItemWithTitle_(CLONATOR)
	if clonator >= 0:
		menu.insertItem_atIndex_(item, clonator)
		return
	menu.addItem_(NSMenuItem.separatorItem())
	menu.addItem_(item)


class SupercopyPlugin(GeneralPlugin):

	@objc.python_method
	def settings(self):
		self.name = "Supercopy"

	@objc.python_method
	def start(self):
		try:
			GSCallbackHandler.addCallback_forOperation_(self, CONTEXT_MENU)
		except Exception:
			print("Supercopy %s — context menu:\n%s" % (VERSION, traceback.format_exc()))

	def contextMenuCallback_forSelectedLayers_event_(self, menu, layers, event):
		try:
			font = font_di(layers, event, menu)
			scelti = layer_del_menu(font, layers)
			if not scelti or menu.indexOfItemWithTitle_(TITLE) >= 0:
				return
			item = NSMenuItem.alloc().initWithTitle_action_keyEquivalent_(TITLE, self.supercopy_, "")
			item.setTarget_(self)
			item.setRepresentedObject_(scelti)
			item.setToolTip_("Copy the selected glyphs as text (Supercopy %s)" % VERSION)
			metti_in_fondo(menu, item)
		except Exception:
			print("Supercopy %s — context menu:\n%s" % (VERSION, traceback.format_exc()))

	def supercopy_(self, sender):
		try:
			layers = list(sender.representedObject() or [])
			C.supercopia(font_di(layers), layers)
		except Exception:
			print("Supercopy %s:\n%s" % (VERSION, traceback.format_exc()))

	@objc.python_method
	def __file__(self):
		return __file__
