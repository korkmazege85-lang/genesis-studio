import bpy, math
from math import sin,cos,pi,tau,sqrt,exp,atan2
from mathutils import Vector
def rgb(hex):
    return tuple(((int(hex[i:i+2],16)/255+.055)/1.055)**2.4 for i in (0,2,4))
def sat(t):return min(1,max(0,t))
def mix(a,b,t):return tuple(x+(y-x)*sat(t) for x,y in zip(a,b))
M={}
def mat(name,color,glow=.1,metal=0,rough=.46,attr=False):
    a=bpy.data.materials.new(name)
    M[name]=a
    a.use_nodes=True
    bs=a.node_tree.nodes.get('Principled BSDF')
    a.diffuse_color=(*rgb(color),1)
    a.metallic=metal
    a.roughness=rough
    bs.inputs['Base Color'].default_value=a.diffuse_color
    bs.inputs['Metallic'].default_value=metal
    bs.inputs['Roughness'].default_value=rough
    bs.inputs['Specular IOR Level'].default_value=.25 if metal<.4 else .6
    bs.inputs['Emission Color'].default_value=a.diffuse_color
    bs.inputs['Emission Strength'].default_value=glow
    if attr:
        n=a.node_tree.nodes.new('ShaderNodeAttribute')
        n.attribute_name='Tint'
        n.location=(-340,120)
        for k in ('Base Color','Emission Color'):
            a.node_tree.links.new(n.outputs['Color'],bs.inputs[k])
    return a

def palette():
    for k,c,g,m,r in [
      ('ink','101129',.13,.1,.38),('night','222442',.14,.15,.4),('slate','39456A',.12,.2,.38),
      ('violet','5B41BC',.16,.18,.4),('lilac','B7BEFF',.15,.17,.34),('pearl','E6EDF9',.15,.14,.33),
      ('gold','FFBC55',.16,.67,.27),('brass','AE5D2B',.13,.63,.34),('mint','38FFE2',1.5,.17,.21),
      ('teal','117A86',.22,.34,.28),('coral','FD424F',.24,.11,.37),('wine','921F46',.14,.15,.38),
      ('skin','FFCFB3',.44,0,.64),('glove','161429',.15,.06,.5),
      ('kohl','1B0F28',.2,0,.78),('brow','38203C',.2,0,.68),('mouth','893849',.34,0,.77),
      ('lid','D08477',.32,0,.55),('lip','F68783',.37,0,.5),('gleam','FFF5D5',1.3,0,.4),
      ('silk','35316F',.17,.15,.4),('shade','13112C',.12,0,.6),('flare','9094FA',.35,.15,.36)]:
        mat(k,c,g,m,r)
    mat('Porcelain','FFCCB3',.47,0,.74,True)
    mat('Cosmos','57EEE3',.55,0,.5,True)
    mat('Indigo','483D8A',.19,.12,.45,True)
    mat('Aurora','807FFF',.32,.08,.48,True)
def smooth(obj):
    for f in obj.data.polygons:f.use_smooth=True
    return obj
def mesh(name,v,f,m,c=None,s=True):
    data=bpy.data.meshes.new(name)
    data.from_pydata(v,[],f)
    data.update()
    ob=bpy.data.objects.new(name,data)
    bpy.context.collection.objects.link(ob)
    data.materials.append(M[m] if isinstance(m,str) else m)
    if c is not None:
        tint=data.color_attributes.new('Tint','FLOAT_COLOR','POINT')
        tint.data.foreach_set('color',[x for co in c for x in (*co,1.)])
    return smooth(ob) if s else ob
def grid(name,fn,n,l,m,periodic=False,flip=False):
    v=[];c=[];f=[]
    w=n if periodic else n+1
    for i in range(l+1):
        for j in range(w):
            r=fn(j/n,i/l)
            if len(r)==2:v.append(r[0]);c.append(r[1])
            else:v.append(r)
            if i<l and j<n:
                a=i*w+j;b=i*w+(j+1)%w
                f.append((a,a+w,b+w,b) if flip else (a,b,b+w,a+w))
    return mesh(name,v,f,m,c or None)
def ball(name,p,scale,m,seg=32):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=seg,ring_count=max(12,seg//2),location=p)
    ob=bpy.context.object
    ob.name=name
    ob.scale=scale
    ob.data.materials.append(M[m])
    return smooth(ob)
def line(name,pts,r,m,cyclic=False,widths=None):
    curve=bpy.data.curves.new(name,'CURVE')
    curve.dimensions='3D'
    curve.bevel_depth=r;curve.bevel_resolution=2;curve.resolution_u=2;curve.use_fill_caps=True
    spline=curve.splines.new('POLY')
    spline.points.add(len(pts)-1)
    for i,p in enumerate(pts):
        spline.points[i].co=(*p,1)
        if widths is not None:spline.points[i].radius=max(.012,widths[i])
    spline.use_cyclic_u=cyclic
    curve.materials.append(M[m])
    ob=bpy.data.objects.new(name,curve)
    bpy.context.collection.objects.link(ob)
    return ob
def cat(points,t):
    t=sat(t)*(len(points)-1);i=min(int(t),len(points)-2);t-=i
    a,b,c,d=[points[min(len(points)-1,max(0,i+k))] for k in (-1,0,1,2)]
    return tuple(y+.5*t*(z-x+t*(2*x-5*y+4*z-w+t*(-x+3*y-3*z+w))) for x,y,z,w in zip(a,b,c,d))
def silk(name,pts,r,m,n=36):
    samples=[cat(pts,i/n) for i in range(n+1)]
    return line(name,[p[:3] for p in samples],r,m,widths=[p[3] for p in samples] if len(samples[0])==4 else None)
def diamond(name,x,y,z,w,h,d,m):
    v=[(x-w,y,z),(x,y,z+h),(x+w,y,z),(x,y,z-h),(x,y-d,z),(x,y+d,z)]
    return mesh(name,v,[(j,(j+1)%4,5) for j in range(4)]+[((j+1)%4,j,4) for j in range(4)],m,s=False)
def ellipse(name,x,y,z,w,h,r,m):
    return line(name,[(x+w*cos(tau*i/80),y,z+h*sin(tau*i/80)) for i in range(80)],r,m,True)
def star(name,x,y,z,w,h,m,rot=0,inner=.32):
    v=[]
    for i in range(8):
        a=rot+i*pi/4;f=inner if i%2 else 1
        v.append((x+w*cos(a)*f,y,z+h*sin(a)*f))
    return mesh(name,v+[(x,y-.22*w,z),(x,y+.18*w,z)],[(i,(i+1)%8,8) for i in range(8)]+[((i+1)%8,i,9) for i in range(8)],m,s=False)

