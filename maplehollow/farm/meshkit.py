"""Small low-poly mesh builder.

Every part is coloured by pointing its uv at one cell of a shared palette
texture. That lets every model use a single material, so scenery merges into one
mesh and repeated models batch together. Shapes from the farm pack follow the
same rule: `Builder.part` copies one in from res/models/pack.bin.
"""
import math
from array import array

from components.extras.engine3d import Material, Mesh, MeshData, TextureAsset, TextureSettings

COLORS = {
    "grass": "#7cc04b", "grass_dark": "#5da43c", "grass_light": "#97d45f", "soil": "#7a4b2c", "soil_dark": "#613a21",
    "soil_wet": "#8c5835", "path": "#dbb57c", "path_dark": "#c49a62", "wood": "#a9693a", "wood_dark": "#7d4a28",
    "wood_light": "#d29a5c", "cream": "#fff3dc", "white": "#ffffff", "red": "#d2433a", "red_dark": "#a92f2b",
    "teal": "#2fa7a0", "teal_dark": "#1f7d7b", "orange": "#f28c28", "orange_dark": "#cf6c14", "blue": "#4a90d9",
    "blue_dark": "#336bab", "yellow": "#ffcf3f", "wheat": "#efbb45", "wheat_dark": "#d29a2c", "leaf": "#4f9d3a",
    "leaf_dark": "#38802f", "leaf_light": "#78c24a", "maple": "#ee7b30", "maple_dark": "#d65a26", "pine": "#2f7d4f",
    "pine_dark": "#256542", "stone": "#a7adb0", "stone_dark": "#7e868b", "metal": "#59626b", "black": "#33363c",
    "glass": "#bfe6f5", "pink": "#f5a8a8", "water": "#55bfe3", "water_light": "#8edcf2", "straw": "#f0d27a",
    "engine": "#3f9a5a", "engine_dark": "#2c7443",
}
CELLS = 16
CELL_PX = 4
_INDEX = {name: i for i, name in enumerate(COLORS)}


class Pack:
    """Shapes baked from the purchased farm pack by tools/bake_pack.py."""
    parts, blob = {}, b""

    @classmethod
    def load(cls, root, index):
        """Reads the pack once. Its colours join the shared palette under their own hex names."""
        for color in index["colors"]:
            if color not in _INDEX:
                _INDEX[color] = len(COLORS)
                COLORS[color] = color
        cls.colors, cls.parts = index["colors"], index["parts"]
        with open(root + "/res/models/pack.bin", "rb") as f:
            cls.blob = f.read()

    @classmethod
    def arrays(cls, name):
        """Returns (part, positions, normals, colour numbers, indices)."""
        p = cls.parts[name]
        at, n = p["at"], p["verts"]
        out = [p]
        for code, size in (("H", n * 6), ("b", n * 3), ("B", n), ("H", p["idx"] * 2)):
            out.append(array(code, cls.blob[at:at + size]))
            at += size
        return out


def palette_material():
    size = CELLS * CELL_PX
    pixels = bytearray(size * size * 4)
    for name, i in _INDEX.items():
        rgba = bytes.fromhex(COLORS[name][1:]) + b"\xff"
        row, col = divmod(i, CELLS)
        for y in range(row * CELL_PX, (row + 1) * CELL_PX):
            start = (y * size + col * CELL_PX) * 4
            pixels[start:start + CELL_PX * 4] = rgba * CELL_PX
    texture = TextureAsset.from_pixels(size, size, bytes(pixels), "rgba8",
                                       TextureSettings(False, "nearest", "clamp"), "farm_palette")
    return Material.pbr("#ffffff", 0.0, 0.9).set("base_map", texture)


