"""The scene as a 3D model: binary glTF 2.0 (.glb) that other 3D tools open.

WHAT IS IN IT. One node a well, named by its API number (no operator, lease or well name), its path as a line strip
in its class's colour, its perforated intervals as red lines, and a well with locations only as a point at its
surface; each formation surface as a translucent mesh in its colour; the property's outline as a line loop.

COORDINATES. glTF counts metres with Y up: X is east, Y is height above the scene's ground level, and Z is south
(minus north), all in the scene's local frame (a transverse Mercator projection on the scene's origin). The frame's
latitude and longitude, the ground's elevation in feet, and what each class of path rests on travel in the asset's
extras, so the model can be placed again. Nothing is exaggerated.

WHAT IT IS NOT. Class B paths are constructions from the records, class D planned holes; the model carries the same
classes and says so. It is not a survey, a geological model or an engineering drawing.
"""

from __future__ import annotations

import json
import struct

FT_M = 0.3048
CLASS_RGBA = {"A": (0.224, 0.816, 0.478, 1.0), "B": (1.0, 0.714, 0.282, 1.0), "C": (0.604, 0.651, 0.706, 1.0),
              "D": (0.706, 0.549, 1.0, 1.0)}
PERF_RGBA = (1.0, 0.302, 0.369, 1.0)
LINE, LINE_LOOP, LINE_STRIP, TRIANGLES, POINTS = 1, 2, 3, 4, 0


def _hex_rgba(h: str, a: float) -> tuple:
    h = h.lstrip("#")
    return (int(h[0:2], 16) / 255.0, int(h[2:4], 16) / 255.0, int(h[4:6], 16) / 255.0, a)


class _Builder:
    def __init__(self, ground_ft: float):
        self.ground = ground_ft
        self.bin = bytearray()
        self.views: list = []
        self.accessors: list = []
        self.meshes: list = []
        self.nodes: list = []
        self.materials: list = []
        self._mat: dict = {}

    def xyz(self, p) -> tuple:
        return (p[0] * FT_M, (p[2] - self.ground) * FT_M, -p[1] * FT_M)

    def material(self, name: str, rgba: tuple, blend: bool = False) -> int:
        if name in self._mat:
            return self._mat[name]
        m = {"name": name, "pbrMetallicRoughness": {"baseColorFactor": list(rgba), "metallicFactor": 0.0,
                                                    "roughnessFactor": 0.9}, "doubleSided": True}
        if blend:
            m["alphaMode"] = "BLEND"
        self.materials.append(m)
        self._mat[name] = len(self.materials) - 1
        return self._mat[name]

    def _view(self, data: bytes, target: int | None) -> int:
        while len(self.bin) % 4:
            self.bin.append(0)
        v = {"buffer": 0, "byteOffset": len(self.bin), "byteLength": len(data)}
        if target:
            v["target"] = target
        self.bin.extend(data)
        self.views.append(v)
        return len(self.views) - 1

    def positions(self, pts: list) -> int:
        flat = [c for p in pts for c in p]
        v = self._view(struct.pack(f"<{len(flat)}f", *flat), 34962)
        mn = [min(p[i] for p in pts) for i in range(3)]
        mx = [max(p[i] for p in pts) for i in range(3)]
        self.accessors.append({"bufferView": v, "componentType": 5126, "count": len(pts), "type": "VEC3",
                               "min": mn, "max": mx})
        return len(self.accessors) - 1

    def indices(self, idx: list) -> int:
        v = self._view(struct.pack(f"<{len(idx)}I", *idx), 34963)
        self.accessors.append({"bufferView": v, "componentType": 5125, "count": len(idx), "type": "SCALAR",
                               "min": [min(idx)], "max": [max(idx)]})
        return len(self.accessors) - 1

    def mesh(self, name: str, prims: list, extras: dict | None = None) -> None:
        self.meshes.append({"name": name, "primitives": prims})
        node = {"name": name, "mesh": len(self.meshes) - 1}
        if extras:
            node["extras"] = extras
        self.nodes.append(node)

    def glb(self, extras: dict) -> bytes:
        doc = {"asset": {"version": "2.0", "generator": "Renovo Subsurface (platform/subsurface/gltf.py)",
                         "extras": extras},
               "scene": 0, "scenes": [{"name": "subsurface", "nodes": list(range(len(self.nodes)))}],
               "nodes": self.nodes, "meshes": self.meshes, "materials": self.materials,
               "accessors": self.accessors, "bufferViews": self.views,
               "buffers": [{"byteLength": len(self.bin)}]}
        js = json.dumps(doc, separators=(",", ":")).encode()
        js += b" " * ((4 - len(js) % 4) % 4)
        binb = bytes(self.bin) + b"\0" * ((4 - len(self.bin) % 4) % 4)
        total = 12 + 8 + len(js) + 8 + len(binb)
        return (struct.pack("<4sII", b"glTF", 2, total) + struct.pack("<I4s", len(js), b"JSON") + js
                + struct.pack("<I4s", len(binb), b"BIN\0") + binb)


