"""Run inside Blender. Atlas values are diffuse incident irradiance divided by pi."""
import bpy, numpy as np, math, time, os
from mathutils.bvhtree import BVHTree
from mathutils import Vector
from pathlib import Path
DIR=Path(__file__).resolve().parent
CACHE=DIR/'cache'
CACHE.mkdir(exist_ok=True)
P=256
VX=40
VZ=72
AW=768
AH=616
def norm(a):return a/np.maximum(np.linalg.norm(a,axis=-1,keepdims=True),1e-12)
def coords(me):
    a=np.empty(len(me.vertices)*3,np.float32);me.vertices.foreach_get('co',a);return a.reshape(-1,3)
def filt(a):
    for axis in range(a.ndim):
        pad=[(0,0)]*a.ndim;pad[axis]=(1,1)
        b=np.pad(a,pad,mode='edge')
        a=(np.take(b,range(a.shape[axis]),axis=axis)+2*a+np.take(b,range(2,a.shape[axis]+2),axis=axis))/4
    return a
def scatter(x,weights,shape):
    # Continuous linear splat at voxel/pixel centres. Coordinate order matches array axes.
    x=np.clip(x,0,np.array(shape)-1.00001);i=x.astype(np.int32);f=x-i
    out=np.zeros(math.prod(shape))
    for offset in np.ndindex(*(2,)*len(shape)):
        key=(i+offset).T
        val=weights*np.prod(np.where(offset,f,1-f),axis=1)
        out+=np.bincount(np.ravel_multi_index(key,shape),weights=val,minlength=len(out))
    return out.reshape(shape)
