"""Install receiver lookups while keeping original diffuse color and BSDF graphs."""
import bpy
from pathlib import Path
s=bpy.context.scene
engine=bpy.app.driver_namespace['optical_cache_engine']
root=Path(s['optical_study_dir'])
im=bpy.data.images.load(str(root/'cache/irradiance_0240.exr'));im.colorspace_settings.name='Non-Color'
im.name='Optical irradiance | animated atlas'
def install(obj,k):
    mat=obj.active_material
    mat=mat.copy();obj.material_slots[0].material=mat
    tree=mat.node_tree;bs=next(n for n in tree.nodes if n.type=='GROUP');old=bs.node_tree
    if 'Diffuse reflectance' not in bs.outputs:
        old.interface.new_socket(name='Diffuse reflectance',in_out='OUTPUT',socket_type='NodeSocketColor')
        albedo=next(n for n in old.nodes if n.type=='BSDF_PRINCIPLED').inputs['Base Color'].links[0].from_socket
        old.links.new(albedo,next(n for n in old.nodes if n.type=='GROUP_OUTPUT').inputs['Diffuse reflectance'])
    t=bpy.data.node_groups.new('Photon receiver | '+obj.name,'ShaderNodeTree')
    t.interface.new_socket(name='Irradiance / pi',in_out='OUTPUT',socket_type='NodeSocketColor')
    def put(x,i):
        if isinstance(x,bpy.types.NodeSocket):t.links.new(x,i)
        else:i.default_value=x
    def op(code,a,b=0):
        n=t.nodes.new('ShaderNodeMath');n.operation=code;put(a,n.inputs[0]);put(b,n.inputs[1]);return n.outputs[0]
    def sample(u,v):
        c=t.nodes.new('ShaderNodeCombineXYZ');put(op('DIVIDE',u,768),c.inputs[0]);put(op('DIVIDE',v,616),c.inputs[1])
        n=t.nodes.new('ShaderNodeTexImage');n.image=im;n.interpolation='Linear';n.extension='CLIP';put(c.outputs[0],n.inputs[0]);return n.outputs[0]
    p=t.nodes.new('ShaderNodeNewGeometry').outputs['Position'];sp=t.nodes.new('ShaderNodeSeparateXYZ');put(p,sp.inputs[0]);x,y,z=sp.outputs
    if k<3:
        u=op('MULTIPLY',op('ADD',y if k==1 else x,3),256/6)
        v=op('MULTIPLY',op('ADD',y,3),256/6) if k==0 else op('MULTIPLY',z,64)
        data=sample(op('ADD',u,k*256),v)
    else:
        xx,yy,zz=[op('MULTIPLY',op('SUBTRACT',v,float(lo)),count/float(hi-lo)) for v,lo,hi,count in zip([x,y,z],engine.lo,engine.hi,[40,40,72])]
        zz=op('SUBTRACT',zz,.5);layer=op('FLOOR',zz)
        def slab(i):
            u=op('ADD',xx,op('MULTIPLY',op('MODULO',i,8),40));v=op('ADD',op('ADD',256,yy),op('MULTIPLY',op('FLOOR',op('DIVIDE',i,8)),40));return sample(u,v)
        mix=t.nodes.new('ShaderNodeMixRGB');put(op('FRACT',zz),mix.inputs[0]);put(slab(layer),mix.inputs[1]);put(slab(op('ADD',layer,1)),mix.inputs[2]);data=mix.outputs[0]
    put(data,t.nodes.new('NodeGroupOutput').inputs[0])
    cache=tree.nodes.new('ShaderNodeGroup');cache.node_tree=t;cache.label='First-hit photon density'
    mul=tree.nodes.new('ShaderNodeVectorMath');mul.operation='MULTIPLY';tree.links.new(bs.outputs['Diffuse reflectance'],mul.inputs[0]);tree.links.new(cache.outputs[0],mul.inputs[1])
    em=tree.nodes.new('ShaderNodeEmission');tree.links.new(mul.outputs[0],em.inputs['Color'])
    gain=tree.nodes.new('ShaderNodeMath');gain.operation='MULTIPLY';gain.name='Cached light weight';gain.inputs[0].default_value=1.
    lp=tree.nodes.new('ShaderNodeLightPath');gate=tree.nodes.new('ShaderNodeMath');gate.operation='MAXIMUM';tree.links.new(lp.outputs['Is Camera Ray'],gate.inputs[0]);tree.links.new(lp.outputs['Is Glossy Ray'],gate.inputs[1]);tree.links.new(gate.outputs[0],gain.inputs[1]);tree.links.new(gain.outputs[0],em.inputs[1])
    add=tree.nodes.new('ShaderNodeAddShader');tree.links.new(bs.outputs[0],add.inputs[0]);tree.links.new(em.outputs[0],add.inputs[1]);tree.links.new(add.outputs[0],next(n for n in tree.nodes if n.type=='OUTPUT_MATERIAL').inputs[0])
    for nt in [tree,t]:
        levels={};rows={}
        def depth(n):
            if n not in levels:levels[n]=max([depth(l.from_node)+1 for i in n.inputs for l in i.links]+[0])
            return levels[n]
        for n in nt.nodes:
            col=depth(n);n.location=(230*col,-rows.get(col,0));rows[col]=rows.get(col,0)+360
for i,k in enumerate(['floor','left','back',engine.lucy.name]):install(s.objects[k],i)
