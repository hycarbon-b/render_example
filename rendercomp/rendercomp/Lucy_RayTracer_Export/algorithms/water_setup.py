import bpy, math
s=bpy.context.scene
w=s.objects['Water']
mod=w.modifiers[0]
t=bpy.data.node_groups.new('Optical pool | periodic gradient-noise heights','GeometryNodeTree')
def socket(name,typ,default=None,lo=None,hi=None,io='INPUT'):
    a=t.interface.new_socket(name=name,in_out=io,socket_type=typ)
    if default is not None:
        a.default_value=default
        a.min_value=lo
        a.max_value=hi
    return a
socket('Geometry','NodeSocketGeometry')
socket('Geometry','NodeSocketGeometry',io='OUTPUT')
for name,v,lo,hi in [('Wave Amplitude',.020,0.,.035),('Wave Frequency',3.6,.2,18.),('Lacunarity',2.05,1.,4.),('Persistence',.36,0.,.7),('Animation Speed',1.,0.,3.),('Seed',2.74,0.,100.),('Boundary Falloff',.16,.02,.5)]:
    socket(name,'NodeSocketFloat',v,lo,hi)
socket('Number of Octaves','NodeSocketInt',3,1,5)
def n(kind,label=''):
    a=t.nodes.new(kind);a.label=label;return a
def link(x,i):
    if isinstance(x,bpy.types.NodeSocket):t.links.new(x,i)
    else:i.default_value=x
def calc(op,a,b=0):
    q=n('ShaderNodeMath');q.operation=op;link(a,q.inputs[0]);link(b,q.inputs[1]);return q.outputs[0]
g=n('NodeGroupInput').outputs
p=n('GeometryNodeInputPosition').outputs[0];sep=n('ShaderNodeSeparateXYZ');link(p,sep.inputs[0]);x,y,z=sep.outputs
phase=calc('MULTIPLY',calc('SUBTRACT',n('GeometryNodeInputSceneTime').outputs['Frame'],1),2*math.pi/480)
phase=calc('MULTIPLY',phase,g['Animation Speed'])
v=n('ShaderNodeCombineXYZ'); link(x,v.inputs[0]);link(y,v.inputs[1]);link(calc('ADD',g['Seed'],calc('MULTIPLY',.29,calc('COSINE',phase))),v.inputs[2])
h=0;freq=g['Wave Frequency'];amp=g['Wave Amplitude']
for i in range(5):
    no=n('ShaderNodeTexNoise','Gradient noise octave %s'%(i+1));no.noise_dimensions='4D';no.inputs['Detail'].default_value=0;link(v.outputs[0],no.inputs['Vector']);link(freq,no.inputs['Scale']);link(calc('MULTIPLY',.29,calc('SINE',phase)),no.inputs['W'])
    h=calc('ADD',h,calc('MULTIPLY',calc('MULTIPLY',amp,calc('SUBTRACT',no.outputs['Fac'],.5)),calc('GREATER_THAN',g['Number of Octaves'],i)))
    amp=calc('MULTIPLY',amp,g['Persistence']);freq=calc('MULTIPLY',freq,g['Lacunarity'])
dist=calc('SUBTRACT',1,calc('MAXIMUM',calc('ABSOLUTE',x),calc('ABSOLUTE',y)))
mask=n('ShaderNodeMapRange','Fixed rim');mask.interpolation_type='SMOOTHSTEP';link(dist,mask.inputs[0]);link(g['Boundary Falloff'],mask.inputs[2])
offset=n('ShaderNodeCombineXYZ');link(calc('MULTIPLY',calc('MULTIPLY',h,mask.outputs[0]),calc('GREATER_THAN',z,.02)),offset.inputs[2])
sp=n('GeometryNodeSetPosition');link(g['Geometry'],sp.inputs[0]);link(offset.outputs[0],sp.inputs['Offset']);link(sp.outputs[0],n('NodeGroupOutput').inputs[0]);mod.node_group=t
levels={};rows={}
def level(n):
    if n not in levels:levels[n]=max([level(l.from_node)+1 for i in n.inputs for l in i.links]+[0])
    return levels[n]
for nd in t.nodes:
    c=level(nd);nd.location=(c*205,-rows.get(c,0));rows[c]=rows.get(c,0)+ (440 if nd.type in ['TEX_NOISE','GROUP_INPUT'] else 210)
