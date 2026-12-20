from atelier import *

def compass(x,y,z,s=1):
    ball('Compass • steel',(x,y,z),(2*s,.53*s,2*s),'brass')
    ball('Compass • jade',(x,y-.21*s,z),(1.88*s,.52*s,1.88*s),'night')
    for i,r in enumerate([1.32,1.86,2.13]):
        ellipse('Engraving',x,y-.64*s,z,r*s,r*s,(.04,.103,.045)[i]*s,'gold')
    for j in range(24):
        a=j*tau/24;r=1.61*s;l=.116*(1+(j%3==0))
        line('Gauge',[(x+(r+d*s)*cos(a),y-.71*s,z+(r+d*s)*sin(a)) for d in (-l,l)],.037*s,'gold')
    star('Rose • dusk',x,y-.77*s,z,1.87*s,1.87*s,'brass',pi/4,.24)
    star('Rose • north',x,y-.83*s,z,2.67*s,3.06*s,'gold',0,.24)
    diamond('Heart',x,y-1.33*s,z,.65*s,.88*s,.37*s,'teal')
    diamond('Starfire',x,y-1.5*s,z,.46*s,.65*s,.3*s,'mint')
def ribbons(pts,w):
    def point(t,v):
        x,y,z,a,r=cat(pts,v)
        return x+t*w*r*cos(a),y+t*w*r*sin(a)-.18*cos(t*pi),z
    grid('Ribbon • silk',lambda t,v:point((t-.5)*2,v),8,62,'coral')
    for j in (-1,1):
        line('Ribbon • goldwork',[point(j*.85,i/70) for i in range(71)],.042,'gold')
def headpiece():
    # Ornamental bow and double streamers
    for j in [1,-1]:
        r=[(-10,3,170,.54,.62),(-14,1.7,175,.35,1.05),(-18.6,1.4,178.4,.13,1.4),(-19.81,3.81,176.1,-.43,.94),(-15.2,4,172.4,-.25,.9),(-10,3,170,.22,.3)]
        if j<0:r=[(-10,3,170,.2,.3),(-9,1.65,174,-.2,1.13),(-8.79,1.06,179.38,-.03,1.43),(-7.43,3.96,177.43,.44,1.33),(-8.63,4.34,173,.62,1.1),(-10,3,170,.6,.51)]
        ribbons(r,1.16)
    ribbons([(-11,2,171,.39,1),(-16,1,164,.21,.98),(-17.9,3.6,155,-.46,.95),(-21,7,150,-1.25,1.22),(-27,10,143,-.17,1.08),(-29,9,134,.53,.97),(-36,6,130,1.25,.64),(-37.6,7,126,1.45,.05)],.96)
    ribbons([(-10,2,169,.5,1),(-13,1.34,165,-.7,1.17),(-14,2.2,156,-.9,.63),(-16,5,151,.07,1.11),(-19,5.4,147,.79,.4),(-18.4,5.4,144,.3,.01)],.81)
    ball('Tie • silk',(-10.1,4.72,169.8),(3.14,4.83,3.34),'wine')
    compass(-10.96,-.02,169.4,1.04)
    for i in range(3):
        length=[3.45,6.72,4.18][i]
        x=-11.65-i*.89;y=-.92
        z=168-length
        silk('Ornament',[(-11,-.5,169),(-11.5-i*.88,y,166),(x,y,z)],.044,'gold')
        ball('Bead',(x,y,z),(.19,.19,.19),'gold')
        diamond('Charm',x,y,z-.78,.34,.7,.22,'mint' if i==1 else 'gold')
    # asymmetric temple hairpin on the other side
    for i in range(2):
        x=7.75+.54*i
        silk('Bobby pin',[(x-1.14,-10.68,162.3+i*1.05,.56),(x,-9.78,161.88+i*1.05,1),(x+1.9,-8.11,161.16+i*1.05,.74)],.137,'gold')
    star('Pin',8.98,-9.1,162.06,1.45,1.88,'gold',.22,.29)
    diamond('Pin',8.98,-9.46,162.06,.41,.64,.36,'teal')
    diamond('Pin',8.98,-9.6,162.06,.26,.51,.29,'mint')
    for i in (1,-1):
        silk('Ear wire',[(9.4*i,-.69,153),(11.39*i,-2.8,151.37),(11.78*i,-3.15,148.69),(11.78*i,-3.16,146.43)],.078,'gold')
        diamond('Earring',11.78*i,-3.16,145.83,.52,1.53,.51,'gold')
        diamond('Earring',11.78*i,-3.56,145.83,.29,1.13,.26,'mint')
    # Golden filigree runs from temple to nape
    for j in [0,1]:
        pts=[]
        for i in range(80):
            a=-1.71+3.42*i/79
            z=162.6+j*.58+2.43*cos(a)
            f=sqrt(1-((z-159.3)/14)**2)
            pts.append((sin(a)*11.58*f,1+12.98*cos(a)*f,z))
        line('Crown band',pts,.115 if not j else .064,'gold')
def build():
    headpiece()
    for s in [-1,1]:
        def panel(u,v):
            x=.75+v*(1.35+u*1.29)
            return (s*x,-6.74-6.27*v**.67+.25*u,138.99-7.84*v-1.16*u*v)
        grid('Necktie • satin',panel,12,42,'coral')
        line('Necktie • seam',[panel(.87,j/41) for j in range(42)],.068,'gold')
    ball('Stock', (0,-6.17,139.07),(1.82,1.29,1.95),'wine')
    diamond('Gorget',0,-7.15,139.16,1.75,2.02,.8,'gold')
    diamond('Gorget',0,-7.76,139.16,.91,1.33,.47,'mint')
