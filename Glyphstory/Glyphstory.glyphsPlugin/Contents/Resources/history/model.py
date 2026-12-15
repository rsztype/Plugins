# encoding: utf-8
"""
The part of History that knows nothing of windows: what a layer looks like as plain data, what
an edit is called, the list of states with its current one, the snapshots, and the files on disk
where all of it waits for the next time the font is opened.

A layer's state is a dictionary with only numbers, strings and lists in it:

	{"w": width,
	 "s": [["p", closed, [[x, y, type, smooth], ...]],      # a path
	       ["c", componentName, [a, b, c, d, tx, ty]], ...], # a component, in the layer's order
	 "a": [[name, x, y], ...],                               # the anchors, sorted
	 "h": [[type, name, origin, target, other1, other2,      # corner, cap, segment and brush
	        horizontal, options, [sx, sy], stem], ...]}      # components and hints; only when
	                                                         # there are any. A node is
	                                                         # [shape index, node index].
	 "g": [[x, y, angle, name, locked], ...],                # guides             } only when
	 "k": [left, right, width],                              # metrics keys       } there are
	 "b": [shape, ...],                                      # the background     } any
	 "x": 1}                                                 # captured by History 0.4 or later

A node is [x, y, type, smooth] and, when it has more to say, a fifth item {"c": connection (a star
node, say), "n": name}; a path may have a fourth item with its attributes, a component one with
its anchor, alignment and smart values. Data without "x" was captured before guides, metrics keys
and the background were recorded: putting it back leaves those alone.

so it compares with ==, goes into JSON as it is, and comes back the same.
"""
from __future__ import division, print_function, unicode_literals

import hashlib
import json
import os
import shutil
import time

ROUND = 3                # decimals kept for a coordinate
MERGE_SECONDS = 1.5      # moves closer than this, of the same kind, become one state
NUDGE = 10               # no point moved further than this, in x and in y: a nudge (Shift + arrow is 10)
MOVES = ("Nudge", "Move", "Move Nodes", "Move Component", "Move Anchor", "Width", "Sidebearings")


class Options(object):
	"""What the panel menu sets; the defaults are Photoshop's."""

	def __init__(self, maxStates=50, nonLinear=False, firstSnapshot=True, mergeMoves=False):
		self.maxStates = maxStates
		self.nonLinear = nonLinear
		self.firstSnapshot = firstSnapshot
		self.mergeMoves = mergeMoves


def _r(v):
	v = round(float(v), ROUND)
	return int(v) if v == int(v) else v


# ----------------------------------------------------------------------
# a layer, read and written
# ----------------------------------------------------------------------
def _plain(v):
	"""A value as JSON keeps it: a string stays a string, and a list or a dictionary (a colour, a
	gradient, a shadow) stays one, its items made plain in turn."""
	if isinstance(v, bool) or v is None:
		return v
	if isinstance(v, str):
		return str(v)
	if isinstance(v, (int, float)):
		return _r(v)
	if hasattr(v, "keys"):
		try:
			return dict((str(k), _plain(v[k])) for k in v.keys())
		except Exception:
			pass
	if hasattr(v, "__iter__"):
		try:
			return [_plain(x) for x in v]
		except Exception:
			pass
	try:
		return _r(float(v))
	except (TypeError, ValueError):
		pass
	try:
		return str(v)
	except Exception:
		return None


def captureShapes(shapes, plain=(0, 100)):
	"""Paths and components as plain data. `plain` are the node connections that the smooth flag
	already says (sharp and smooth); any other one — a star node — is kept."""
	out = []
	for shape in shapes or []:
		name = getattr(shape, "componentName", None)
		if name is not None:
			entry = ["c", str(name), [_r(v) for v in tuple(shape.transform)]]
			extra = {}
			try:
				a = getattr(shape, "anchor", None)
				if a:
					extra["anchor"] = str(a)
			except Exception:
				pass
			try:
				al = getattr(shape, "alignment", None)
				if al not in (None, 0):
					extra["align"] = int(al)
			except Exception:
				pass
			try:
				sv = getattr(shape, "smartComponentValues", None)
				if sv:
					values = dict((str(k), _plain(sv[k])) for k in sv.keys())
					if values:
						extra["smart"] = values
			except Exception:
				pass
			if extra:
				entry.append(extra)
			out.append(entry)
		elif hasattr(shape, "nodes"):
			nodes = []
			for n in shape.nodes:
				node = [_r(n.position.x), _r(n.position.y), str(n.type), bool(n.smooth)]
				extra = {}
				try:
					c = getattr(n, "connection", None)
					if c is not None and int(c) not in plain:
						extra["c"] = int(c)
				except Exception:
					pass
				try:
					nm = getattr(n, "name", None)
					if nm:
						extra["n"] = str(nm)
				except Exception:
					pass
				if extra:
					node.append(extra)
				nodes.append(node)
			entry = ["p", bool(shape.closed), nodes]
			try:
				attrs = getattr(shape, "attributes", None)
				if attrs:
					values = dict((str(k), _plain(attrs[k])) for k in attrs.keys())
					if values:
						entry.append(values)
			except Exception:
				pass
			out.append(entry)
	return out


