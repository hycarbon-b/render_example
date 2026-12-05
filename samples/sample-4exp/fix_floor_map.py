"""Map the round floor's caustic across the whole disk.

The shared floor receiver still covers only x, y in [-3, 3]. The round
disk is centered at (2.131, -2.131) with radius 6.9051 m, so that square
cuts the pattern. This gives the round floor its own lookup and saves
sample-4exp.blend only.
"""

import bpy

CENTER = (2.13091626, -2.13091626)
RADIUS = 6.9051
SIDE = RADIUS * 2.0
ORIGIN = (CENTER[0] - RADIUS, CENTER[1] - RADIUS)


def wire(group):
    image = next(node for node in group.nodes if node.type == "TEX_IMAGE")
    for link in list(image.inputs["Vector"].links):
        group.links.remove(link)
    geometry = group.nodes.new("ShaderNodeNewGeometry")
    separate = group.nodes.new("ShaderNodeSeparateXYZ")
    group.links.new(geometry.outputs["Position"], separate.inputs["Vector"])

    def axis(component, origin):
        shifted = group.nodes.new("ShaderNodeMath")
        shifted.operation = "SUBTRACT"
        shifted.inputs[1].default_value = origin
        group.links.new(separate.outputs[component], shifted.inputs[0])
        unit = group.nodes.new("ShaderNodeMath")
        unit.operation = "DIVIDE"
        unit.inputs[1].default_value = SIDE
        group.links.new(shifted.outputs["Value"], unit.inputs[0])
        return unit

    xunit = axis("X", ORIGIN[0])
    yunit = axis("Y", ORIGIN[1])
    column = group.nodes.new("ShaderNodeMath")
    column.operation = "MULTIPLY"
    column.inputs[1].default_value = 255.0
    group.links.new(xunit.outputs["Value"], column.inputs[0])
    xcoord = group.nodes.new("ShaderNodeMath")
    xcoord.operation = "DIVIDE"
    xcoord.inputs[1].default_value = 768.0
    group.links.new(column.outputs["Value"], xcoord.inputs[0])
    row = group.nodes.new("ShaderNodeMath")
    row.operation = "MULTIPLY"
    row.inputs[1].default_value = 256.0 / 616.0
    group.links.new(yunit.outputs["Value"], row.inputs[0])
    combine = group.nodes.new("ShaderNodeCombineXYZ")
    group.links.new(xcoord.outputs["Value"], combine.inputs["X"])
    group.links.new(row.outputs["Value"], combine.inputs["Y"])
    group.links.new(combine.outputs["Vector"], image.inputs["Vector"])


def main():
    if not bpy.data.filepath.endswith("sample-4exp.blend"):
        raise RuntimeError(bpy.data.filepath)
    source = bpy.data.materials["ARCH | Satin Polished Concrete.001"]
    material = bpy.data.materials.get("ARCH | Round floor")
    if material is None:
        material = source.copy()
        material.name = "ARCH | Round floor"
    group = bpy.data.node_groups.get("Photon receiver | round floor")
    if group is None:
        group = bpy.data.node_groups["Photon receiver | floor"].copy()
        group.name = "Photon receiver | round floor"
    for node in material.node_tree.nodes:
        if node.type == "GROUP" and node.node_tree and "Photon" in node.node_tree.name:
            node.node_tree = group
    wire(group)
    floor = bpy.data.objects["Round floor"]
    floor.data.materials[0] = material
    print("FLOOR_MAP", material.name, group.name, "origin", tuple(round(v, 5) for v in ORIGIN), "side", SIDE, flush=True)
    bpy.ops.wm.save_mainfile()
    print("SAVED", flush=True)


if __name__ == "__main__":
    main()
