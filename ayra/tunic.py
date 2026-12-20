from atelier import *

def dress(name,keys,mat,side=0,corrugate=0,div=80,cap=True,pleat=None):
    # center, radius along x and y
    def xyz(a,t,extra=0):
        z,x,y,w,d=cat(keys,t)
        disp=extra
        if pleat:
            z,dr=pleat(a,t,z)
            disp+=dr
        return x*side+(w+disp)*sin(a),y-(d+disp)*cos(a),z
    n=(len(keys)-1)*5
    ob=grid(name,lambda u,v:xyz(u*tau,v),div,n,mat,True,keys[0][0]>keys[-1][0])
    if cap:
        import bmesh
        bm=bmesh.new();bm.from_mesh(ob.data)
        bmesh.ops.holes_fill(bm,edges=[e for e in bm.edges if e.is_boundary],sides=0)
        bm.to_mesh(ob.data);bm.free()
    return xyz
def rim(xyz,t,r,m):
    line('Bound seam',[xyz(i*tau/160,t,.039) for i in range(160)],r,m,True)
def trim(xyz,a,b,r,m):
    for side in [-1,1]:
        line('Piping',[xyz(side*(a+i/50*(b-a)),i/50,.05) for i in range(51)],r,m)
def at(xyz,a,t,m,r=.39):
    ball('Button',xyz(a,t,.14),(r,r*.64,r),m,16)
def stripe(xyz,f,g,m):
    grid('Inlay',lambda u,v:xyz(f(u,v),g(u,v),.092),48,10,m)
def belt(z1,z2,x1,x2,y1,y2,m,tilt):
    def b(a,t,extra=0):
        z=z1+(z2-z1)*t+sin(a)*tilt
        margin=(.28 if m=='coral' else .54 if m=='night' else .16)+extra
        x=11.85+max(0,105-z)*.548+margin
        y=8.3+max(0,105-z)*.421+margin
        return x*sin(a),.08-y*cos(a),z
    grid('Meridian silk',lambda u,v:b(u*tau,v),112,10,m,True)
    for t in [0,1]:rim(b,t,.115,'brass' if m=='night' else 'gold')
    return b
def sleeves(s):
    def arm(name,arr,m):
        return dress(name,arr,m,s,div=48)
    a=arm('Sleeve • gathered silk',[(138,16,.43,1,2.1),(135,17,.28,4.9,6.22),(128,19,.04,5.42,5.64),(122,20.4,.5,4.23,5.21),(114.2,22.05,1.6,3.57,4.78),(111.5,22.68,1.6,3.9,4.21),(110.5,22.9,1.5,3.96,4.11),(108.3,23,1.1,3.56,3.81),(103,24.35,.28,3.4,3.51),(90,27.4,-1.6,2.3,2.81)],'night')
    trim(a,.1,.7,.072,'violet')
    trim(a,2.59,2.34,.12,'slate')
    cap=arm('Epaulette',[(138.25,15.46,.31,2.93,4.57),(137.37,16.71,.39,4.49,6.74),(134,17.83,.36,6.18,7.45),(128.31,19.49,.11,6.21,6.75),(126,20.1,.14,6.17,6.67)],'pearl')
    rim(cap,1,.26,'gold');rim(cap,.89,.15,'night');rim(cap,.82,.082,'brass')
    trim(cap,.9,1.76,.102,'gold')
    for t in [.46,.61,.76]: at(cap,s*.47,t,'brass',.33)
    cuff=arm('Rank',[(124.33,19.94,.1,5.06,5.98),(122.61,20.26,.4,4.73,5.74),(121.35,20.55,.52,4.6,5.47)],'violet' if s==1 else 'coral')
    for t in [0,1]:rim(cuff,t,.086,'gold')
    x,y,z=cuff(0,.5,.4)
    star('Rank • Polaris',x,y,z,1.67,2.15,'gold')
    diamond('Rank • enamel',x,y-.32,z,.43,.68,.27,'mint')
    a=arm('Vambrace',[(108.38,23.5,1,4.69,5),(104,24.6,.18,4.31,4.41),(97,26.16,-1,3.55,3.81),(88.91,27.71,-2,2.74,3.18),(86.7,28,-2,2.98,3.2)],'night')
    for t in [0,.06,.88,.96]:rim(a,t,.14,'gold')
    def plane(u,v):
        t=.105+v*.72+.075*abs(2*u-1)
        return a(s*(.8+(u-.5)*1.8),t,.27)
    grid('Bracer • enamel',plane,28,22,'pearl',flip=s>0)
    for u in [0,1]:
        line('Vambrace piping',[plane(u,i/44) for i in range(45)],.136,'gold')
    for v in [0,1]:
        line('Vambrace piping',[plane(i/28,v) for i in range(29)],.112,'gold')
    p=[plane(.29,v) for v in [.12,.82]]
    line('Bracer • ridge',p,.096,'brass')
    for t in [.11,.32,.63,.81]:
        at(a,-s*.28,t,'gold',.3)