def capture(layer, plain=(0, 100)):
	"""The layer as plain data."""
	anchors = [[str(a.name), _r(a.position.x), _r(a.position.y)] for a in (layer.anchors or [])]
	anchors.sort()
	data = {"w": _r(layer.width), "s": captureShapes(layer.shapes, plain), "a": anchors, "x": 1}
	hints = captureHints(layer)
	if hints:
		data["h"] = hints
	try:
		guides = [[_r(g.position.x), _r(g.position.y), _r(g.angle or 0), str(g.name or ""), bool(getattr(g, "locked", False))]
			for g in (layer.guides or [])]
		if guides:
			data["g"] = guides
	except Exception:
		pass
	try:
		keys = [getattr(layer, k, None) for k in ("leftMetricsKey", "rightMetricsKey", "widthMetricsKey")]
		if any(keys):
			data["k"] = [str(k) if k else None for k in keys]
	except Exception:
		pass
	try:
		bg = layer.background
		if bg is not None:
			b = captureShapes(bg.shapes, plain)
			if b:
				data["b"] = b
	except Exception:
		pass
	return data


def legacy(data):
	"""What History before 0.4 would have captured of the same layer."""
	def shape(s):
		if s[0] == "p":
			return ["p", s[1], [list(n[:4]) for n in s[2]]]
		return list(s[:3])
	out = {"w": data["w"], "s": [shape(s) for s in data["s"]], "a": data["a"]}
	if data.get("h"):
		out["h"] = data["h"]
	return out


def _nodeIndex(layer, node, cache):
	"""Where a node sits: [shape index, node index], or None (a handle, an intersection)."""
	if node is None:
		return None
	if not cache:
		for si, shape in enumerate(layer.shapes):
			nodes = getattr(shape, "nodes", None)
			if nodes is None:
				continue
			for ni, n in enumerate(nodes):
				cache.append((n, [si, ni]))
	for n, where in cache:
		if n is node:
			return where
	for n, where in cache:
		try:
			if n == node:
				return where
		except Exception:
			pass
	return None


def captureHints(layer):
	"""The corner components and their kin, and the hints, each tied to its nodes by place."""
	out = []
	cache = []
	for hint in (getattr(layer, "hints", None) or []):
		try:
			scale = getattr(hint, "scale", None)
			out.append([
				int(hint.type), str(hint.name or ""),
				_nodeIndex(layer, getattr(hint, "originNode", None), cache),
				_nodeIndex(layer, getattr(hint, "targetNode", None), cache),
				_nodeIndex(layer, getattr(hint, "otherNode1", None), cache),
				_nodeIndex(layer, getattr(hint, "otherNode2", None), cache),
				bool(getattr(hint, "horizontal", False)),
				int(getattr(hint, "options", 0) or 0),
				[_r(scale.x), _r(scale.y)] if scale is not None else [1, 1],
				int(getattr(hint, "stem", -2) if getattr(hint, "stem", None) is not None else -2),
			])
		except Exception:
			pass
	return out


def buildHints(data, layer, GSHint, NSPoint):
	"""The state's hints as new GSHint objects, tied to the nodes now in `layer` (whose shapes must
	already be the state's)."""
	hints = []
	shapes = list(layer.shapes)

	def node(where):
		if not where:
			return None
		si, ni = where
		if si < len(shapes):
			nodes = getattr(shapes[si], "nodes", None)
			if nodes is not None and ni < len(nodes):
				return nodes[ni]
		return None

	for kind, name, origin, target, other1, other2, horizontal, options, scale, stem in data.get("h", []):
		try:
			h = GSHint()
			h.type = kind
			if name:
				h.name = name
			for attr, where in (("originNode", origin), ("targetNode", target),
					("otherNode1", other1), ("otherNode2", other2)):
				n = node(where)
				if n is not None:
					setattr(h, attr, n)
			h.horizontal = horizontal
			h.options = options
			try:
				h.scale = NSPoint(scale[0], scale[1])
			except Exception:
				pass
			try:
				h.stem = stem
			except Exception:
				pass
			hints.append(h)
		except Exception:
			pass
	return hints


def buildShapes(data, GSPath, GSNode, GSComponent, NSPoint, key="s"):
	shapes = []
	for item in data.get(key, []):
		if item[0] == "p":
			path = GSPath()
			for nd in item[2]:
				node = GSNode(NSPoint(nd[0], nd[1]), nd[2])
				node.smooth = bool(nd[3])
				if len(nd) > 4:
					try:
						if "c" in nd[4]:
							node.connection = nd[4]["c"]
						if "n" in nd[4]:
							node.name = nd[4]["n"]
					except Exception:
						pass
				path.nodes.append(node)
			path.closed = bool(item[1])
			if len(item) > 3:
				for k, v in item[3].items():
					try:
						path.attributes[k] = v
					except Exception:
						pass
			shapes.append(path)
		else:
			# the alignment as it was (in the extras when it is not the default): never switched off
			# here, or every state put back would unhook the components from automatic alignment
			component = GSComponent(item[1])
			try:
				component.transform = tuple(item[2])
			except Exception:
				component.transform = list(item[2])
			if len(item) > 3:
				extra = item[3]
				try:
					if "anchor" in extra:
						component.anchor = extra["anchor"]
					if "align" in extra:
						component.alignment = extra["align"]
					for k, v in (extra.get("smart") or {}).items():
						component.smartComponentValues[k] = v
				except Exception:
					pass
			shapes.append(component)
	return shapes


