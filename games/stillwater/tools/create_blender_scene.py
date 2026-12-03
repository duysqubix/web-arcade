"""Build Stillwater in the open Blender Text Editor; never save or render.

Run with Alt-P. Each run adds a new, independent scene and asset collection.
Blender 5.2 is the authoring target. See BLENDER.md for use and export limits.
"""

import math
from pathlib import Path

import bpy
from mathutils import Vector


SCENE_BASENAME = "Stillwater | Bathhouse"
USE_CPU_CYCLES = True
ARCH_SEGMENTS = 48
TUBE_SIDES = 12
EXPORT_DIRECTORY = Path.home() / ".repos/web-arcade/games/stillwater/tools/out"


def linear_color(value):
    """Convert a six-digit sRGB palette swatch to Blender linear RGBA."""
    channels = [int(value[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    return tuple(c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
                 for c in channels) + (1.0,)


def node_input(node, name, value):
    socket = node.inputs.get(name)
    if socket is not None:
        socket.default_value = value


def material(name, swatch, roughness=0.45, metallic=0.0):
    result = bpy.data.materials.new("SW | " + name)
    result.use_nodes = True
    result.diffuse_color = linear_color(swatch)
    shader = result.node_tree.nodes.get("Principled BSDF")
    shader.inputs["Base Color"].default_value = result.diffuse_color
    shader.inputs["Roughness"].default_value = roughness
    shader.inputs["Metallic"].default_value = metallic
    return result, shader


def tile_material(name, first, second, size=0.22):
    result, shader = material(name, first, 0.23)
    nodes, links = result.node_tree.nodes, result.node_tree.links
    coordinates = nodes.new("ShaderNodeTexCoord")
    coordinates.location = (-750, 80)
    brick = nodes.new("ShaderNodeTexBrick")
    brick.label = "Meter-scaled ceramic / fine recessed grout"
    brick.location = (-520, 180)
    brick.offset = 0.0
    brick.inputs["Scale"].default_value = 1.0
    brick.inputs["Brick Width"].default_value = size
    brick.inputs["Row Height"].default_value = size
    brick.inputs["Mortar Size"].default_value = 0.0035
    node_input(brick, "Mortar Smooth", 0.0018)
    brick.inputs["Color1"].default_value = linear_color(first)
    brick.inputs["Color2"].default_value = linear_color(second)
    brick.inputs["Mortar"].default_value = linear_color("84918a")
    links.new(coordinates.outputs["UV"], brick.inputs["Vector"])
    links.new(brick.outputs["Color"], shader.inputs["Base Color"])
    noise = nodes.new("ShaderNodeTexNoise")
    noise.location = (-520, -130)
    noise.inputs["Scale"].default_value = 135.0
    noise.inputs["Detail"].default_value = 2.0
    links.new(coordinates.outputs["UV"], noise.inputs["Vector"])
    fine = nodes.new("ShaderNodeBump")
    fine.location = (-270, -140)
    fine.inputs["Strength"].default_value = 0.12
    fine.inputs["Distance"].default_value = 0.0012
    links.new(noise.outputs["Fac"], fine.inputs["Height"])
    grout = nodes.new("ShaderNodeBump")
    grout.location = (-50, 0)
    grout.invert = True
    grout.inputs["Strength"].default_value = 0.48
    grout.inputs["Distance"].default_value = 0.006
    links.new(brick.outputs["Fac"], grout.inputs["Height"])
    links.new(fine.outputs["Normal"], grout.inputs["Normal"])
    links.new(grout.outputs["Normal"], shader.inputs["Normal"])
    node_input(shader, "Coat Weight", 0.3)
    node_input(shader, "Coat Roughness", 0.16)
    result["surface_notes"] = "UVMap uses meters; procedural grout requires baking for glTF."
    return result


def textured_material(name, first, second, roughness, scale, bump_distance):
    result, shader = material(name, first, roughness)
    nodes, links = result.node_tree.nodes, result.node_tree.links
    coordinates = nodes.new("ShaderNodeTexCoord")
    coordinates.location = (-700, 0)
    noise = nodes.new("ShaderNodeTexNoise")
    noise.location = (-480, 0)
    noise.inputs["Scale"].default_value = scale
    noise.inputs["Detail"].default_value = 4.0
    noise.inputs["Roughness"].default_value = 0.7
    links.new(coordinates.outputs["UV"], noise.inputs["Vector"])
    ramp = nodes.new("ShaderNodeValToRGB")
    ramp.location = (-250, 120)
    ramp.color_ramp.elements[0].position = 0.12
    ramp.color_ramp.elements[0].color = linear_color(first)
    ramp.color_ramp.elements[1].position = 0.88
    ramp.color_ramp.elements[1].color = linear_color(second)
    links.new(noise.outputs["Fac"], ramp.inputs["Fac"])
    links.new(ramp.outputs["Color"], shader.inputs["Base Color"])
    bump = nodes.new("ShaderNodeBump")
    bump.location = (-20, -100)
    bump.inputs["Strength"].default_value = 0.22
    bump.inputs["Distance"].default_value = bump_distance
    links.new(noise.outputs["Fac"], bump.inputs["Height"])
    links.new(bump.outputs["Normal"], shader.inputs["Normal"])
    return result


def make_materials():
    palette = {
        "ivory": tile_material("Ivory glazed tile", "d8decf", "c4d3c6"),
        "celadon": tile_material("Celadon glazed tile", "86aca0", "739b90"),
        "deep_tile": tile_material("Deep green border", "416d63", "355b55", 0.11),
        "pool": tile_material("Pool mosaic", "9cc6b5", "7cad9e", 0.10),
        "floor": tile_material("Worn porcelain floor", "cbd4c7", "bacabe", 0.34),
        "stone": textured_material("Aged limestone", "b4af94", "ddd8bd", 0.73, 5, 0.018),
        "plaster": textured_material("Lime plaster vault", "c8ccb9", "e3e1ca", 0.86, 2.8, 0.012),
        "teak": textured_material("Oiled teak", "79523a", "b1875b", 0.4, 13, 0.003),
        "cloth": textured_material("Cotton terry", "d6d7c4", "edeada", 0.94, 170, 0.0025),
        "cloth_green": textured_material("Woven green stripe", "426e62", "6a8e7d", 0.9, 150, 0.0025),
    }
    palette["steel"], shader = material("Brushed stainless", "c1cbcb", 0.2, 1.0)
    node_input(shader, "Anisotropic IOR Level", 0.35)
    wood_nodes, wood_links = palette["teak"].node_tree.nodes, palette["teak"].node_tree.links
    grain = wood_nodes.new("ShaderNodeVectorMath")
    grain.operation = "MULTIPLY"
    grain.inputs[1].default_value = (35, 0.7, 1)
    wood_links.new(wood_nodes.get("Texture Coordinate").outputs["UV"], grain.inputs[0])
    wood_links.new(grain.outputs["Vector"], wood_nodes.get("Noise Texture").inputs["Vector"])
    palette["bronze"], _ = material("Aged lamp bronze", "656653", 0.36, 0.83)
    palette["dark"], _ = material("Drain shadow", "172824", 0.86)
    palette["lettering"], _ = material("Painted bathhouse lettering", "45675b", 0.78)
    palette["lamp"], shader = material("Warm opal glass", "fff0c1", 0.27)
    node_input(shader, "Emission Color", linear_color("ffe1a1"))
    node_input(shader, "Emission Strength", 3.0)
    palette["window"], shader = material("Frosted clerestory glass", "dce8da", 0.44)
    node_input(shader, "Emission Color", linear_color("e1efdf"))
    node_input(shader, "Emission Strength", 0.6)
    palette["water"], shader = material("Still mineral water", "92bdb0", 0.085)
    node_input(shader, "Transmission Weight", 0.78)
    node_input(shader, "IOR", 1.333)
    node_input(shader, "Coat Weight", 0.25)
    nodes, links = palette["water"].node_tree.nodes, palette["water"].node_tree.links
    coordinates = nodes.new("ShaderNodeTexCoord")
    wave = nodes.new("ShaderNodeTexWave")
    wave.wave_type = "BANDS"
    wave.bands_direction = "X"
    wave.inputs["Scale"].default_value = 1.8
    wave.inputs["Distortion"].default_value = 5.0
    wave.inputs["Detail"].default_value = 3.0
    links.new(coordinates.outputs["UV"], wave.inputs["Vector"])
    bump = nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.18
    bump.inputs["Distance"].default_value = 0.018
    links.new(wave.outputs["Color"], bump.inputs["Height"])
    links.new(bump.outputs["Normal"], shader.inputs["Normal"])
    volume = nodes.new("ShaderNodeVolumeAbsorption")
    volume.inputs["Color"].default_value = linear_color("9cc6b4")
    volume.inputs["Density"].default_value = 0.13
    links.new(volume.outputs["Volume"], nodes.get("Material Output").inputs["Volume"])
    return palette


def collection(name, parent):
    result = bpy.data.collections.new("SW | " + name)
    parent.children.link(result)
    return result


def mesh_object(name, vertices, faces, target, surface, smooth=False, face_uvs=None):
    """Build direct data, so the user's mode, selection and active object are irrelevant."""
    data = bpy.data.meshes.new("SW | " + name)
    data.from_pydata(vertices, [], faces)
    data.update()
    data.materials.append(surface)
    uv = data.uv_layers.new(name="UVMap")
    for polygon in data.polygons:
        polygon.use_smooth = smooth
        axis = max(range(3), key=lambda i: abs(polygon.normal[i]))
        axes = ((1, 2), (0, 2), (0, 1))[axis]
        for corner, loop_index in enumerate(polygon.loop_indices):
            position = data.vertices[data.loops[loop_index].vertex_index].co
            uv.data[loop_index].uv = (face_uvs[polygon.index][corner] if face_uvs
                                      else (position[axes[0]], position[axes[1]]))
    result = bpy.data.objects.new("SW | " + name, data)
    target.objects.link(result)
    return result


def bevel(obj, width=0.025, segments=3):
    modifier = obj.modifiers.new("Small worn edge", "BEVEL")
    modifier.width = width
    modifier.segments = segments
    modifier.limit_method = "ANGLE"
    modifier.angle_limit = math.radians(28)
    return obj


def box(name, size, position, target, surface, edge=0.02):
    x, y, z = (value / 2 for value in size)
    vertices = [(-x, -y, -z), (x, -y, -z), (x, y, -z), (-x, y, -z),
                (-x, -y, z), (x, -y, z), (x, y, z), (-x, y, z)]
    faces = [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4),
             (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]
    obj = mesh_object(name, vertices, faces, target, surface)
    obj.location = position
    if edge:
        bevel(obj, min(edge, min(size) / 4))
    return obj


def tube(name, points, radius, target, surface, sides=TUBE_SIDES, closed=False):
    path = [Vector(p) for p in points]
    vertices, faces, uvs = [], [], []
    distances = [0.0]
    for index in range(1, len(path)):
        distances.append(distances[-1] + (path[index] - path[index - 1]).length)
    previous_across = None
    for index, point in enumerate(path):
        before = path[(index - 1) % len(path)] if closed else path[max(index - 1, 0)]
        after = path[(index + 1) % len(path)] if closed else path[min(index + 1, len(path) - 1)]
        tangent = (after - before).normalized()
        across = previous_across - tangent * previous_across.dot(tangent) if previous_across is not None else None
        if across is None or across.length < 0.00001:
            reference = Vector((0, 0, 1)) if abs(tangent.z) < 0.95 else Vector((0, 1, 0))
            across = tangent.cross(reference)
        across.normalize()
        previous_across = across.copy()
        up = tangent.cross(across).normalized()
        for side in range(sides):
            angle = 2 * math.pi * side / sides
            vertices.append(tuple(point + radius * (across * math.cos(angle) + up * math.sin(angle))))
    for index in range(len(path) if closed else len(path) - 1):
        following = (index + 1) % len(path)
        along = distances[following] if following else distances[-1] + (path[0] - path[-1]).length
        for side in range(sides):
            next_side = (side + 1) % sides
            faces.append((index * sides + side, index * sides + next_side,
                          following * sides + next_side, following * sides + side))
            uvs.append([(distances[index], side * 2 * math.pi * radius / sides),
                        (distances[index], (side + 1) * 2 * math.pi * radius / sides),
                        (along, (side + 1) * 2 * math.pi * radius / sides),
                        (along, side * 2 * math.pi * radius / sides)])
    if not closed:
        faces += [tuple(reversed(range(sides))), tuple((len(path) - 1) * sides + i for i in range(sides))]
        for face in faces[-2:]:
            uvs.append([(vertices[i][0], vertices[i][1]) for i in face])
    return mesh_object(name, vertices, faces, target, surface, True, uvs)


def cylinder(name, radius, height, position, target, surface, sides=32):
    obj = tube(name, [(0, 0, -height / 2), (0, 0, height / 2)], radius, target, surface, sides)
    obj.location = position
    # Tube side smoothing must not round the two flat end caps.
    for face in obj.data.polygons[-2:]:
        face.use_smooth = False
    return bevel(obj, min(0.009, height / 4), 2)


def arch(name, inner, outer, spring, depth, target, surface, segments=ARCH_SEGMENTS):
    vertices, faces, uvs = [], [], []
    for i in range(segments + 1):
        angle = math.pi * i / segments
        for y in (-depth / 2, depth / 2):
            for radius in (inner, outer):
                vertices.append((radius * math.cos(angle), y, spring + radius * math.sin(angle)))
    for i in range(segments):
        start = 4 * i
        for face, radius in [((0, 4, 6, 2), inner), ((1, 3, 7, 5), outer),
                             ((0, 1, 5, 4), None), ((2, 6, 7, 3), None)]:
            indices = tuple(start + j for j in face)
            faces.append(indices)
            if radius is None:
                uvs.append([(vertices[j][0], vertices[j][2]) for j in indices])
            else:
                uvs.append([(math.atan2(vertices[j][2] - spring, vertices[j][0]) * radius,
                             vertices[j][1]) for j in indices])
    faces.extend([(0, 2, 3, 1), tuple(4 * segments + j for j in (0, 1, 3, 2))])
    uvs.extend([[(vertices[j][0], vertices[j][1]) for j in face] for face in faces[-2:]])
    obj = mesh_object(name, vertices, faces, target, surface, False, uvs)
    for polygon in obj.data.polygons[:-2]:
        polygon.use_smooth = polygon.index % 4 < 2
    return bevel(obj, 0.012, 2)


def sector(name, inner, outer, start, end, bottom, top, target, surface, segments=40):
    vertices, faces = [], []
    for i in range(segments + 1):
        angle = start + (end - start) * i / segments
        for z in (bottom, top):
            for radius in (inner, outer):
                vertices.append((radius * math.sin(angle), radius * math.cos(angle) - 2.2, z))
    for i in range(segments):
        j = 4 * i
        faces.extend(tuple(j + k for k in face) for face in
                     [(0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)])
    faces.extend([(0, 1, 3, 2), tuple(4 * segments + j for j in (0, 2, 3, 1))])
    faces = [tuple(reversed(face)) for face in faces]
    uvs = []
    for index, face in enumerate(faces):
        corners = []
        for vertex in face:
            x, y, z = vertices[vertex]
            radius = math.hypot(x, y + 2.2)
            distance = math.atan2(x, y + 2.2) * 2.2
            corners.append((radius, z) if index >= segments * 4 else
                           ((distance, radius) if index % 4 < 2 else (distance, z)))
        uvs.append(corners)
    obj = mesh_object(name, vertices, faces, target, surface, face_uvs=uvs)
    for polygon in obj.data.polygons[:segments * 4]:
        polygon.use_smooth = polygon.index % 4 >= 2
    return bevel(obj, 0.012, 2)


def asset(name, library, description):
    result = collection(name, library)
    result.asset_mark()
    result.asset_data.description = description
    result["units"] = "meters; Blender Z up; ground at Z=0"
    return result


def place(source, name, target, position=(0, 0, 0), angle=0.0):
    """Linked mesh duplicates keep the kit editable without collection-instance export ambiguity."""
    root = bpy.data.objects.new("SW | " + name, None)
    root.empty_display_type = "PLAIN_AXES"
    root.empty_display_size = 0.3
    target.objects.link(root)
    root.location = position
    root.rotation_euler.z = angle
    for original in source.all_objects:
        obj = original.copy()
        obj.name = "SW | " + name + " / " + original.name.removeprefix("SW | ")
        obj.parent = root
        target.objects.link(obj)
    return root


def pier(target, palette, x=0.0):
    box("Limestone foot", (0.9, 0.94, 0.18), (x, 0, 0.09), target, palette["stone"], 0.045)
    box("Green plinth", (0.68, 0.72, 0.64), (x, 0, 0.50), target, palette["celadon"], 0.045)
    box("Ivory tiled shaft", (0.62, 0.66, 3.96), (x, 0, 2.80), target, palette["ivory"], 0.045)
    box("Dark collar", (0.70, 0.74, 0.095), (x, 0, 4.81), target, palette["deep_tile"], 0.018)
    box("Limestone impost", (0.9, 0.94, 0.15), (x, 0, 4.925), target, palette["stone"], 0.035)


def build_kit(library, palette):
    kit = {}
    kit["pier"] = asset("Pier 5m", library, "Tiled pier, rounded corners, stone foot and impost; ground pivot.")
    pier(kit["pier"], palette)
    kit["arch"] = asset("Arch 6m clear", library, "6 m clear span; spring 5 m; clear crown 8 m; 48 curved segments.")
    arch("Glazed arch", 3, 3.45, 5, 0.7, kit["arch"], palette["ivory"])
    for y in (-0.372, 0.372):
        trim = arch("Celadon archivolt", 3.35, 3.45, 5, 0.045, kit["arch"], palette["celadon"])
        trim.location.y = y
    kit["gateway"] = asset("Gateway 6m × 8m", library, "Complete two-pier gateway; snap at floor center; nominal bay pitch 6.9 m.")
    arch("Gateway arch", 3, 3.45, 5, 0.72, kit["gateway"], palette["ivory"])
    pier(kit["gateway"], palette, -3.45)
    pier(kit["gateway"], palette, 3.45)
    kit["wall"] = asset("Tiled wall 3m", library, "3 m wide wall panel with green dado, dark border and limestone cap.")
    box("Ivory wall", (3, 0.28, 3.6), (0, 0, 1.8), kit["wall"], palette["ivory"])
    box("Green dado", (3, 0.30, 1.22), (0, -0.02, 0.61), kit["wall"], palette["celadon"])
    box("Dado pencil border", (3, 0.32, 0.08), (0, -0.035, 1.25), kit["wall"], palette["deep_tile"], 0.01)
    kit["ladder"] = asset("Pool ladder", library, "Stainless ladder; deck is local +Y, water is -Y; three submerged steps.")
    for x in (-0.29, 0.29):
        path = [(x, 0.45, 0.045), (x, 0.45, 0.4), (x, 0.45, 0.68)]
        path += [(x, 0.15 + 0.30 * math.cos(math.pi * i / 20),
                  0.68 + 0.30 * math.sin(math.pi * i / 20)) for i in range(1, 21)]
        path += [(x, -0.15, 0.35), (x, -0.15, 0.0), (x, -0.15, -0.7)]
        tube("Swept stainless handrail", path, 0.029, kit["ladder"], palette["steel"], 16)
        cylinder("Deck anchor", 0.085, 0.028, (x, 0.45, 0.025), kit["ladder"], palette["steel"])
        for offset in (-0.055, 0.055):
            cylinder("Anchor screw", 0.008, 0.005, (x + offset, 0.45, 0.041), kit["ladder"], palette["bronze"], 8)
    for z in (0.04, -0.23, -0.50):
        box("Non-slip ladder tread", (0.61, 0.14, 0.035), (0, -0.15, z), kit["ladder"], palette["steel"], 0.012)
        for y in (-0.185, -0.15, -0.115):
            box("Tread grip", (0.51, 0.009, 0.004), (0, y, z + 0.019), kit["ladder"], palette["dark"], 0.001)
    kit["bench"] = asset("Curved teak bench", library, "110-degree bench with individual radial teak slats, tiled apron and stone feet.")
    sector("Tiled curved apron", 1.97, 2.49, -0.96, 0.96, 0.30, 0.43, kit["bench"], palette["celadon"])
    for i in range(32):
        angle = -0.96 + 1.92 * i / 32
        sector("Teak slat %02d" % (i + 1), 1.94, 2.52, angle + 0.006,
               angle + 1.92 / 32 - 0.006, 0.435, 0.49, kit["bench"], palette["teak"], 2)
    for angle in (-0.72, 0.0, 0.72):
        foot = box("Bench stone foot", (0.17, 0.46, 0.30),
                   (2.23 * math.sin(angle), 2.23 * math.cos(angle) - 2.2, 0.15),
                   kit["bench"], palette["stone"], 0.028)
        foot.rotation_euler.z = -angle
    kit["towel"] = asset("Draped cotton towel", library, "Soft modeled drape; ivory terry with woven green end stripes; bench-height profile.")
    vertices, faces = [], []
    nx, ny = 12, 32
    for j in range(ny + 1):
        y = -0.60 + 1.20 * j / ny
        for i in range(nx + 1):
            x = -0.28 + 0.56 * i / nx
            z = 0.515 - max(0, abs(y) - 0.24) * 0.92 + 0.012 * math.cos(x * 42 + y * 4)
            vertices.append((x, y, z))
    for j in range(ny):
        for i in range(nx):
            a = j * (nx + 1) + i
            faces.append((a, a + 1, a + nx + 2, a + nx + 1))
    towel = mesh_object("Cotton drape", vertices, faces, kit["towel"], palette["cloth"], True)
    towel.data.materials.append(palette["cloth_green"])
    for face in towel.data.polygons:
        if face.index // nx in (3, 5, 26, 28):
            face.material_index = 1
    cloth_edge = towel.modifiers.new("Woven thickness", "SOLIDIFY")
    cloth_edge.thickness = 0.006
    kit["drain"] = asset("Round floor drain", library, "30 cm stainless grate; modeled open slots above a dark drain well.")
    cylinder("Drain well", 0.15, 0.025, (0, 0, 0.006), kit["drain"], palette["dark"])
    circle = [(0.145 * math.cos(i * math.tau / 48), 0.145 * math.sin(i * math.tau / 48), 0.024) for i in range(48)]
    tube("Drain rim", circle, 0.012, kit["drain"], palette["steel"], 8, True)
    for i in range(-5, 6):
        x = i * 0.023
        length = 2 * math.sqrt(0.132 ** 2 - x ** 2)
        box("Drain grate", (0.012, length, 0.012), (x, 0, 0.026), kit["drain"], palette["steel"], 0.003)
    kit["channel"] = asset("Channel drain 1.6m", library, "Linear stainless overflow grate, laid along local X.")
    box("Channel recess", (1.6, 0.16, 0.035), (0, 0, 0.008), kit["channel"], palette["dark"], 0.005)
    for y in (-0.082, 0.082):
        box("Channel edge", (1.62, 0.014, 0.025), (0, y, 0.02), kit["channel"], palette["steel"], 0.004)
    for i in range(40):
        box("Channel slat", (0.013, 0.15, 0.015), (-0.78 + i * 0.04, 0, 0.025), kit["channel"], palette["steel"], 0.003)
    kit["lamp"] = asset("Oval bulkhead lamp", library, "Bronze cage and opal diffuser; mounts against local XZ, faces -Y; add light separately.")
    back = cylinder("Bulkhead backing", 0.25, 0.075, (0, 0, 0), kit["lamp"], palette["bronze"], 48)
    back.rotation_euler.x = math.pi / 2
    back.scale.y = 1.38
    lens = cylinder("Opal diffuser", 0.218, 0.095, (0, -0.06, 0), kit["lamp"], palette["lamp"], 48)
    lens.rotation_euler.x = math.pi / 2
    lens.scale.y = 1.38
    cage = [(0.23 * math.cos(i * math.tau / 48), -0.125, 0.317 * math.sin(i * math.tau / 48)) for i in range(48)]
    tube("Oval bronze cage", cage, 0.016, kit["lamp"], palette["bronze"], 8, True)
    for x in (-0.11, 0, 0.11):
        height = 0.29 * math.sqrt(1 - (x / 0.23) ** 2)
        tube("Cage vertical", [(x, -0.132, -height), (x, -0.15, 0), (x, -0.132, height)],
             0.012, kit["lamp"], palette["bronze"], 8)
    return kit


def spandrel(name, radius, spring, top, depth, target, surface):
    """Solid masonry over an arch; rectangular top meets the vault spring beam."""
    vertices, faces = [], []
    for i in range(ARCH_SEGMENTS + 1):
        x = -radius + 2 * radius * i / ARCH_SEGMENTS
        bottom = spring + math.sqrt(max(0.0, radius * radius - x * x))
        for y in (-depth / 2, depth / 2):
            vertices.extend([(x, y, bottom), (x, y, top)])
    for i in range(ARCH_SEGMENTS):
        j = 4 * i
        faces.extend(tuple(j + k for k in f) for f in
                     [(0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)])
    faces += [(0, 1, 3, 2), tuple(4 * ARCH_SEGMENTS + j for j in (0, 2, 3, 1))]
    return mesh_object(name, vertices, faces, target, surface)


def vault(name, half_width, rise, spring, depth, target, surface, thickness=0.16):
    vertices, faces, uvs = [], [], []
    length = 0.0
    along = []
    previous = None
    for i in range(65):
        angle = i * math.pi / 64
        point = Vector((half_width * math.cos(angle), 0, spring + rise * math.sin(angle)))
        if previous is not None:
            length += (point - previous).length
        previous = point
        along.append(length)
        for y in (-depth / 2, depth / 2):
            vertices.extend([(point.x, y, point.z), (point.x, y, point.z + thickness)])
    for i in range(64):
        j = i * 4
        for face_index, f in enumerate([(0, 4, 6, 2), (1, 3, 7, 5), (0, 1, 5, 4), (2, 6, 7, 3)]):
            face = tuple(j + k for k in f)
            faces.append(face)
            uvs.append([(along[k // 4], vertices[k][1]) if face_index < 2 else
                        (vertices[k][0], vertices[k][2]) for k in face])
    faces += [(0, 2, 3, 1), (256, 257, 259, 258)]
    uvs += [[(vertices[k][0], vertices[k][2]) for k in face] for face in faces[-2:]]
    obj = mesh_object(name, vertices, faces, target, surface, False, uvs)
    for face in obj.data.polygons[:-2]:
        face.use_smooth = face.index % 4 < 2
    return obj


def area_light(name, position, target_point, energy, color, size, target, size_y=None):
    data = bpy.data.lights.new("SW | " + name, "AREA")
    data.energy = energy
    data.color = linear_color(color)[:3]
    data.shape = "RECTANGLE" if size_y else "DISK"
    data.size = size
    if size_y:
        data.size_y = size_y
    obj = bpy.data.objects.new("SW | " + name, data)
    target.objects.link(obj)
    obj.location = position
    obj.rotation_euler = (Vector(target_point) - obj.location).to_track_quat("-Z", "Y").to_euler()
    return obj


def lettering(text, position, size, target, surface):
    data = bpy.data.curves.new("SW | " + text, "FONT")
    data.body = text
    data.align_x = "CENTER"
    data.size = size
    data.space_character = 1.2
    data.extrude = 0.001
    data.materials.append(surface)
    obj = bpy.data.objects.new("SW | " + text, data)
    target.objects.link(obj)
    obj.location = position
    obj.rotation_euler.x = math.pi / 2
    return obj


def build_room(hero, kit, palette):
    architecture = collection("01 Architecture", hero)
    pool = collection("02 Pool and overflow", hero)
    props = collection("03 Furniture and details", hero)
    lighting = collection("04 Lighting", hero)
    # The four slabs leave a real opening for the lowered pool basin.
    for x in (-8.25, 8.25):
        box("Side deck", (7.5, 24, 0.24), (x, 0, -0.12), architecture, palette["floor"])
    for y in (-9.25, 9.25):
        box("End deck", (9, 5.5, 0.24), (0, y, -0.12), architecture, palette["floor"])
    box("Pool basin", (9.15, 13.15, 0.22), (0, 0, -0.87), pool, palette["pool"])
    for x in (-4.54, 4.54):
        box("Pool side lining", (0.18, 13.15, 0.78), (x, 0, -0.39), pool, palette["pool"])
        box("Rounded limestone coping", (0.40, 13.45, 0.16), (x, 0, 0.035), pool, palette["stone"], 0.045)
        box("Green pool border", (0.11, 13.8, 0.022), (x * 1.1, 0, 0.016), pool, palette["deep_tile"], 0.005)
    for y in (-6.54, 6.54):
        box("Pool end lining", (9.0, 0.18, 0.78), (0, y, -0.39), pool, palette["pool"])
        box("Rounded limestone coping", (9.45, 0.40, 0.16), (0, y, 0.035), pool, palette["stone"], 0.045)
        box("Green pool border", (10.05, 0.11, 0.022), (0, y * 1.077, 0.016), pool, palette["deep_tile"], 0.005)
    box("Water volume", (8.89, 12.89, 0.60), (0, 0, -0.445), pool, palette["water"], 0)
    for step in range(3):
        top = -0.20 - step * 0.19
        box("Submerged entry step %d" % (step + 1), (3.6, 0.38, top + 0.76),
            (0, -6.21 + step * 0.37, (top - 0.76) / 2), pool, palette["pool"], 0.025)
    place(kit["ladder"], "East pool ladder", props, (4.54, -3.8, 0.11), -math.pi / 2)
    place(kit["ladder"], "West pool ladder", props, (-4.54, 3.8, 0.11), math.pi / 2)
    for side in (-1, 1):
        for y in (-4.8, -1.6, 1.6, 4.8):
            place(kit["channel"], "Pool overflow", pool, (side * 5.24, y, 0.001), math.pi / 2)

    # Three bays per colonnade: 6 m openings, 6.9 m center-to-center pitch.
    for x in (-7.5, 7.5):
        for y in (-10.35, -3.45, 3.45, 10.35):
            place(kit["pier"], "Arcade pier", architecture, (x, y, 0), math.pi / 2)
        for y in (-6.9, 0, 6.9):
            place(kit["arch"], "Arcade arch", architecture, (x, y, 0), math.pi / 2)
            wall = spandrel("Arcade spandrel", 3.45, 5, 9.3, 0.66, architecture, palette["plaster"])
            wall.location = (x, y, 0)
            wall.rotation_euler.z = math.pi / 2
        box("Vault spring cornice", (0.84, 24, 0.22), (x, 0, 9.26), architecture, palette["stone"], 0.045)
    vault("Continuous lime barrel vault", 7.5, 1.9, 9.3, 24, architecture, palette["plaster"])
    for y in (-11.7, -6.9, 0, 6.9, 11.7):
        rib = vault("Vault transverse rib", 7.5, 1.9, 9.23, 0.22, architecture, palette["stone"], 0.22)
        rib.location.y = y
    for x in (-9.75, 9.75):
        box("Aisle ceiling", (4.5, 24, 0.22), (x, 0, 9.3), architecture, palette["plaster"])

    # Side walls stop below the clerestories, leaving genuine window apertures.
    for side in (-1, 1):
        x = side * 12
        box("Tiled perimeter wall", (0.40, 24, 7.5), (x, 0, 3.75), architecture, palette["ivory"])
        box("Celadon wall dado", (0.45, 24, 1.32), (x - side * 0.03, 0, 0.66), architecture, palette["celadon"])
        box("Dado border", (0.47, 24, 0.09), (x - side * 0.04, 0, 1.35), architecture, palette["deep_tile"], 0.008)
        box("Clerestory lintel", (0.44, 24, 0.30), (x, 0, 9.12), architecture, palette["stone"])
        for y in (-12, -6, 0, 6, 12):
            box("Clerestory mullion", (0.42, 0.24, 1.52), (x, y, 8.26), architecture, palette["stone"])
        for y in (-9, -3, 3, 9):
            box("Frosted clerestory", (0.035, 5.72, 1.42), (x, y, 8.25), architecture, palette["window"], 0)
            box("Clerestory sill", (0.62, 5.86, 0.14), (x - side * 0.08, y, 7.53), architecture, palette["stone"])
            area_light("Clerestory daylight", (x - side * 0.27, y, 8.20), (0, y + 1, 2),
                       520, "dbeade", 5.45, lighting, 1.24)
        for y in (-7.0, 0, 7.0):
            facing = math.pi / 2 if side < 0 else -math.pi / 2
            place(kit["lamp"], "Wall bulkhead", props, (x - side * 0.27, y, 2.55), facing)
            area_light("Warm bulkhead pool", (x - side * 0.46, y, 2.55),
                       (x - side * 3, y, 1.9), 55, "ffcf8f", 0.45, lighting)
            place(kit["bench"], "Aisle bench", props, (side * 10.7, y + 1.05, 0), facing)
            place(kit["drain"], "Aisle floor drain", props, (side * 9.2, y - 1.8, 0))
    place(kit["towel"], "Forgotten towel", props, (-10.7, 1.05, 0), math.pi / 2)
    place(kit["towel"], "Second folded-over towel", props, (10.7, -5.95, 0), -math.pi / 2)

    for y in (-12, 12):
        for x in (-7.5, 7.5):
            box("End wall", (9, 0.46, 9.3), (x, y, 4.65), architecture, palette["ivory"])
            box("End-wall dado", (9, 0.50, 1.32), (x, y, 0.66), architecture, palette["celadon"])
        wall = spandrel("Portal wall above opening", 3, 5, 9.3, 0.46, architecture, palette["ivory"])
        wall.location.y = y
        place(kit["gateway"], "Hall entrance" if y < 0 else "Quiet passage", architecture,
              (0, y - math.copysign(0.28, y), 0))
        # Close the curved gable above the portal without capping the vaulted ceiling.
        vertices, faces = [], []
        for i in range(65):
            x = -7.5 + 15 * i / 64
            top = 9.3 + 1.9 * math.sqrt(max(0, 1 - (x / 7.5) ** 2))
            vertices.extend([(x, y, 9.3), (x, y, top)])
        for i in range(64):
            faces.append((2 * i, 2 * i + 2, 2 * i + 3, 2 * i + 1))
        gable = mesh_object("Vault end infill", vertices, faces, architecture, palette["plaster"])
        solid = gable.modifiers.new("Gable thickness", "SOLIDIFY")
        solid.thickness = 0.22
    lettering("S T I L L W A T E R", (0, 11.30, 8.65), 0.30, props, palette["lettering"])
    lettering("B A T H   0 4", (7.55, 11.70, 3.12), 0.28, props, palette["lettering"])
    lettering("0 . 6 m", (5.4, 11.70, 1.85), 0.20, props, palette["lettering"])
    box("Passage floor", (6, 6, 0.24), (0, 15, -0.12), architecture, palette["floor"])
    for x in (-3.2, 3.2):
        box("Passage side", (0.35, 6, 8.4), (x, 15, 4.2), architecture, palette["celadon"])
    box("Passage ceiling", (6.7, 6, 0.22), (0, 15, 8.4), architecture, palette["plaster"])
    box("Passage far wall", (6.7, 0.25, 8.4), (0, 18, 4.2), architecture, palette["celadon"])
    place(kit["lamp"], "Distant bulkhead", props, (0, 17.82, 2.6))
    area_light("Distant amber light", (0, 17.58, 2.6), (0, 13, 1.5), 90, "ffd49a", 0.6, lighting)
    area_light("Soft pool bounce", (-1, -1, 10.4), (0, 0, 0), 1250, "e3ecdd", 7.0, lighting, 12.0)
    return architecture, lighting


def create_scene():
    """Add independent data only; Blender automatically suffixes duplicate names."""
    scene = bpy.data.scenes.new(SCENE_BASENAME)
    scene["stillwater_authoring"] = True
    scene["authoring_version"] = 1
    scene["scale_notes"] = "Meters. Hall 24 × 24; deck Z=0; arch clear span 6; clear crown 8."
    scene.unit_settings.system = "METRIC"
    scene.unit_settings.scale_length = 1.0
    hero = collection("Hero bathhouse", scene.collection)
    library = collection("Modular asset library (hidden)", scene.collection)
    scene["hero_collection"] = hero.name
    palette = make_materials()
    kit = build_kit(library, palette)
    build_room(hero, kit, palette)
    library.hide_render = True
    library.hide_viewport = True
    # Excluding only this scene's library keeps the original modules out of camera/export.
    scene.view_layers[0].layer_collection.children[library.name].exclude = True
    world = bpy.data.worlds.new("SW | Soft green daylight")
    world.use_nodes = True
    world.node_tree.nodes["Background"].inputs["Color"].default_value = linear_color("b4c7b9")
    world.node_tree.nodes["Background"].inputs["Strength"].default_value = 0.25
    scene.world = world
    camera_data = bpy.data.cameras.new("SW | Arrival camera")
    camera = bpy.data.objects.new("SW | Arrival camera", camera_data)
    hero.objects.link(camera)
    camera.location = (8.8, -10.3, 2.65)
    camera.rotation_euler = (Vector((-1.7, 4.2, 3.5)) - camera.location).to_track_quat("-Z", "Y").to_euler()
    camera_data.lens = 23
    camera_data.sensor_width = 36
    camera_data.shift_y = 0.07
    camera_data.clip_start = 0.05
    camera_data.clip_end = 200
    scene.camera = camera
    scene.render.resolution_x = 1536
    scene.render.resolution_y = 1152
    scene.render.resolution_percentage = 100
    if USE_CPU_CYCLES:
        scene.cycles.device = "CPU"
        scene.cycles.samples = 96
        scene.cycles.use_denoising = True
        scene.cycles.use_adaptive_sampling = True
        scene.cycles.max_bounces = 8
        scene.cycles.transmission_bounces = 6
        scene.render.engine = "CYCLES"
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.exposure = 0.35
    scene.view_settings.gamma = 1.0
    mesh_objects = [obj for obj in hero.all_objects if obj.type == "MESH"]
    triangles = sum(sum(len(face.vertices) - 2 for face in obj.data.polygons) for obj in mesh_objects)
    scene["mesh_objects_before_export"] = len(mesh_objects)
    scene["triangles_before_modifiers"] = triangles
    scene["material_bake_notes"] = "Procedural UV materials need texture baking before final glTF production export."
    if bpy.context.window:
        bpy.context.window.scene = scene
    print("Stillwater created:", scene.name)
    print("Hero meshes:", len(mesh_objects), "| triangles before modifiers:", triangles)
    print("Scene and modular kit are ready for inspection. No files saved, exported or rendered.")
    return scene


def export_scene_glb(filepath=None):
    """Explicit geometry-preview export of the active Stillwater hero; refuses overwrite.

    The library and Blender area lights are omitted. Bake procedural materials
    before a final game asset export. Nothing invokes this function automatically.
    """
    scene = bpy.context.scene
    if not scene.get("stillwater_authoring"):
        raise ValueError("Activate the generated Stillwater scene before exporting.")
    path = Path(filepath).expanduser() if filepath else EXPORT_DIRECTORY / "stillwater-preview.glb"
    path = path.resolve()
    if path.suffix.lower() != ".glb":
        raise ValueError("Choose a .glb file path.")
    if path.exists():
        raise FileExistsError("Preview already exists; choose a new filename: " + str(path))
    path.parent.mkdir(parents=True, exist_ok=True)
    result = bpy.ops.export_scene.gltf(
        filepath=str(path), export_format="GLB", use_active_scene=True,
        collection=scene["hero_collection"], export_apply=True,
        export_animations=False, export_cameras=False, export_lights=False,
        export_extras=True, export_yup=True, check_existing=True,
    )
    if "FINISHED" not in result:
        raise RuntimeError("Blender did not finish exporting: " + str(result))
    print("Geometry preview exported to", path)
    print("Procedural shaders require baking; inspect this export before using it in a game.")
    return path


if __name__ == "__main__":
    create_scene()
