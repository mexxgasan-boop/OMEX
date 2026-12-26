"""Набор для построения моделей кодом. Координаты как в Unreal: сантиметры, X вперёд, Y вправо, Z вверх.

В Blender ось Y смотрит в другую сторону, поэтому при сборке модель отражается, а обход граней меняется.
"""
import pathlib

import bpy  # первым: bmesh и mathutils появляются только вместе с ним
import bmesh
import numpy as np
from mathutils import Matrix, Vector

OUT = pathlib.Path(__file__).parent


def unit(v):
    v = np.asarray(v, float)
    return v / max(np.linalg.norm(v), 1e-9)


class Model:
    def __init__(self, name):
        self.name = name
        self.points, self.faces, self.uvs, self.face_slots, self.slots = [], [], [], [], []
        self.extra_uvs = None

    def slot(self, name):
        if name not in self.slots:
            self.slots.append(name)
        return self.slots.index(name)

    def add(self, points, faces, slot, uvs=None):
        """uvs — по списку пар на грань. Без них — проекция по ближайшей оси, 1 единица = 1 метр."""
        points = np.asarray(points, float)
        start, index = len(self.points), self.slot(slot)
        self.points.extend(points)
        for i, face in enumerate(faces):
            if uvs is None:
                corner = points[list(face)]
                n = np.abs(np.cross(corner[1] - corner[0], corner[2] - corner[0]))
                axis = int(np.argmax(n))
                a, b = ((1, 2), (0, 2), (0, 1))[axis]
                self.uvs.append(corner[:, (a, b)] / 100.0)
            else:
                self.uvs.append(np.asarray(uvs[i], float))
            self.faces.append([start + k for k in face])
            self.face_slots.append(index)

    def box(self, center, size, slot, bevel=0.0, segments=1, turn=None):
        """Брусок. bevel — ширина фаски, turn — углы (рыскание, тангаж, крен) в градусах."""
        bm = bmesh.new()
        bmesh.ops.create_cube(bm, size=1.0)
        bmesh.ops.scale(bm, vec=Vector(size), verts=bm.verts)
        if bevel > 0.0:
            bmesh.ops.bevel(bm, geom=bm.edges[:], offset=bevel, segments=segments, profile=0.5, affect="EDGES")
        rotation = Matrix.Identity(3)
        if turn is not None:
            yaw, pitch, roll = np.radians(turn)
            rotation = Matrix.Rotation(yaw, 3, "Z") @ Matrix.Rotation(-pitch, 3, "Y") @ Matrix.Rotation(roll, 3, "X")
        local = np.array([v.co[:] for v in bm.verts])
        faces = [[v.index for v in f.verts] for f in bm.faces]
        uvs = []
        for f in bm.faces:
            axis = int(np.argmax(np.abs(f.normal)))
            a, b = ((1, 2), (0, 2), (0, 1))[axis]
            uvs.append([(v.co[a] / 100.0 + center[a] / 100.0, v.co[b] / 100.0 + center[b] / 100.0) for v in f.verts])
        bm.free()
        self.add(local @ np.array(rotation).T + np.asarray(center, float), faces, slot, uvs)

    def tube(self, path, radius, slot, sides=10, closed=False):
        """Труба вдоль ломаной. radius — число или список по точкам."""
        path = np.asarray(path, float)
        count = len(path)
        radii = np.broadcast_to(np.asarray(radius, float), (count,))
        tangents = [unit(path[(i + 1) % count] - path[i - 1]) if closed or 0 < i < count - 1 else unit(path[min(i + 1, count - 1)] - path[max(i - 1, 0)]) for i in range(count)]
        side = unit(np.cross(tangents[0], (0, 0, 1) if abs(tangents[0][2]) < 0.9 else (1, 0, 0)))
        rings, length = [], [0.0]
        for i in range(count):
            side = unit(side - tangents[i] * side.dot(tangents[i]))
            up = np.cross(tangents[i], side)
            angle = np.arange(sides) * 2 * np.pi / sides
            rings.append(path[i] + radii[i] * (np.cos(angle)[:, None] * side + np.sin(angle)[:, None] * up))
            if i:
                length.append(length[-1] + np.linalg.norm(path[i] - path[i - 1]))
        points = np.concatenate(rings)
        faces, uvs = [], []
        around = 2 * np.pi * radii.max() / 100.0 / sides
        for i in range(count if closed else count - 1):
            j = (i + 1) % count
            v0, v1 = length[i] / 100.0, (length[j] if j else length[-1] + np.linalg.norm(path[0] - path[-1])) / 100.0
            for k in range(sides):
                n = (k + 1) % sides
                faces.append([i * sides + k, i * sides + n, j * sides + n, j * sides + k])
                uvs.append([(k * around, v0), ((k + 1) * around, v0), ((k + 1) * around, v1), (k * around, v1)])
        if not closed:
            disk = [(np.cos(a) * radii.max() / 100.0, np.sin(a) * radii.max() / 100.0) for a in np.arange(sides) * 2 * np.pi / sides]
            faces.append(list(range(sides))[::-1]); uvs.append(disk[::-1])
            faces.append([(count - 1) * sides + k for k in range(sides)]); uvs.append(disk)
        self.add(points, faces, slot, uvs)

    def lathe(self, profile, slot, center=(0, 0, 0), sides=32, axis="z"):
        """Тело вращения. profile — список (радиус, высота) снизу вверх, если смотреть снаружи."""
        profile = np.asarray(profile, float)
        angle = np.arange(sides) * 2 * np.pi / sides
        points = np.stack([np.outer(profile[:, 0], np.cos(angle)), np.outer(profile[:, 0], np.sin(angle)), np.repeat(profile[:, 1:2], sides, 1)], -1).reshape(-1, 3)
        if axis == "x":
            points = points[:, [2, 0, 1]]
        elif axis == "y":
            points = points[:, [1, 2, 0]]
        travelled = np.concatenate([[0.0], np.cumsum(np.linalg.norm(np.diff(profile, axis=0), axis=1))]) / 100.0
        width = 2 * np.pi * profile[:, 0].max() / 100.0 / sides
        faces, uvs = [], []
        for i in range(len(profile) - 1):
            for k in range(sides):
                n = (k + 1) % sides
                face, uv = [i * sides + k, i * sides + n, (i + 1) * sides + n, (i + 1) * sides + k], [(k * width, travelled[i]), ((k + 1) * width, travelled[i]), ((k + 1) * width, travelled[i + 1]), (k * width, travelled[i + 1])]
                if profile[i, 0] < 1e-6:
                    face, uv = face[1:], uv[1:]
                elif profile[i + 1, 0] < 1e-6:
                    face, uv = face[:3], uv[:3]
                faces.append(face); uvs.append(uv)
        self.add(points + np.asarray(center, float), faces, slot, uvs)

    def surface(self, x, y, z, slot, metres=1.0):
        """Поверхность по сетке: x, y, z — массивы [строка, столбец], лицевая сторона вверх."""
        rows, columns = z.shape
        i, j = np.meshgrid(np.arange(rows - 1), np.arange(columns - 1), indexing="ij")
        a = (i * columns + j).ravel()
        faces = np.stack([a, a + 1, a + columns + 1, a + columns], -1)
        points = np.stack([x, y, z], -1).reshape(-1, 3)
        flat = points[:, :2] / 100.0 / metres
        self.add(points, faces.tolist(), slot, flat[faces])

    def build(self, angle=35.0, weighted=True):
        """Собирает сетку Blender: сглаживание по углу, крупные грани остаются плоскими."""
        points = np.asarray(self.points, np.float64) * (0.01, -0.01, 0.01)
        mesh = bpy.data.meshes.new(self.name)
        sizes = np.fromiter((len(f) for f in self.faces), int, len(self.faces))
        corners = np.fromiter((k for f in self.faces for k in f[::-1]), int, sizes.sum())
        uv = np.concatenate([u[::-1] for u in self.uvs])
        mesh.vertices.add(len(points))
        mesh.vertices.foreach_set("co", points.ravel())
        mesh.loops.add(len(corners))
        mesh.loops.foreach_set("vertex_index", corners)
        mesh.polygons.add(len(sizes))
        mesh.polygons.foreach_set("loop_start", np.concatenate([[0], np.cumsum(sizes)[:-1]]))
        mesh.polygons.foreach_set("material_index", np.asarray(self.face_slots))
        layer = mesh.uv_layers.new(name="UVMap")
        layer.data.foreach_set("uv", uv.ravel())
        for number, extra in enumerate(self.extra_uvs or [], 1):
            mesh.uv_layers.new(name=f"UV{number}").data.foreach_set("uv", np.asarray(extra, float).ravel())
        for slot in self.slots:
            mesh.materials.append(bpy.data.materials.get(slot) or bpy.data.materials.new(slot))
        mesh.update(calc_edges=True)
        assert not mesh.validate(), f"{self.name}: сломанная геометрия"
        mesh.shade_smooth()
        mesh.set_sharp_from_angle(angle=np.radians(angle))
        body = bpy.data.objects.new(self.name, mesh)
        bpy.context.scene.collection.objects.link(body)
        if weighted:
            modifier = body.modifiers.new("Normals", "WEIGHTED_NORMAL")
            modifier.keep_sharp = True
            ready = bpy.data.meshes.new_from_object(body.evaluated_get(bpy.context.evaluated_depsgraph_get()))
            body.modifiers.clear()
            body.data = ready
            ready.name = self.name
        return body


def export(body):
    for other in bpy.context.scene.objects:
        other.select_set(other is body)
    bpy.context.view_layer.objects.active = body
    bpy.ops.export_scene.fbx(
        filepath=str(OUT / f"{body.name}.fbx"), use_selection=True, object_types={"MESH"}, apply_unit_scale=True,
        apply_scale_options="FBX_SCALE_NONE", axis_forward="-Z", axis_up="Y", mesh_smooth_type="FACE", use_tspace=False,
        add_leaf_bones=False, bake_anim=False, path_mode="STRIP")


def bounds(body):
    """Размеры модели в сантиметрах Unreal: по ним сборщик карты проверит, что оси не перепутались."""
    points = np.array([v.co[:] for v in body.data.vertices]) * (100.0, -100.0, 100.0)
    return [round(float(v), 1) for v in points.min(0)], [round(float(v), 1) for v in points.max(0)]