def buildGuides(data, GSGuide, NSPoint):
	guides = []
	for x, y, angle, name, locked in data.get("g", []):
		try:
			g = GSGuide()
			g.position = NSPoint(x, y)
			g.angle = angle
			if name:
				g.name = name
			try:
				g.locked = locked
			except Exception:
				pass
			guides.append(g)
		except Exception:
			pass
	return guides


def build(data, GSPath, GSNode, GSComponent, GSAnchor, NSPoint):
	"""The shapes and anchors of a state, as new Glyphs objects, ready to go into a layer."""
	shapes = buildShapes(data, GSPath, GSNode, GSComponent, NSPoint)
	anchors = [GSAnchor(name, NSPoint(x, y)) for name, x, y in data["a"]]
	return shapes, anchors


def signature(data):
	return json.dumps(data, sort_keys=True, separators=(",", ":"))


def pathsOf(data):
	return [s for s in data["s"] if s[0] == "p"]


def brushMoves(current, source, selected):
	"""History Brush: where the selected nodes go back to, as they were in `source`:
	[(path index, node index, x, y)], counting paths only. `selected` is a set of (path index, node
	index). An on-curve node brings its handles back with it, as dragging it takes them along. A path
	whose node count differs between the two is left alone; a node already in place is not listed."""
	cp, sp = pathsOf(current), pathsOf(source)
	moves = []
	for i, p in enumerate(cp):
		nodes, closed = p[2], p[1]
		n = len(nodes)
		if i >= len(sp) or len(sp[i][2]) != n:
			continue
		pick = set()
		for j in range(n):
			if (i, j) not in selected:
				continue
			pick.add(j)
			if nodes[j][2] == "offcurve":
				continue
			for k in (j - 1, j + 1):
				if closed:
					k %= n
				if 0 <= k < n and nodes[k][2] == "offcurve":
					pick.add(k)
		for j in sorted(pick):
			x, y = sp[i][2][j][:2]
			if (nodes[j][0], nodes[j][1]) != (x, y):
				moves.append((i, j, x, y))
	return moves


def _aligned(component):
	"""A component Glyphs places by itself (automatic alignment not switched off)."""
	extra = component[3] if len(component) > 3 else {}
	return extra.get("align", 0) != -1


def onlyRealigned(before, after):
	"""True when `after` is `before` with nothing changed but what Glyphs does by itself to a layer
	put back: the automatically aligned components placed anew (their base glyph has changed since)
	and, with them, the width. No path, anchor, hint or other value may differ."""
	if before is None or after is None:
		return False
	bs, ash = before["s"], after["s"]
	if len(bs) != len(ash):
		return False
	moved = False
	for b, a in zip(bs, ash):
		if b[0] != a[0] or b[1] != a[1] or b[3:] != a[3:]:
			return False
		if b[0] == "p":
			if b != a:
				return False
		elif b[2] != a[2]:
			if not _aligned(b):
				return False
			moved = True
	rest = lambda d: dict((k, v) for k, v in d.items() if k not in ("s", "w"))
	if rest(before) != rest(after):
		return False
	if before["w"] != after["w"]:
		if not any(s[0] == "c" and _aligned(s) for s in ash):
			return False
		moved = True
	return moved


# ----------------------------------------------------------------------
# what an edit is called
# ----------------------------------------------------------------------
def _parts(data):
	paths = pathsOf(data)
	comps = [s for s in data["s"] if s[0] == "c"]
	return paths, comps


def _plural(n, one, many):
	return one if n == 1 else many