def tails(s):
    def surface(u,v):
        # turn the cut fronts just behind the skirt
        x,y,z=cat([(13.16-4*u,1+6.6*u,102),(17+2*u,6+8*u,90),(19+1*u,12+8*u,78),(20-2*u,15+9*u,62),(23+1*u,19+8*u,51),(27+4*u,21+7*u,37+5*s)],v)
        w=sin(v*pi*.5)
        return s*(x-(16+2*s)*u*w),y+3.2*sin(u*pi*2+v)*w,z+abs(u-.38)*w**4*22
    grid('Coattail • twilight',surface,50,44,'violet' if s<0 else 'slate')
    for u in [0,.043,.95,1]:
        line('Hem',[surface(u,i/65) for i in range(66)],.134,'gold' if u in (0,1) else 'lilac')
    for t in [.91,.96,1]:
        line('Hem',[surface(i/50,t) for i in range(51)],.146,'gold')
    for v in (.74,.8,.86):
        x,y,z=surface(.38,v)
        diamond('Tail star',x,y-.08,z,.92,2.01,.38,'gold')
def build(M):
    arms={}
    # Full tunic with a structured high collar
    p=dress('Tunic',[(87,0,.1,15.1,9.41),(94,0,.1,15.55,10.4),(105,0,0,11.27,7.74),(112,0,-.14,12.1,8.49),(117,0,-.96,13.78,10.12),(122,0,-1.32,14.94,11.4),(126,0,-.67,15.39,10.29),(132,0,.29,17.66,8.64),(135,0,.39,18.05,7.5),(137,0,.54,13,6.33),(139,0,.8,5.37,5.38)],'night')
    trim(p,.2,.83,.094,'brass')
    trim(p,.45,1.68,.14,'violet')
    trim(p,2.79,2.52,.139,'gold')
    for s in (-1,1):
        grid('Tailored inset',lambda u,v:p(s*(.54-.41*v+.28*u),.202+v*.43,.084),16,38,'slate',flip=s<0)
        for u in [0,1]:
            line('Inset', [p(s*(.54-.41*v/47+.28*u),.202+v/47*.43,.15) for v in range(48)],.076,'gold')
        for i in range(5):
            at(p,s*.145,.276+i*.061,'gold',.4)
        before=set(bpy.context.collection.objects)
        sleeves(s)
        arms[s]=set(bpy.context.collection.objects)-before
        tails(s)
    line('Placket',[p(0,i/40,.05) for i in range(41)],.107,'brass')
    # ivory capelet
    q=dress('Bolero',[(125,0,-.5,16.64,11.9),(129.6,0,.05,18.48,10.38),(133.2,0,.15,20.54,9.22),(136,0,.08,18.38,8.18),(138,0,.34,12.73,6.79),(139.42,0,.83,5.82,5.84)],'pearl',pleat=lambda a,t,z:(z+(1-t)**3*(4.7*abs(cos(a))**6-1.5*sin(a)**2),0))
    rim(q,0,.27,'gold');rim(q,.057,.12,'night')
    trim(q,.81,.37,.115,'brass')
    trim(q,2.31,2.83,.114,'gold')
    for s in [-1,1]:
        # contrast lapels
        def ff(u,v):
            angle=s*(.046+v*.84+u*(.7-.4*v))
            return q(angle,.056+v*.89,.14)
        grid('Lapel',ff,23,38,'night',flip=s<0)
        for u in (0,1):
            line('Lapel • gold',[ff(u,i/46) for i in range(47)],.129,'gold')
        for t in [.16,.28,.4]:
            x,y,z=ff(.55,t)
            ball('Stud',(x,y-.08,z),(.35,.21,.35),'gold',16)
    collar=dress('High collar',[(137.85,0,.74,6.31,6.38),(140.2,0,.71,5.56,5.68),(143.42,0,.63,5,5.16)],'night',pleat=lambda a,t,z:(z-1.06*cos(a),0))
    rim(collar,1,.178,'gold');rim(collar,.82,.135,'violet');rim(collar,0,.27,'brass')
    trim(collar,.2,.13,.088,'gold')
    # rich fluted skirt
    def shape(a,t,z):
        return z+(.95*sin(3*a)+.75*cos(a*2))*(1-t)**2,(.63*cos(16*a)+.13*cos(32*a))*(1-t)**1.44
    skirt=dress('Skirt • star pleats',[(77,0,.3,24.62,16.52),(83,0,.32,22.84,15.16),(92.36,0,.29,19.32,12.86),(99.56,0,0,14.34,10.28),(102.35,0,0,12.54,8.83)],'night',div=192,pleat=shape)
    for t,r,m in [(0,.27,'gold'),(.037,.18,'violet'),(.1,.115,'gold'),(.12,.062,'brass')]:rim(skirt,t,r,m)
    for i in range(16):
        a=tau*i/16
        line('Pleat',[skirt(a+.19,j*.016+.13,.05) for j in range(44)],.065,'slate')
        for off in [0,.12]:
            line('Skirt • embroidery',[skirt(a+.069*sin(tau*j/24),.18+.075*cos(tau*j/24)+off,.09) for j in range(25)],.052,'gold')
        at(skirt,a,.234,'mint',.19)
    belt(99.7,104.51,15.19,12.71,10.96,9.27,'coral',1.67)
    st=belt(103.37,106.26,14,12.17,10.18,8.72,'night',-.82)
    for i in range(12):at(st,(i+.5)*tau/12,.5,'gold',.37)
    belt(107.13,108.51,11.93,11.99,8.31,8.5,'violet',-.65)
    from detail import compass
    compass(0,-10.62,104.36,1.17)
    compass(0,-12.91,129.84,1.07)
    diamond('Drop',0,-13.43,125.19,.81,2.18,.56,'gold')
    diamond('Drop',0,-13.71,125.19,.51,1.78,.47,'mint')
    for i in range(2):
        pts=[]
        for j in range(45):
            t=j/44
            pts.append((2.83+11.42*sin(t*1.55),-10.32-2.72*sin(t*pi)+8.62*t**4,103-1.35*t-(5+i*2.2)*sin(t*pi)))
        line('Belt • festoon',pts,.102,'gold')
        for j in range(1,44,3):
            ball('Chain link',pts[j],(.173,.173,.21),'gold',12)
    ball('Belt • anchor',pts[-1],(.53,.53,.53),'gold',20)
    for i in range(2):
        line('Mantle • chain',[(-1.3-14*t,-13.42+6.24*t*t,130.1+2.1*t-(2.96+1.45*i)*sin(t*pi)) for t in [j/40 for j in range(41)]],.116,'gold')
    ball('Knot',(-13,-7,102),(3.15,2.6,2.65),'wine')
    star('Knot • star',-13,-9.55,102,2.01,2.4,'gold')
    diamond('Knot • mint',-13,-9.97,102,.49,.72,.42,'mint')
    from detail import ribbons
    ribbons([(-13,-8,102,.65,1),(-17,-11,95,.75,1.2),(-20,-12,84,.21,1.22),(-24,-11,75,-.84,1.02),(-26,-6,69,.27,.76),(-23,-5,65,.82,.08)],2.54)
    ribbons([(-13,-8,102,.65,1),(-15,-13,93,.32,1.26),(-14,-15,84,.19,1.13),(-11,-16,79,.2,.33)],1.6)
    import gauntlet
    before=set(bpy.context.collection.objects)
    gauntlet.build(M)
    bpy.context.view_layer.update()
    from mathutils import Matrix
    for part in set(bpy.context.collection.objects)-before:
        s=-1 if part.location.x<0 or (not part.location.x and part.bound_box[0][0]<0) else 1
        arms[s].add(part)
        pivot=Vector((s*28,-2,86.8))
        turn=Matrix.Rotation(-.53*s,4,'Z') @ Matrix.Rotation(-.13,4,'X')
        part.matrix_world=Matrix.Translation(pivot)@turn@Matrix.Translation(-pivot)@part.matrix_world
    for s in [1,-1]:
        pivot=Vector((s*17,0,134))
        rot=Matrix.Rotation(-.13 if s==1 else .025,4,'Y') @ Matrix.Rotation(-.17 if s==1 else -.065,4,'X')
        for obj in arms[s]:
            obj.matrix_world=Matrix.Translation(pivot)@rot@Matrix.Translation(-pivot)@obj.matrix_world
