"""Bakes chosen GLB files from the purchased farm pack into one small file for the game.

    python3 bake_pack.py <folder with the .glb files> <maplehollow folder>

Writes res/models/pack.bin (geometry) and data/pack.json (index and colours).
Needs numpy and Pillow on the computer that bakes. The game itself needs neither.

pack.bin, per part: vertices as 3 x uint16 position, then 3 x int8 normal, then
uint8 colour, each block together, then uint16 triangle indices. Little endian.
"""
import io
import json
import os
import struct
import sys

import numpy as np
from PIL import Image

PARTS = ("hangar_002 hangar_011 tower_002 house_008 coop_002 stall_001 fence_001 fence_015 chicken_001 chicken_003 cow_001 sheep_001 "
         "car_015 tractor_001 tree_001 tree_003 tree_010 fir_tree_001 bush_001 hay_001 hay_002 case_001 cart_001 pointer_002 "
         "plant_001 plant_006 plant_007").split()
TYPES = {5121: "u1", 5123: "<u2", 5125: "<u4", 5126: "<f4"}
WIDTH = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}


def rotation(q):
    x, y, z, w = q
    return np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                     [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                     [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])


def read(path):
    """Positions, normals, one colour per triangle, and triangles of a one-mesh GLB."""
    raw = open(path, "rb").read()
    size = struct.unpack_from("<I", raw, 12)[0]
    doc, blob = json.loads(raw[20:20 + size]), raw[28 + size:]
    if len(doc["nodes"]) != 1 or len(doc["meshes"][0]["primitives"]) != 1:
        raise SystemExit(f"{path}: expected one node with one primitive")

    def values(i):
        a = doc["accessors"][i]
        v, n = doc["bufferViews"][a["bufferView"]], WIDTH[a["type"]]
        return np.frombuffer(blob, TYPES[a["componentType"]], a["count"] * n, v.get("byteOffset", 0) + a.get("byteOffset", 0)).reshape(-1, n)

    node, prim = doc["nodes"][0], doc["meshes"][0]["primitives"][0]
    turn = rotation(node.get("rotation", (0, 0, 0, 1)))
    pos = values(prim["attributes"]["POSITION"]) * np.array(node.get("scale", (1, 1, 1))) @ turn.T
    nor = values(prim["attributes"]["NORMAL"]) @ turn.T
    uv, tri = values(prim["attributes"]["TEXCOORD_0"]), values(prim["indices"]).reshape(-1, 3).astype(int)
    view = doc["bufferViews"][doc["images"][0]["bufferView"]]
    start = view.get("byteOffset", 0)
    image = np.asarray(Image.open(io.BytesIO(blob[start:start + view["byteLength"]])).convert("RGB"))
    mid = (uv[tri].mean(1) % 1.0 * image.shape[0]).astype(int)
    return pos, nor, ["#%02x%02x%02x" % tuple(c) for c in image[mid[:, 1], mid[:, 0]]], tri


def main(source, app):
    colors, index, blob = [], {}, bytearray()
    for name in PARTS:
        pos, nor, paint, tri = read(os.path.join(source, name + ".glb"))
        low, span = pos.min(0), float((pos.max(0) - pos.min(0)).max())
        grid = np.rint((pos - low) / span * 65535).astype(int)
        flat = np.rint(nor * 127).astype(int)
        seen, verts, idx, used = {}, [], [], []
        for face, color in zip(tri, paint):
            if color not in colors:
                colors.append(color)
            if color not in used:
                used.append(color)
            corners = []
            for v in face:
                key = (*grid[v], *flat[v], colors.index(color))
                if key not in seen:
                    seen[key] = len(verts)
                    verts.append(key)
                corners.append(seen[key])
            if len(set(corners)) == 3:
                idx += corners
        v = np.array(verts)
        index[name] = {"at": len(blob), "verts": len(v), "idx": len(idx), "low": [round(float(n), 4) for n in low], "span": round(span, 5)}
        blob += v[:, :3].astype("<u2").tobytes() + v[:, 3:6].astype("i1").tobytes() + v[:, 6].astype("u1").tobytes()
        blob += np.array(idx, "<u2").tobytes()
        print(f"{name:14} {len(idx) // 3:5} triangles {len(v):5} vertices  {' '.join(used)}")
    os.makedirs(os.path.join(app, "res/models"), exist_ok=True)
    open(os.path.join(app, "res/models/pack.bin"), "wb").write(blob)
    with open(os.path.join(app, "data/pack.json"), "w") as f:
        f.write('{\n"colors": ' + json.dumps(colors) + ',\n"parts": {\n' + ",\n".join(f'"{k}": {json.dumps(v)}' for k, v in index.items()) + "\n}\n}\n")
    print(len(colors), "colours,", len(blob), "bytes")


if __name__ == "__main__":
    main(*sys.argv[1:3])