def describe(before, after):
	"""A short name for the step from one state to the next, the way Photoshop names its states:
	what changed, in a word or two."""
	if before is None:
		return "Open"
	bp, bc = _parts(before)
	ap, ac = _parts(after)
	bn = sum(len(p[2]) for p in bp)
	an = sum(len(p[2]) for p in ap)
	changes = []
	if len(ap) > len(bp):
		changes.append(_plural(len(ap) - len(bp), "Add Path", "Add Paths"))
	elif len(ap) < len(bp):
		changes.append(_plural(len(bp) - len(ap), "Delete Path", "Delete Paths"))
	elif an > bn:
		changes.append(_plural(an - bn, "Add Node", "Add Nodes"))
	elif an < bn:
		changes.append(_plural(bn - an, "Delete Node", "Delete Nodes"))
	if len(ac) > len(bc):
		changes.append(_plural(len(ac) - len(bc), "Add Component", "Add Components"))
	elif len(ac) < len(bc):
		changes.append(_plural(len(bc) - len(ac), "Delete Component", "Delete Components"))
	if len(after["a"]) > len(before["a"]):
		changes.append("Add Anchor")
	elif len(after["a"]) < len(before["a"]):
		changes.append("Delete Anchor")
	if changes:
		if len(changes) == 1:
			return changes[0]
		if any(c.startswith("Add") for c in changes) and not any(c.startswith("Delete") for c in changes):
			return "Paste"
		return "Edit"
	apos = [[n[:2] for n in p[2]] for p in ap]
	bpos = [[n[:2] for n in p[2]] for p in bp]
	geometry = apos != bpos or [p[1] for p in ap] != [p[1] for p in bp]
	if geometry:
		if not all(len(a[2]) == len(b[2]) for a, b in zip(ap, bp)):
			return "Edit Path"
		# the same points, the other way round
		for a, b in zip(ap, bp):
			if a[2] != b[2] and sorted(map(tuple, (n[:2] for n in a[2]))) == sorted(map(tuple, (n[:2] for n in b[2]))):
				return "Reverse Path"
		deltas = set()
		total = moved = 0
		for a, b in zip(apos, bpos):
			for (x1, y1), (x0, y0) in zip(a, b):
				total += 1
				if (x1, y1) != (x0, y0):
					moved += 1
					deltas.add((round(x1 - x0, 2), round(y1 - y0, 2)))
		# an arrow key moves by 1, with Shift by 10; a point dragged along with it (a handle, the
		# opposite handle of a smooth node turning) moves by less, or the same
		small = all(abs(dx) <= NUDGE and abs(dy) <= NUDGE for dx, dy in deltas)
		if moved == total and len(deltas) == 1:
			dx, dy = next(iter(deltas))
			if after["w"] != before["w"] and dy == 0:
				return "Sidebearings"
			return "Nudge" if small else "Move"
		if small:
			return "Nudge"
		if moved == total:
			return "Transform"
		return "Move Nodes"
	bh, ah = before.get("h", []), after.get("h", [])
	if ah != bh:
		corners = all(h[1] for h in ah + bh)
		word = "Corner" if corners else "Hint"
		if len(ah) > len(bh):
			return "Add " + word
		if len(ah) < len(bh):
			return "Delete " + word
		return "Edit " + word
	conn = lambda ps: [[(n[4].get("c") if len(n) > 4 else None) for n in p[2]] for p in ps]
	if conn(ap) != conn(bp):
		stars = lambda ps: sum(1 for p in conn(ps) for c in p if c is not None)
		if stars(ap) > stars(bp):
			return "Star Node" if stars(ap) - stars(bp) == 1 else "Star Nodes"
		if stars(ap) < stars(bp):
			return "Unstar Node" if stars(bp) - stars(ap) == 1 else "Unstar Nodes"
		return "Node Connection"
	if [[n[2:4] for n in p[2]] for p in ap] != [[n[2:4] for n in p[2]] for p in bp]:
		return "Node Type"
	names = lambda ps: [[(n[4].get("n") if len(n) > 4 else None) for n in p[2]] for p in ps]
	if names(ap) != names(bp):
		return "Node Name"
	if [p[3:] for p in ap] != [p[3:] for p in bp]:
		return "Path Attributes"
	if [c[:3] for c in ac] != [c[:3] for c in bc]:
		if [c[1] for c in ac] != [c[1] for c in bc]:
			return "Replace Component"
		if sorted(map(json.dumps, ac)) == sorted(map(json.dumps, bc)):
			return "Reorder"
		return "Move Component"
	if ac != bc:
		ea = [c[3] if len(c) > 3 else {} for c in ac]
		eb = [c[3] if len(c) > 3 else {} for c in bc]
		if [e.get("smart") for e in ea] != [e.get("smart") for e in eb]:
			return "Smart Component"
		if [e.get("align") for e in ea] != [e.get("align") for e in eb]:
			return "Component Alignment"
		return "Component Anchor"
	bg, ag = before.get("g", []), after.get("g", [])
	if ag != bg:
		if len(ag) > len(bg):
			return "Add Guide"
		if len(ag) < len(bg):
			return "Delete Guide"
		if [g[:3] for g in ag] != [g[:3] for g in bg]:
			return "Move Guide"
		return "Edit Guide"
	if before.get("k") != after.get("k"):
		return "Metrics Keys"
	if before.get("b") != after.get("b"):
		return "Background"
	if after["a"] != before["a"]:
		return "Move Anchor"
	if after["w"] != before["w"]:
		return "Width"
	if after["s"] != before["s"]:
		return "Reorder"
	return "Edit"


# ----------------------------------------------------------------------
# the history of one layer
# ----------------------------------------------------------------------
def _state(name, data, t=None):
	return {"n": name, "d": data, "t": t if t is not None else time.time()}