class Tracer:
    def __init__(self):
        s=self.s=bpy.context.scene;dg=bpy.context.evaluated_depsgraph_get()
        self.lucy=o=next(o for o in s.objects if o.name.startswith('Lucy'));self.tree=BVHTree.FromObject(o,dg)
        self.mat=np.array(o.matrix_world);self.inv=np.linalg.inv(self.mat)
        vs=coords(o.data).astype(float)@self.mat[:3,:3].T+self.mat[:3,3]
        self.lo=vs.min(0)-.025;self.hi=vs.max(0)+.025
        o.data.calc_loop_triangles();tri=np.empty(len(o.data.loop_triangles)*3,np.int32);o.data.loop_triangles.foreach_get('vertices',tri)
        area=np.zeros((VZ,VX,VX))
        for chunk in np.array_split(tri.reshape(-1,3),32):
            a,b,c=vs[chunk].transpose(1,0,2);cent=(a+b+c)/3;weight=np.linalg.norm(np.cross(b-a,c-a),axis=1)/2
            area+=scatter(self.voxel(cent),weight,area.shape)
        self.area=filt(area)
        self.glass=coords(s.objects['glass'].data)[:113**2,2].reshape(113,113).astype(float)
    def voxel(self,pos):return (((pos-self.lo)/(self.hi-self.lo)*[VX,VX,VZ])-.5)[:,::-1]
    def surface(self,h,xy):
        # Bilinear height/gradient reconstruction of the evaluated regular mesh.
        q=np.clip((xy+1)*56,0,111.99999);i=q.astype(int);a,b=(q-i).T;x,y=i.T
        z00=h[y,x];z10=h[y,x+1];z01=h[y+1,x];z11=h[y+1,x+1]
        z=(1-b)*((1-a)*z00+a*z10)+b*((1-a)*z01+a*z11)
        # Continuously interpolate central-difference vertex gradients (smooth shading).
        gy,gx=np.gradient(h,1/56,1/56)
        def bil(grid):
            return (1-b)*((1-a)*grid[y,x]+a*grid[y,x+1])+b*((1-a)*grid[y+1,x]+a*grid[y+1,x+1])
        return z+4.016,norm(np.column_stack([-bil(gx),-bil(gy),np.ones(len(q))]))
    def bend(self,d,n,n1,n2):
        ci=np.clip(-np.sum(d*n,axis=1),0,1);eta=n1/n2;k=1-eta*eta*(1-ci*ci);ct=np.sqrt(np.maximum(k,0))
        rs=((n1*ci-n2*ct)/(n1*ci+n2*ct+1e-12))**2;rp=((n1*ct-n2*ci)/(n1*ct+n2*ci+1e-12))**2
        return norm(eta*d+(eta*ci-ct)[:,None]*n),np.where(k>0,1-(rs+rp)/2,0)
    def frame(self,fr,count=512):
        s=self.s;t0=time.perf_counter();s.frame_set(fr);dg=bpy.context.evaluated_depsgraph_get()
        h=coords(s.objects['Water'].evaluated_get(dg).data)[-113**2:,2].reshape(113,113)
        cache_seconds=0.;t1=time.perf_counter();sp=s.objects['Spot'];src=np.array(sp.matrix_world.translation)
        # Fixed stratified aperture sampling, common samples for all spectral bins and frames.
        rng=np.random.default_rng(514);y,x=np.indices((count,count));xy=np.stack([x,y],axis=-1).reshape(-1,2)
        xy=(xy+.5+(rng.random(xy.shape)-.5))*2/count-1
        z,n=self.surface(h,xy);start=np.column_stack([xy+[-2,2],z])
        d=norm(start-src);axis=np.array(sp.matrix_world.to_quaternion()@Vector((0,0,-1)))
        angle=np.arccos(np.clip(d@axis,-1,1));half=sp.data.spot_size*.5
        taper=np.clip((half-angle)/(half*sp.data.spot_blend+1e-8),0,1);taper=taper*taper*(3-2*taper)
        base=float(s.get('Optical spot watts',650))*taper*(-d[:,2])*4/count**2/(4*np.pi*np.sum((start-src)**2,axis=1))
        atlas=np.zeros((AH,AW,4),np.float32);atlas[:,:,3]=1
        for band,nw,ng,warm in [(1,1.333,1.505,.94),(0,1.331,1.488,1.),(2,1.338,1.538,.85)]:
            v,tr=self.bend(d,n,1,nw);q=start+v*((4.028-z)/v[:,2])[:,None]
            v,f=self.bend(v,np.array([[0,0,1]]),nw,ng);tr*=f
            surf=np.full(len(q),4.004)
            for _ in range(3):
                hit=q+v*((surf-q[:,2])/v[:,2])[:,None];surf,gn=self.surface(self.glass,hit[:,:2]-[-2,2])
            v,f=self.bend(v,gn,ng,1);tr*=f
            if band==1:green=v.copy()
            else:v=norm(green+float(s.get("Dispersion gain",1.0))*(v-green))
            # Inner reveal clearance. Reject side exits, frame hits, and TIR.
            rim=hit+v*((4.000-hit[:,2])/np.minimum(v[:,2],-1e-8))[:,None]
            ok=(tr>0)&(taper>0)&(v[:,2]<0)&(np.max(abs(rim[:,:2]-[-2,2]),axis=1)<.972)
            r=hit[ok];v=v[ok];flux=(base*tr*warm)[ok]
            with np.errstate(divide='ignore',invalid='ignore'):
                ts=np.stack([-r[:,2]/v[:,2],(-3-r[:,0])/v[:,0],(3-r[:,1])/v[:,1]],axis=1)
            ts[ts<=0]=np.inf;kind=ts.argmin(1);dist=ts.min(1);pos=r+v*dist[:,None]
            # Exact first triangle hit on Lucy; plane tests cover the three rectangular interior receivers.
            with np.errstate(divide='ignore'):
                b0=(self.lo-r)/v;b1=(self.hi-r)/v
            near=np.min([b0,b1],axis=0).max(1);far=np.max([b0,b1],axis=0).min(1)
            ids=np.flatnonzero((near<far)&(far>0)&(near<dist))
            ori=r[ids]@self.inv[:3,:3].T+self.inv[:3,3];dire=v[ids]@self.inv[:3,:3].T
            for j,ind in enumerate(ids):
                loc,_,_,_=self.tree.ray_cast(ori[j],dire[j])
                if loc is not None:
                    wp=self.mat[:3,:3]@loc+self.mat[:3,3]
                    if np.linalg.norm(wp-r[ind])<dist[ind]:kind[ind]=3;pos[ind]=wp
            splat_start=time.perf_counter()
            for k in range(4):
                mask=kind==k;pts=pos[mask];power=flux[mask]
                if k==3:
                    density=filt(scatter(self.voxel(pts),power,(VZ,VX,VX)))/np.maximum(self.area,.0005)/np.pi
                    for iz in range(VZ):
                        yy=P+iz//8*VX;xx=iz%8*VX;atlas[yy:yy+VX,xx:xx+VX,band]=density[iz]
                else:
                    uv=(pts[:,[0,1]]+3)/6 if k==0 else (pts[:,[1,2]]+[3,0])/[6,4] if k==1 else (pts[:,[0,2]]+[3,0])/[6,4]
                    valid=np.all((uv>=0)&(uv<=1),axis=1);den=filt(scatter(uv[valid,::-1]*P-.5,power[valid],(P,P)))*P**2/((36 if k==0 else 24)*np.pi)
                    if k>0:den=filt(filt(den))
                    atlas[:P,k*P:(k+1)*P,band]=den
            cache_seconds+=time.perf_counter()-splat_start
        t2=time.perf_counter();im=bpy.data.images.new('Transient photon atlas',AW,AH,float_buffer=True,alpha=False);im.colorspace_settings.name='Non-Color';im.pixels.foreach_set(atlas.ravel());im.file_format='OPEN_EXR';im.filepath_raw=str(CACHE/('irradiance_%04d.exr'%fr));settings=s.render.image_settings
        old=(settings.file_format,settings.color_depth,settings.color_mode)
        try:
            settings.file_format='OPEN_EXR';settings.color_depth='16';settings.color_mode='RGB';settings.exr_codec='ZIP'
            im.save_render(im.filepath_raw,scene=s)
        finally:
            settings.file_format=old[0];settings.color_depth=old[1];settings.color_mode=old[2];bpy.data.images.remove(im)

        return [round(t1-t0,4),round(t2-t1-cache_seconds,4),round(cache_seconds,4),round(time.perf_counter()-t2,4)]
