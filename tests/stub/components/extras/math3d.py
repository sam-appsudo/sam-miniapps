import math


class Vec3:
    __slots__ = ("x", "y", "z")

    def __init__(self, x=0, y=0, z=0):
        self.x, self.y, self.z = float(x), float(y), float(z)

    def __add__(self, o): return Vec3(self.x + o.x, self.y + o.y, self.z + o.z)
    def __sub__(self, o): return Vec3(self.x - o.x, self.y - o.y, self.z - o.z)
    def __mul__(self, k): return Vec3(self.x * k, self.y * k, self.z * k)
    def __neg__(self): return self * -1
    def dot(self, o): return self.x * o.x + self.y * o.y + self.z * o.z
    def cross(self, o): return Vec3(self.y * o.z - self.z * o.y, self.z * o.x - self.x * o.z, self.x * o.y - self.y * o.x)
    def length(self): return math.sqrt(self.dot(self))
    def normalized(self): return self * (1 / (self.length() or 1))
    def to_tuple(self): return self.x, self.y, self.z


class Quat:
    __slots__ = ("x", "y", "z", "w")

    def __init__(self, x=0, y=0, z=0, w=1):
        self.x, self.y, self.z, self.w = x, y, z, w

    @staticmethod
    def from_axis_angle(axis, degrees):
        a, h = axis.normalized(), math.radians(degrees) / 2
        s = math.sin(h)
        return Quat(a.x * s, a.y * s, a.z * s, math.cos(h))

    @staticmethod
    def from_euler(x, y, z):
        q = Quat.from_axis_angle
        return q(Vec3(0, 1, 0), y) * q(Vec3(1, 0, 0), x) * q(Vec3(0, 0, 1), z)

    def __mul__(self, o):
        a, b = self, o
        return Quat(a.w * b.x + a.x * b.w + a.y * b.z - a.z * b.y, a.w * b.y - a.x * b.z + a.y * b.w + a.z * b.x,
                    a.w * b.z + a.x * b.y - a.y * b.x + a.z * b.w, a.w * b.w - a.x * b.x - a.y * b.y - a.z * b.z)

    def turn(self, v):
        u = Vec3(self.x, self.y, self.z)
        t = u.cross(v) * 2
        return v + t * self.w + u.cross(t)