class LayerHistory(object):
	"""The states of one layer, oldest first, with the current one; the snapshots above them.

	`current` is the state the layer is in. In linear history (Photoshop's default) the states after
	it are greyed: still there to go back to, gone as soon as something new is done. In non-linear
	history nothing is greyed and a new state just goes at the end. `snapshot` is the snapshot the
	layer was put back to, if it was; then every state is greyed. `compare` is the state or
	snapshot pinned for the ghost in the edit view: ("state", i) or ("snap", i)."""

	def __init__(self, states=None, current=0, snapshots=None, snapshot=None):
		self.states = states or []            # [{"n": name, "d": data, "t": seconds}]
		self.current = current
		self.snapshots = snapshots or []
		self.snapshot = snapshot
		self.compare = None
		self.settled = None                   # (signature, data): the layer as Glyphs placed it after a jump back
		self._sigs = None
		self._lastMerge = None

	# -- signatures, kept so that each update compares strings and nothing more
	def sig(self, i):
		if self._sigs is None or len(self._sigs) != len(self.states):
			self._sigs = [signature(s["d"]) for s in self.states]
		return self._sigs[i]

	def _changed(self):
		self._sigs = None
		self.settled = None

	@classmethod
	def start(cls, data, title, options=None, now=None):
		"""A layer seen for the first time: one state, "Open", and (unless switched off) one
		snapshot named after the glyph, as Photoshop puts the document's own snapshot on top."""
		options = options or Options()
		snaps = [_state(title, data, now)] if options.firstSnapshot else []
		return cls([_state("Open", data, now)], 0, snaps)

	def dimmed(self, i, options):
		if self.snapshot is not None:
			return True
		return (not options.nonLinear) and i > self.current

	def observe(self, data, options=None, now=None, undo=None):
		"""The layer as it is now. Returns True if the history changed.

		The same as the current state: nothing. After Glyphs' own Undo or Redo (`undo` True), a
		layer that looks like another state takes the current state there, one step or several.
		Anything else is a new state — also when it happens to look like an earlier one: every
		change is recorded. In linear history the greyed states after the current go. `undo` None
		means nobody knows (no Undo manager to listen to): then a look-alike is taken for an Undo."""
		options = options or Options()
		now = time.time() if now is None else now
		sig = signature(data)
		if self.settled is not None and sig == self.settled[0]:
			return False
		if self.snapshot is not None:
			snap = self.snapshots[self.snapshot]
			if sig == signature(snap["d"]):
				return False
			if "x" not in snap["d"] and "x" in data and legacy(data) == snap["d"]:
				snap["d"] = data
				return True
			if onlyRealigned(snap["d"], data):
				# Glyphs placed the aligned components anew: not an edit, the states stay
				self.settled = (sig, data)
				return False
			base = self.snapshots[self.snapshot]
			name = describe(self.settled[1] if self.settled else base["d"], data)
			if options.nonLinear:
				self.states.append(_state(base["n"], base["d"], now))
				self.states.append(_state(name, data, now))
			else:
				self.states = [_state(base["n"], base["d"], now), _state(name, data, now)]
			self.current = len(self.states) - 1
			self.snapshot = None
			self._trim(options)
			self._changed()
			return True
		if not self.states:
			self.states = [_state("Open", data, now)]
			self.current = 0
			self._changed()
			return True
		if sig == self.sig(self.current):
			return False
		cur = self.states[self.current]
		if "x" not in cur["d"] and "x" in data and legacy(data) == cur["d"]:
			# the same layer, only seen more fully than an older History could: no new state
			cur["d"] = data
			self._changed()
			return True
		# Undo or Redo: the nearest state that looks like this, behind first
		for d in (range(1, len(self.states)) if undo is not False else ()):
			for i in (self.current - d, self.current + d):
				if 0 <= i < len(self.states) and sig == self.sig(i):
					self.current = i
					self._lastMerge = None
					self.settled = None
					return True
		if self.current < len(self.states) - 1 and onlyRealigned(cur["d"], data):
			# back at an earlier state, Glyphs placed the aligned components anew (their base glyph
			# changed since): not an edit, and the states after it stay
			self.settled = (sig, data)
			return False
		name = "Undo" if undo else describe(self.settled[1] if self.settled else cur["d"], data)
		last = self.states[self.current]
		if (options.mergeMoves and name in MOVES and last["n"] == name and self.current > 0
				and self.current == len(self.states) - 1 and self._lastMerge is not None
				and now - self._lastMerge < MERGE_SECONDS):
			# one more nudge of the same kind: the state just grows
			last["d"] = data
			last["t"] = now
			self._lastMerge = now
			self._changed()
			return True
		if not options.nonLinear:
			del self.states[self.current + 1:]
		self.states.append(_state(name, data, now))
		self.current = len(self.states) - 1
		self._lastMerge = now if name in MOVES else None
		self._trim(options)
		self._changed()
		return True

	def _trim(self, options):
		extra = len(self.states) - max(1, int(options.maxStates))
		if extra > 0:
			del self.states[:extra]
			self.current = max(0, self.current - extra)
			if self.compare and self.compare[0] == "state":
				i = self.compare[1] - extra
				self.compare = ("state", i) if i >= 0 else None

	def goTo(self, i):
		"""Make state i the current one; returns its data, to be put in the layer."""
		self.current = max(0, min(i, len(self.states) - 1))
		self.snapshot = None
		self._lastMerge = None
		self.settled = None
		return self.states[self.current]["d"]

	def step(self, by):
		"""Step Forward (+1) or Backward (-1); None when there is nowhere to go."""
		if self.snapshot is not None:
			return None
		i = self.current + by
		if 0 <= i < len(self.states):
			return self.goTo(i)
		return None

	def goToSnapshot(self, i):
		self.snapshot = i
		self._lastMerge = None
		self.settled = None
		return self.snapshots[i]["d"]

	def currentData(self):
		if self.snapshot is not None:
			return self.snapshots[self.snapshot]["d"]
		return self.states[self.current]["d"] if self.states else None

	def currentName(self):
		if self.snapshot is not None:
			return self.snapshots[self.snapshot]["n"]
		return self.states[self.current]["n"] if self.states else ""

	def item(self, which):
		kind, i = which
		items = self.snapshots if kind == "snap" else self.states
		return items[i] if 0 <= i < len(items) else None

	def newSnapshot(self, now=None):
		self.snapshots.append(_state("Snapshot %d" % self.nextSnapshotNumber(), self.currentData(), now))
		return len(self.snapshots) - 1

	def nextSnapshotNumber(self):
		n = 0
		for s in self.snapshots:
			if s["n"].startswith("Snapshot "):
				try:
					n = max(n, int(s["n"][9:]))
				except ValueError:
					pass
		return n + 1

	def deleteSelected(self):
		"""The trash can. A snapshot that is selected goes, and the layer stays as it is. Otherwise the
		current state goes with every state after it (in non-linear history, only itself), and the
		layer goes back to the state before: its data is returned. The first state never goes."""
		if self.snapshot is not None:
			self.deleteSnapshot(self.snapshot)
			return None
		if self.current == 0:
			return None
		cut = self.current
		self.states[cut:] = []
		if self.compare and self.compare[0] == "state" and self.compare[1] >= cut:
			self.compare = None
		self.current = len(self.states) - 1
		self._changed()
		return self.states[self.current]["d"]

	def deleteSnapshot(self, i, now=None):
		"""Snapshot i goes; the layer stays as it is. If the layer was at that very snapshot, it becomes
		a state at the end of the list (named after it), so that nothing greyed is lost by the next
		edit; if it was at another snapshot, it stays there."""
		if not (0 <= i < len(self.snapshots)):
			return False
		snap = self.snapshots.pop(i)
		if self.snapshot == i:
			self.snapshot = None
			self.states.append(_state(snap["n"], snap["d"], now))
			self.current = len(self.states) - 1
			self._changed()
		elif self.snapshot is not None and self.snapshot > i:
			self.snapshot -= 1
		if self.compare and self.compare[0] == "snap":
			self.compare = None if self.compare[1] == i else (
				("snap", self.compare[1] - 1) if self.compare[1] > i else self.compare)
		return True

	def deleteState(self, i):
		"""Only state i goes (non-linear history, or the context menu). Not the current one."""
		if i == self.current or not (0 <= i < len(self.states)) or len(self.states) < 2:
			return False
		del self.states[i]
		if i < self.current:
			self.current -= 1
		if self.compare and self.compare[0] == "state":
			if self.compare[1] == i:
				self.compare = None
			elif self.compare[1] > i:
				self.compare = ("state", self.compare[1] - 1)
		self._changed()
		return True

	def clear(self, now=None):
		"""Only the current state is left, called Open again; the snapshots stay."""
		data = self.currentData()
		self.states = [_state("Open", data, now)] if data is not None else []
		self.current = 0
		self.snapshot = None
		if self.compare and self.compare[0] == "state":
			self.compare = None
		self._changed()

	def toJSON(self):
		return {"states": self.states, "current": self.current, "snapshots": self.snapshots}

	@classmethod
	def fromJSON(cls, d):
		states = d.get("states") or []
		for s in states + (d.get("snapshots") or []):
			s.setdefault("t", 0)
		h = cls(states, int(d.get("current") or 0), d.get("snapshots") or [])
		h.current = max(0, min(h.current, len(h.states) - 1))
		return h


