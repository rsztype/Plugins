# encoding: utf-8
"""
Edit Cap Corner Segment — right-click a glyph and choose Edit Corner, Edit Cap or
Edit Segment: the component glyphs behind its Corner, Cap and Segment hints
(_corner.*, _cap.*, _segment.*) are inserted in the current tab, right after the glyph you are working on.

With a corner, cap or segment selected (or the nodes it sits on), only that one
is opened; with nothing selected, every hint of the glyph is. The reporter has to be ticked in the
View menu for the entry to show up.
"""
from __future__ import division, print_function, unicode_literals

import traceback

import objc
from GlyphsApp import Glyphs, CORNER, CAP, SEGMENT, Message
from GlyphsApp.plugins import ReporterPlugin

NODE_ATTRS = ("originNode", "targetNode", "otherNode1", "otherNode2")


def hintNodes(hint):
	nodes = []
	for attr in NODE_ATTRS:
		try:
			n = getattr(hint, attr)
		except Exception:
			n = None
		if n is not None:
			nodes.append(n)
	return nodes


def isSelected(obj):
	try:
		return bool(obj.selected)
	except Exception:
		return False


def names(layer, kind):
	"""Distinct glyph names of one hint kind, honouring the selection."""
	hints = [h for h in layer.hints if h.type == kind and h.name]
	# the corner/cap you clicked counts first, then the hints on selected nodes
	chosen = [h for h in hints if isSelected(h)]
	if not chosen:
		chosen = [h for h in hints if any(isSelected(n) for n in hintNodes(h))]
	found = []
	for h in (chosen or hints):
		if h.name not in found:
			found.append(h.name)
	return found


KINDS = (("Corner", CORNER), ("Cap", CAP), ("Segment", SEGMENT))


class EditCorners(ReporterPlugin):

	@objc.python_method
	def settings(self):
		self.menuName = "⌟⌞ Edit Cap Corner Segment"

	@objc.python_method
	def conditionalContextMenus(self):
		# only the kinds this glyph actually has: Edit Cap, Edit Corner...
		font = Glyphs.font
		items = []
		if font is None or not font.selectedLayers:
			return items
		layer = font.selectedLayers[0]
		actions = {"Corner": self.editCorner_, "Cap": self.editCap_,
			"Segment": self.editSegment_}
		for label, kind in KINDS:
			if names(layer, kind):
				items.append({"name": "⌟⌞ Edit " + label, "action": actions[label]})
		return items

	@objc.python_method
	def foreground(self, layer):
		pass

	@objc.python_method
	def edit(self, kind):
		try:
			font = Glyphs.font
			layer = font.selectedLayers[0]
			self.open(layer, names(layer, kind))
		except Exception:
			print(traceback.format_exc())
			Message(title="Edit Cap Corner Segment", message="Something went wrong — see the Macro window.")

	@objc.python_method
	def open(self, layer, wanted):
		try:
			font = Glyphs.font
			found = [n for n in wanted if font.glyphs[n] is not None]
			if not found:
				Glyphs.showNotification("Edit Cap Corner Segment", "Nothing to edit here.")
				return
			tab = font.currentTab
			if tab is None:
				font.newTab("".join("/" + n for n in found))
				return
			# next to the glyph being worked on, in the same tab
			master = layer.associatedMasterId
			new = [font.glyphs[n].layers[master] for n in found]
			layers = list(tab.layers)
			at = tab.graphicView().activeIndex()
			if not 0 <= at < len(layers):
				at = len(layers) - 1
			tab.layers = layers[:at + 1] + new + layers[at + 1:]
		except Exception:
			print(traceback.format_exc())
			Message(title="Edit Cap Corner Segment", message="Something went wrong — see the Macro window.")

	def editCorner_(self, sender):
		self.edit(CORNER)

	def editCap_(self, sender):
		self.edit(CAP)

	def editSegment_(self, sender):
		self.edit(SEGMENT)
