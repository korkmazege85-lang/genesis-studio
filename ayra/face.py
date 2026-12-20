from atelier import *

# z, half-width, frontal tangent, occiput
profile=[(146,.04,-5.85,-5.76),(146.35,1.52,-6.84,-3.43),
(147,2.93,-7.25,-1.05),(148,4.58,-7.52,1.15),(149.5,6.27,-7.84,4.3),
(151,7.52,-7.98,6.8),(152.6,8.57,-8.27,8.52),(154.7,9.08,-8.5,9.93),
(156,9.25,-8.56,10.48),(158.4,9.43,-8.67,10.82),(161,9.55,-8.55,10.68),
(164,9.19,-7.72,9.94),(166,8.51,-6.78,9.06),(168,7.13,-5.3,7.72),
(169.7,5.13,-3.5,5.67),(170.65,2.81,-1.62,3.84),(171,.03,1.06,1.12)]
def prof(z):
    for i in range(len(profile)-1):
        a,b=profile[i],profile[i+1]
        if z<=b[0]:break
    # Reparametrize cardinal tangents by vertical interval
    t=sat((z-a[0])/(b[0]-a[0]));p=profile[max(i-1,0)];q=profile[min(i+2,len(profile)-1)]
    vals=[]
    for k in range(1,4):
        ma=(b[k]-p[k])/(b[0]-p[0])*(b[0]-a[0])
        mb=(q[k]-a[k])/(q[0]-a[0])*(b[0]-a[0])
        vals.append(a[k]*(1-t*t*(3-2*t))+b[k]*t*t*(3-2*t)+t*(1-t)*(ma*(1-t)-mb*t))
    return vals
def G(v,a):return exp(-(v/a)**2)
def details(x,z):
    return (-.57*G(x,1.03)*G(z-154,2.4)-1.19*G(x,.91)*G(z-152.25,.8)
             -.28*G(x,1.18)*G(z-151.8,.34)-.39*G(x,1.94)*G(z-150.03,1.04)
             -.11*G(x,1.57)*G(z-149.7,.23)-.23*G(x-4.54,2.53)*G(z-153.4,1.79)
             +.19*G(x-4.65,2.89)*G(z-156.2,1.5))
def fy(x,z):
    w,f,b=prof(z)
    u=min(.999999,abs(x)/w)
    return f+(.5*(b-f))*(1-(1-u**2.62)**.5)+details(abs(x),z)
def head(u,v):
    z=146+25*v
    w,f,b=prof(z);t=tau*u
    x=w*sin(t)
    y=fy(x,z) if cos(t)>=0 else (b+f)/2-(b-f)*.5*cos(t)
    a=abs(x)
    c=rgb('FFCDB6')
    if cos(t)>0:
        c=mix(c,rgb('FF8183'),.56*G(z-153.62,1.19)*G(a-5.43,2.53)+.47*G(a,.91)*G(z-152.3,.82))
        c=mix(c,rgb('BA525F'),.37*G(z-157.6,1.04)*G(a-4.53,2.67))
        c=mix(c,rgb('EE7377'),.55*G(z-149.87,.35)*G(x,1.2))
        c=mix(c,rgb('BE6666'),.45*G(z-151.58,.22)*G(x,.57))
        c=mix(c,rgb('B6666C'),.28*sat((z-159)/4)+.1*sat((a-5)/2.8))
    return (x,y,z),c

def base():
    o=grid('Porcelain • Face',head,200,160,'Porcelain',True)
    import bmesh
    bm=bmesh.new();bm.from_mesh(o.data)
    bmesh.ops.holes_fill(bm,edges=[e for e in bm.edges if e.is_boundary],sides=0)
    bm.to_mesh(o.data);bm.free()
    def neck(t,v):
        z,w,y,d=cat([(136,5.8,1.05,5.45),(139.5,4.9,1,4.6),(144,4,1.3,4.12),(147,3.8,1.4,4.15),(151.6,4.4,.93,4.8)],v)
        return (w*sin(t*tau),y-d*cos(t*tau),z),mix(rgb('F6B39E'),rgb('BD6770'),.65*G(z-146,2.2))
    grid('Neck',neck,64,28,'Porcelain',True)
    for s in [-1,1]:
        ball('Ear',(s*9.03,-.28,154.03),(1.4,1.15,2.42),'skin')
        ball('Concha',(s*9.37,-1.18,154.08),(.84,.24,1.61),'lid')
        silk('Helix',[(s*9.4,-1.31,152.55,.5),(s*10.17,-1.27,154.14,.96),(s*9.97,-1.12,155.76,1),(s*8.97,-1.05,155.83,.3)],.26,'skin')
        silk('Helix inset',[(s*9.25,-1.41,153.25,.26),(s*9.18,-1.49,154.45,1),(s*9.77,-1.41,155.12,.3)],.18,'skin')
def rim(t):
    t=sat(t)
    center=155.46+.85*t
    return center+1.77*(sin(pi*t)**.68)*(.79+.42*t), center-1.32*(sin(pi*t)**.62)*(.76+.49*t)
def coord(u,v):
    high,lo=rim(.0001+.9998*u)
    return 1.38+u*6.13,lo+(high-lo)*v
def depth(x,z):
    return fy(x,z)-.054-.43*G(x-4.52,2.52)*G(z-156.05,1.92)