# ----------------------------------------------------------------------
# the files on disk: a folder per font, a file per layer
# ----------------------------------------------------------------------
# Since 0.82 the files live in a folder of their own, not inside Glyphs' (the issue Florian Pircher
# opened on rsztype/Plugins); 0.83 renamed the plugin Glyphstory, and the folder with it. The older
# folders are moved there once, by migrate().
FOLDER = "~/Library/Application Support/es.resistenza.Glyphstory"
OLD_FOLDERS = ("~/Library/Application Support/es.resistenza.History",
	"~/Library/Application Support/Glyphs 4/History")


def folder():
	return os.path.expanduser(FOLDER)


def _move(new, old):
	import shutil
	if not os.path.isdir(old):
		return 0
	moved = 0
	try:
		if not os.path.exists(new):
			parent = os.path.dirname(new)
			if not os.path.isdir(parent):
				os.makedirs(parent)
			moved = len([n for n in os.listdir(old) if os.path.isdir(os.path.join(old, n))])
			shutil.move(old, new)
			return moved
		for n in os.listdir(old):
			src, dst = os.path.join(old, n), os.path.join(new, n)
			if not os.path.exists(dst):
				shutil.move(src, dst)
				moved += os.path.isdir(dst)
		if not [n for n in os.listdir(old) if not n.startswith(".")]:
			shutil.rmtree(old, ignore_errors=True)
	except (IOError, OSError):
		pass
	return moved


def migrate(new=None, old=None):
	"""Moves the histories kept by earlier versions into the folder of now: the whole folder when
	there is no new one yet, otherwise each font's folder the new one does not have. An old folder
	goes when it is left empty. Returns how many fonts' folders moved."""
	new = new or folder()
	olds = [old] if old else [os.path.expanduser(o) for o in OLD_FOLDERS]
	return sum(_move(new, o) for o in olds)