class Builder:
    """Collects parts, then makes one mesh. Methods return self for chaining."""

    def __init__(self):
        self.pos, self.nor, self.uv, self.idx = array("f"), array("f"), array("f"), array("I")
        self.ox = self.oy = self.oz = 0.0
        self.cos, self.sin, self.k = 1.0, 0.0, 1.0

    def at(self, x=0.0, y=0.0, z=0.0, yaw=0.0, scale=1.0):
        """Places every later part relative to this point."""
        a = math.radians(yaw)
        self.ox, self.oy, self.oz = x, y, z
        self.cos, self.sin, self.k = math.cos(a), math.sin(a), scale
        return self

    def _vertex(self, p, n, uv):
        c, s, k = self.cos, self.sin, self.k
        self.pos.extend((self.ox + (p[0] * c + p[2] * s) * k, self.oy + p[1] * k, self.oz + (p[2] * c - p[0] * s) * k))
        self.nor.extend((n[0] * c + n[2] * s, n[1], n[2] * c - n[0] * s))
        self.uv.extend(uv)

    def part(self, name, x=0.0, y=0.0, z=0.0, yaw=0.0, scale=1.0, recolor=None):
        """Adds a pack shape. `recolor` maps its hex colours to other palette names."""
        part, pos, nor, paint, idx = Pack.arrays(name)
        uvs = []
        for color in Pack.colors:
            row, col = divmod(_INDEX[(recolor or {}).get(color, color)], CELLS)
            uvs.append(((col + 0.5) / CELLS, (row + 0.5) / CELLS))
        a = math.radians(yaw)
        c, s, k = math.cos(a), math.sin(a), scale * self.k
        c, s = c * self.cos - s * self.sin, s * self.cos + c * self.sin
        ox = self.ox + (x * self.cos + z * self.sin) * self.k
        oz = self.oz + (z * self.cos - x * self.sin) * self.k
        unit = part["span"] / 65535.0 * k
        lx, ly, lz = (v * k for v in part["low"])
        oy = self.oy + y * self.k + ly
        base = len(self.pos) // 3
        add_pos, add_nor, add_uv = self.pos.extend, self.nor.extend, self.uv.extend
        nc, ns, nk = c / 127.0, s / 127.0, 1.0 / 127.0
        for i, tint in enumerate(paint):
            j = i * 3
            px, pz = lx + pos[j] * unit, lz + pos[j + 2] * unit
            add_pos((ox + px * c + pz * s, oy + pos[j + 1] * unit, oz + pz * c - px * s))
            px, pz = nor[j], nor[j + 2]
            add_nor((px * nc + pz * ns, nor[j + 1] * nk, pz * nc - px * ns))
            add_uv(uvs[tint])
        self.idx.extend([base + i for i in idx])
        return self

    def face(self, points, color):
        """Flat polygon, counter-clockwise from outside."""
        a, b, c = points[0], points[1], points[2]
        u = (b[0] - a[0], b[1] - a[1], b[2] - a[2])
        v = (c[0] - a[0], c[1] - a[1], c[2] - a[2])
        n = (u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0])
        d = math.sqrt(n[0] * n[0] + n[1] * n[1] + n[2] * n[2]) or 1.0
        n = (n[0] / d, n[1] / d, n[2] / d)
        row, col = divmod(_INDEX[color], CELLS)
        uv = ((col + 0.5) / CELLS, (row + 0.5) / CELLS)
        base = len(self.pos) // 3
        for p in points:
            self._vertex(p, n, uv)
        for i in range(1, len(points) - 1):
            self.idx.extend((base, base + i, base + i + 1))
        return self

    def box(self, x, y, z, w, h, d, color, top=None, taper=1.0):
        """Box standing on y. `taper` shrinks the top face."""
        x0, x1, z0, z1, y1 = w / 2, w / 2 * taper, d / 2, d / 2 * taper, y + h
        a, b, c, e = (x - x0, y, z + z0), (x + x0, y, z + z0), (x + x0, y, z - z0), (x - x0, y, z - z0)
        f, g, i, j = (x - x1, y1, z + z1), (x + x1, y1, z + z1), (x + x1, y1, z - z1), (x - x1, y1, z - z1)
        for quad in ((a, b, g, f), (b, c, i, g), (c, e, j, i), (e, a, f, j)):
            self.face(quad, color)
        return self.face((f, g, i, j), top or color)

    def lathe(self, x, y, z, profile, color, sides=7):
        """Spins (radius, height) pairs, listed bottom to top, around y."""
        ring = [(math.cos(i * math.tau / sides), math.sin(i * math.tau / sides)) for i in range(sides)]
        for (r0, h0), (r1, h1) in zip(profile, profile[1:]):
            for i in range(sides):
                (c0, s0), (c1, s1) = ring[i], ring[(i + 1) % sides]
                low = [(x + c0 * r0, y + h0, z + s0 * r0), (x + c1 * r0, y + h0, z + s1 * r0)]
                high = [(x + c1 * r1, y + h1, z + s1 * r1), (x + c0 * r1, y + h1, z + s0 * r1)]
                if r0 < 1e-4:
                    pts = [low[0], high[1], high[0]]
                elif r1 < 1e-4:
                    pts = [high[0], low[1], low[0]]
                else:
                    pts = [high[1], high[0], low[1], low[0]]
                self.face(pts, color)
        return self

    def ball(self, x, y, z, r, color, sides=7, squash=1.0):
        q = r * squash
        return self.lathe(x, y, z, [(0, -q), (r * .72, -q * .7), (r, 0), (r * .72, q * .7), (0, q)], color, sides)

    def cone(self, x, y, z, r, h, color, sides=7):
        return self.lathe(x, y, z, [(0, 0), (r, 0), (0, h)], color, sides)

    def wheel(self, x, y, z, r, width, color="black", hub="cream", sides=9):
        """Wheel whose axle runs along z."""
        half = width / 2
        rim = [(x + math.cos(i * math.tau / sides) * r, y + math.sin(i * math.tau / sides) * r) for i in range(sides)]
        for i in range(sides):
            p, q = rim[i], rim[(i + 1) % sides]
            self.face([(p[0], p[1], z + half), (p[0], p[1], z - half), (q[0], q[1], z - half), (q[0], q[1], z + half)], color)
        for side, scale, col in ((half, 1.0, color), (half + .01, .5, hub)):
            ring = [(x + (px - x) * scale, y + (py - y) * scale) for px, py in rim]
            self.face([(px, py, z + side) for px, py in ring], col)
            self.face([(px, py, z - side) for px, py in reversed(ring)], col)
        return self

    def roof(self, x, y, z, w, h, d, color, gable, over=0.25, thick=0.12):
        """Pitched roof with its ridge along z and coloured gable walls."""
        for zz, order in ((z + d / 2, 1), (z - d / 2, -1)):
            self.face([(x - w / 2, y, zz), (x + w / 2, y, zz), (x, y + h, zz)][::order], gable)
        hw, hd = w / 2 + over, d / 2 + over
        low = y - over * h / (w / 2)
        for side in (1, -1):
            e, r = x + side * hw, x
            top = [(e, low + thick, z + hd), (e, low + thick, z - hd), (r, y + h + thick, z - hd), (r, y + h + thick, z + hd)]
            self.face(top[::side], color)
            for zz, flip in ((z + hd, side), (z - hd, -side)):
                self.face([(e, low, zz), (e, low + thick, zz), (r, y + h + thick, zz), (r, y + h, zz)][::flip], color)
            self.face([(e, low, z + hd), (e, low, z - hd), (e, low + thick, z - hd), (e, low + thick, z + hd)][::side], color)
        return self

    def flat(self, x, y, z, w, d, color):
        return self.face([(x - w / 2, y, z + d / 2), (x + w / 2, y, z + d / 2), (x + w / 2, y, z - d / 2),
                          (x - w / 2, y, z - d / 2)], color)

    def mesh(self, name):
        data = MeshData()
        data.position, data.normal, data.uv, data.indices = self.pos, self.nor, self.uv, self.idx
        return Mesh(data, name)