def irisc(x,z,s,v):
    dx=(x-4.25)/1.66
    dz=(z-156.34)/1.95
    r=sqrt(dx*dx+dz*dz)
    a=atan2(dz,dx)
    # screen-fixed catchlights
    if r>1:
        return mix(rgb('FFF4E9'),rgb('BC98AE'),.72*G(v-1,.18)+.14*G(r-1.06,.17))
    rays=.085*sin(74*a+3*r)+.09*sin(27*a-12*r)+.05*cos(131*a)
    c=mix(rgb('13234A'),rgb('089BAA'),.46-1.08*dz+rays)
    c=mix(c,rgb('68FFD1'),G(dz+.67,.24)*(.48+rays))
    c=mix(c,rgb('130F36'),.78*sat((dz+.02)*1.65))
    c=mix(c,rgb('82FFD9'),G(r-.51,.028)*.85)
    c=mix(c,rgb('100E2E'),sat((r-.835)*9))
    c=mix(c,rgb('0B102B'),sat((.53-sqrt((dx*1.23)**2+dz*dz))*26))
    c=mix(c,rgb('86FDFB'),.85*G((dx-.4*s),.23)*G((dz+.49),.11))
    c=mix(c,rgb('FFFFFF'),G(dx+.31*s,.45)*G(dz-.28,.25)*.28)
    return c
def eye(s):
    def eyeform(u,v):
        x,z=coord(u,v)
        return (s*x,depth(x,z),z),irisc(x,z,s,v)
    grid('Sea glass • Iris',eyeform,172,76,'Cosmos',flip=s<0)
    def draw(name,pts,r,m,offset=.073):
        def flat(t):
            x,z,w=cat(pts,t)
            return (s*x,depth(x,z)-offset,z,w)
        silk(name,[flat(i/28) for i in range(29)],r,m,66)
    up=[];lo=[];fold=[]
    for i in range(29):
        t=i/28
        high,low=rim(t)
        x=1.38+6.13*t
        up.append((x,high+.078,.09+.87*sin(pi*t*.73)**.65+.22*t))
        lo.append((x,low,.04+.5*t+.2*sin(pi*t)))
        fold.append((x,high+.64,.03+.8*sin(pi*t)))
    draw('Upper lid',up,.205,'kohl')
    draw('Lower lid',lo,.09,'brow')
    def sweep(u,v):
        x,z,w=cat([(1.37,155.47,.017),(2.23,156.75,.086),(3.47,157.43,.2),(5.1,157.79,.33),(6.37,157.53,.42),(7.27,157.04,.41),(8.14,157.37,.005)],u)
        z+=(v-.5)*w
        return s*x,depth(x,z)-.155,z
    grid('Ink • sweep',sweep,50,4,'kohl',flip=s<0)
    draw('Outer lash',[(6.0,157.5,.34),(6.91,157.15,1.1),(7.46,156.98,.89),(8.14,157.43,.02)],.24,'kohl',.147)
    draw('Lash wing',[(7.04,156.87,.8),(7.39,156.53,.82),(7.94,156.85,.01)],.18,'kohl',.13)
    draw('Lash',[(6.65,157.34,.86),(7.2,157.51,.5),(7.44,157.96,.015)],.13,'kohl')
    draw('Outer liner',[(6.18,155.00,.08),(7.1,155.69,.74),(7.47,156.56,1.35)],.125,'kohl')
    draw('Lid crease',fold[3:-2],.055,'lid',.013)
    for i in range(2):
        x=6.4+.36*i; z=rim((x-1.38)/6.13)[1]
        draw('Lash fine',[(x,z,.8),(x+.13,z-.17,.65),(x+.24,z-.26,.02)],.066,'brow')
    # catchlights, porcelain freckles
    for dx,dz,r,col in [(-.555,.57,.269,'gleam'),(-.091,.812,.083,'gleam'),(.72,-.72,.123,'gleam'),(-.61,-.85,.059,'mint')]:
        x=4.32+dx*s;z=156.24+dz
        ball('Eye • shine',(s*x,depth(x,z)-.09,z),(r,.085,r*.96),col,24)
    star('Star • iris',s*4.32,depth(4.32,156.19)-.105,156.19,.123,.25,'mint')
    def brows(u,v):
        x,z,h=cat([(1.83,158.89,.025),(2.54,159.11,.27),(4.8,159.58,.35),(6.3,159.55,.19),(7.52,159.04,.012)],u)
        z+=h*(v-.5)
        return x*s,fy(x,z)-.082,z
    grid('Brow • arch',brows,48,4,'brow',flip=s<0)
    for i in range(3):
        x=5.36+.42*i
        z=153.75+.067*i
        silk('Rose',[(s*(x+.23),fy(x+.23,z+.23)-.025,z+.23,.07),(s*x,fy(x,z)-.03,z,.7),(s*(x-.1),fy(x-.1,z-.21)-.02,z-.21,.04)],.047,'lip',12)
def expression():
    for s in [-1,1]:eye(s)
    def accent(points,r,m):
        pts=[cat(points,i/48) for i in range(49)]
        line('Expression',[(x,fy(x,z)-.033,z) for x,z,w in pts],r,m,widths=[w for x,z,w in pts])
    accent([(-1.5,150.23,.04),(-1.13,150.08,.83),(-.5,150.02,.69),(0,150,.65),(.65,150.03,.76),(1.16,150.16,.82),(1.55,150.35,.04)],.061,'mouth')
    accent([(-.67,149.6,.02),(-.18,149.52,.83),(.35,149.56,.19)],.064,'gleam')
    accent([(-.45,151.9,.05),(-.17,151.72,.73),(.2,151.75,.07)],.051,'lid')
    accent([(-.22,152.32,.02),(-.03,152.41,.98),(.1,152.38,.03)],.063,'gleam')
    x=6.25;z=153.89
    ball('Beauty mark',(x,fy(x,z)-.042,z),(.093,.072,.09),'brow',16)