def fontKey(font):
	"""Where a font's history is kept: by the path of its file, or by its family name while it has
	none."""
	path = getattr(font, "filepath", None)
	ident = ("file:" + str(path)) if path else ("untitled:" + str(getattr(font, "familyName", "")))
	return hashlib.sha1(ident.encode("utf-8")).hexdigest()[:20]


def layerKey(layer):
	"""A layer's name in the files: its glyph's name and its own id. Not the glyph's id: Glyphs
	does not write that into the .glyphs file, and gives the glyph a new one every time the font is
	opened, so a history kept under it was never found again after closing the file."""
	glyph = layer.parent
	name = getattr(glyph, "name", None) or getattr(glyph, "id", "") or ""
	return "%s/%s" % (name, layer.layerId)


def _layerIdOf(key):
	return key.rsplit("/", 1)[-1]


# the files already looked into, path -> (mtime, layer key, signature of the state it was left in):
# a layer not found under its own name is looked for among them by its drawing
_INDEX = {}


def _indexed(path):
	try:
		t = os.path.getmtime(path)
	except OSError:
		_INDEX.pop(path, None)
		return None
	known = _INDEX.get(path)
	if known is not None and known[0] == t:
		return known
	try:
		with open(path, "r") as f:
			raw = json.load(f)
		h = raw.get("history", raw)
		states = h.get("states") or []
		cur = max(0, min(int(h.get("current") or 0), len(states) - 1))
		entry = (t, raw.get("layer", ""), signature(states[cur]["d"]) if states else None)
	except (IOError, OSError, ValueError, KeyError, TypeError, IndexError):
		entry = (t, "", None)
	_INDEX[path] = entry
	return entry


PURGED = ".purged"


# 0.86: a font's history in one file next to the font, Takk.glyphs -> Takk.glyphstory, for who wants
# it to travel with the font. The folder in Application Support stays the working copy; the file next
# to the font is read into it and written from it. Nothing in the file depends on the font's path.

def sidecarPath(font):
	path = getattr(font, "filepath", None)
	return (os.path.splitext(str(path))[0] + ".glyphstory") if path else None


def _readSidecar(path):
	import gzip
	with gzip.open(path, "rb") as f:
		raw = json.loads(f.read().decode("utf-8"))
	files = raw["files"]
	if not isinstance(files, dict):
		raise ValueError("not a Glyphstory file")
	return files


def importSidecar(path, directory):
	"""The layers in the file that this Mac does not have, or has older. Returns how many."""
	files = _readSidecar(path)
	if not os.path.isdir(directory):
		os.makedirs(directory)
	n = 0
	for name, rec in files.items():
		if os.path.basename(name) != name or not name.endswith(".json"):
			continue
		dst = os.path.join(directory, name)
		if os.path.isfile(dst) and os.path.getmtime(dst) >= rec["t"] - 0.001:
			continue
		with open(dst + ".tmp", "w") as f:
			f.write(rec["d"])
		os.utime(dst + ".tmp", (rec["t"], rec["t"]))
		os.rename(dst + ".tmp", dst)
		_INDEX.pop(dst, None)
		n += 1
	return n


def exportSidecar(directory, path):
	"""The font's folder into the file, merged with what the file already has: of each layer the
	newer of the two. Not written when nothing would change. Returns whether it was written."""
	import gzip
	old = {}
	if os.path.isfile(path):
		old = _readSidecar(path)
	files = dict(old)
	if os.path.isdir(directory):
		for name in os.listdir(directory):
			if not name.endswith(".json"):
				continue
			src = os.path.join(directory, name)
			t = os.path.getmtime(src)
			if name in files and files[name]["t"] >= t - 0.001:
				continue
			with open(src, "r") as f:
				files[name] = {"t": t, "d": f.read()}
	if os.path.isfile(path) and files == old:
		return False
	blob = json.dumps({"version": 1, "files": files}, separators=(",", ":")).encode("utf-8")
	with gzip.open(path + ".tmp", "wb") as f:
		f.write(blob)
	os.rename(path + ".tmp", path)
	return True


def _mtime(path):
	try:
		return os.path.getmtime(path)
	except OSError:
		return 0


def _fileName(key):
	return hashlib.sha1(key.encode("utf-8")).hexdigest()[:24] + ".json"