def scene_glb(sc: dict) -> bytes:
    """The scene's wells, formation surfaces and property outline as binary glTF."""
    ground = float(sc.get("ground_ft") or 0.0)
    b = _Builder(ground)
    for w in sc["wells"]:
        cls = w.get("class") or "C"
        mat = b.material(f"class {cls}", CLASS_RGBA.get(cls, CLASS_RGBA["C"]))
        prims = []
        path = w.get("path") or []
        if len(path) >= 2:
            prims.append({"attributes": {"POSITION": b.positions([b.xyz(p) for p in path])}, "mode": LINE_STRIP,
                          "material": mat})
        elif w.get("surface"):
            s = w["surface"]
            prims.append({"attributes": {"POSITION": b.positions([b.xyz((s["x"], s["y"], s.get("z") or ground))])},
                          "mode": POINTS, "material": mat})
        seg = []
        for pf in w.get("perforations") or []:
            pp = pf.get("path") or []
            for a, c in zip(pp, pp[1:]):
                seg += [b.xyz(a), b.xyz(c)]
        if seg:
            prims.append({"attributes": {"POSITION": b.positions(seg)}, "mode": LINE,
                          "material": b.material("perforated interval", PERF_RGBA)})
        if prims:
            b.mesh(w["api"], prims, {"class": cls, "class_name": w.get("class_name"), "status": w.get("status")})
    fs = ((sc.get("formations") or {}).get("surfaces")) or {}
    for unit, s in fs.items():
        g = s["grid"]
        pos, idx, at = [], [], {}
        for j in range(g["ny"]):
            for i in range(g["nx"]):
                z = g["z"][j][i]
                if z is not None:
                    at[(i, j)] = len(pos)
                    pos.append(b.xyz((g["x0"] + i * g["dx"], g["y0"] + j * g["dy"], z)))
        for j in range(g["ny"] - 1):
            for i in range(g["nx"] - 1):
                q = [at.get((i, j)), at.get((i + 1, j)), at.get((i, j + 1)), at.get((i + 1, j + 1))]
                if None in q:
                    continue
                idx += [q[0], q[2], q[1], q[1], q[2], q[3]]
        if idx:
            mat = b.material(f"{unit} top", _hex_rgba(s.get("color") or "#8899aa", 0.45), blend=True)
            b.mesh(f"{unit} top (interpolated)", [{"attributes": {"POSITION": b.positions(pos)},
                                                   "indices": b.indices(idx), "mode": TRIANGLES, "material": mat}],
                   {"unit": unit, "cross_validation": s.get("cross_validation"),
                    "said_as": "operators' filed tops interpolated, not a geological model"})
    for bd in sc.get("boundaries") or []:
        for k, ring in enumerate(bd.get("rings") or []):
            pts = [b.xyz((p[0], p[1], ground)) for p in ring]
            if len(pts) >= 3:
                b.mesh(f"property {bd.get('kind') or 'outline'} {k + 1}",
                       [{"attributes": {"POSITION": b.positions(pts)}, "mode": LINE_LOOP,
                         "material": b.material("property outline", (0.22, 0.776, 0.851, 1.0))}])
    fr = sc.get("frame") or {}
    extras = {
        "units": "metres; Y up (height above the scene's ground), X east, Z south",
        "frame": {"lat0": fr.get("lat0"), "lon0": fr.get("lon0"), "projection": fr.get("projection")},
        "ground_elevation_ft": ground,
        "classes": [{k: c[k] for k in ("class", "name", "what")} for c in sc.get("legend") or []],
        "store": sc.get("store"),
        "is_not": "a survey, a geological model or an engineering drawing: class B paths are constructions from the "
        "records and class D holes are planned",
    }
    return b.glb(extras)


def read_glb(data: bytes) -> tuple[dict, bytes]:
    """The JSON and the binary chunk of a .glb, checked for the header and chunk layout glTF 2.0 requires."""
    magic, version, total = struct.unpack_from("<4sII", data, 0)
    if magic != b"glTF" or version != 2 or total != len(data):
        raise ValueError("not a glTF 2.0 binary of its stated length")
    jl, jt = struct.unpack_from("<I4s", data, 12)
    if jt != b"JSON" or jl % 4:
        raise ValueError("the first chunk is not an aligned JSON chunk")
    doc = json.loads(data[20:20 + jl])
    bl, bt = struct.unpack_from("<I4s", data, 20 + jl)
    if bt != b"BIN\0" or bl % 4:
        raise ValueError("the second chunk is not an aligned binary chunk")
    return doc, data[28 + jl:28 + jl + bl]