class FontHistory(object):
	"""Every layer's history for one font. Each layer is read from disk the first time it is
	asked for, and only the layers that changed are written back."""

	def __init__(self, key, base=None):
		self.key = key
		self.dir = os.path.join(base or folder(), key)
		self.layers = {}
		self.dirty = set()
		self._missing = set()
		self._retire = set()
		# History 0.1 kept a whole font in one file next to the folder: bring it over, once
		self._old = os.path.join(base or folder(), key + ".json")
		if os.path.isfile(self._old):
			try:
				with open(self._old, "r") as f:
					raw = json.load(f)
				for k, v in (raw.get("layers") or {}).items():
					self.layers[k] = LayerHistory.fromJSON(v)
					self.dirty.add(k)
			except (IOError, OSError, ValueError):
				pass

	def get(self, layerKey, elsewhere=None):
		"""The layer's history, read from this font's folder the first time.

		`elsewhere`: the layer's drawing as it is now. When nothing is kept under the layer's name,
		the history is looked for by that drawing: a file of the same layer (same layer id) whose
		last state is exactly what the layer shows. First in this font's folder — a history written
		before History 0.8, under the glyph's id, which changed at every opening, or a glyph renamed
		since — then in the other fonts' folders: the same file saved under another name, or moved,
		whose key changed with its path. What is found is kept from now on under the layer's name.
		A purged font has a mark in its folder, and nothing comes back to it from elsewhere."""
		h = self.layers.get(layerKey)
		if h is not None or layerKey in self._missing:
			return h
		name = _fileName(layerKey)
		try:
			with open(os.path.join(self.dir, name), "r") as f:
				raw = json.load(f)
			if raw.get("layer", layerKey) != layerKey:
				raise ValueError("another layer")
			h = LayerHistory.fromJSON(raw.get("history", raw))
		except (IOError, OSError, ValueError):
			h = None
		if h is None and elsewhere:
			h = self._found(layerKey, elsewhere)
			if h is not None:
				self.dirty.add(layerKey)
		if h is None:
			self._missing.add(layerKey)
		else:
			self.layers[layerKey] = h
		return h

	def _found(self, layerKey, data):
		want = signature(data)
		lid = _layerIdOf(layerKey)
		base = os.path.dirname(self.dir)
		folders = [self.dir]
		if not os.path.isfile(os.path.join(self.dir, PURGED)):
			try:
				folders += sorted((os.path.join(base, n) for n in os.listdir(base)
					if os.path.join(base, n) != self.dir), key=lambda d: -_mtime(d))
			except OSError:
				pass
		taken = set(self.layers.keys())
		for d in folders:
			try:
				names = [n for n in os.listdir(d) if n.endswith(".json")]
			except OSError:
				continue
			best, newest = None, -1
			for n in names:
				entry = _indexed(os.path.join(d, n))
				if entry is None or entry[2] != want or _layerIdOf(entry[1]) != lid:
					continue
				if d == self.dir and entry[1] in taken:
					continue                     # another glyph of this font, still in use
				if entry[0] > newest:
					best, newest = os.path.join(d, n), entry[0]
			if best is not None:
				try:
					with open(best, "r") as f:
						raw = json.load(f)
					h = LayerHistory.fromJSON(raw.get("history", raw))
					if d == self.dir:
						self._retire.add(best)    # rewritten under the new name at the next save
					return h
				except (IOError, OSError, ValueError):
					pass
		return None

	def put(self, layerKey, h):
		self.layers[layerKey] = h
		self._missing.discard(layerKey)
		self.dirty.add(layerKey)

	def touch(self, layerKey):
		self.dirty.add(layerKey)

	def save(self):
		if not self.dirty:
			return
		if not os.path.isdir(self.dir):
			os.makedirs(self.dir)
		for k in list(self.dirty):
			h = self.layers.get(k)
			if h is None:
				continue
			path = os.path.join(self.dir, _fileName(k))
			tmp = path + ".tmp"
			with open(tmp, "w") as f:
				json.dump({"version": 2, "layer": k, "history": h.toJSON()}, f, separators=(",", ":"))
			os.rename(tmp, path)
		self.dirty.clear()
		written = set(os.path.join(self.dir, _fileName(k)) for k in self.layers)
		for path in list(self._retire):
			if path not in written:
				try:
					os.remove(path)
				except OSError:
					pass
			_INDEX.pop(path, None)
		self._retire.clear()
		if os.path.isfile(self._old):
			os.remove(self._old)

	def purge(self):
		"""Every layer's history of this font, gone from memory and from disk."""
		self.layers.clear()
		self.dirty.clear()
		self._missing.clear()
		if os.path.isdir(self.dir):
			shutil.rmtree(self.dir)
		os.makedirs(self.dir)
		with open(os.path.join(self.dir, PURGED), "w") as f:
			f.write("")
		if os.path.isfile(self._old):
			os.remove(self._old)

	def size(self):
		return _size(self.dir)


def _size(path):
	total = 0
	if os.path.isdir(path):
		for n in os.listdir(path):
			try:
				total += os.path.getsize(os.path.join(path, n))
			except OSError:
				pass
	return total


def stale(days, keep=(), base=None, now=None):
	"""The fonts' folders where nothing was written for `days` days, but those in `keep` (the open
	fonts): [(folder, bytes)]."""
	base = base or folder()
	limit = (time.time() if now is None else now) - days * 86400
	out = []
	try:
		names = os.listdir(base)
	except OSError:
		return out
	for n in names:
		path = os.path.join(base, n)
		if n in keep or not os.path.isdir(path):
			continue
		try:
			newest = max([os.path.getmtime(os.path.join(path, f)) for f in os.listdir(path)] or [os.path.getmtime(path)])
		except OSError:
			continue
		if newest < limit:
			out.append((path, _size(path)))
	return out


def allFolders(base=None):
	base = base or folder()
	try:
		return [os.path.join(base, n) for n in os.listdir(base) if os.path.isdir(os.path.join(base, n))]
	except OSError:
		return []


def _sizeAll(base=None):
	return sum(_size(p) for p in allFolders(base))


def purgeFolders(paths):
	for path in paths:
		shutil.rmtree(path, ignore_errors=True)
	for path in list(_INDEX):
		if any(path.startswith(p + os.sep) for p in paths):
			_INDEX.pop(path, None)


