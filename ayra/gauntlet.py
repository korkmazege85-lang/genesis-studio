from atelier import *

# Index, middle, ring, pinky: (base y offset, tip z, radius, tip spread)
FINGERS=[(-2.55,72.6,.84,-.55),(-.85,71.82,.88,0),(.85,72.63,.84,.29),(2.5,74,.72,.65)]

def sg(c,p):return abs(c)**p*(1 if c>=0 else -1)

def gem(name,p,a,b,d,s,m):
    x,y,z=p
    v=[(x,y-a,z),(x,y,z+b),(x,y+a,z),(x,y,z-b),(x+s*d,y,z),(x-s*d*.4,y,z)]
    f=[(j,(j+1)%4,4) for j in range(4)]+[((j+1)%4,j,5) for j in range(4)]
    return mesh(name,v,f if s>0 else [t[::-1] for t in f],m,s=False)

def rhomb(name,p,w,h,r,m='gold'):
    x,y,z=p
    return line(name,[(x,y-w,z),(x,y,z+h),(x,y+w,z),(x,y,z-h)],r,m,True)

def build(M):
    for s in (-1,1):
        n='L' if s<0 else 'R'
        def pal(v):
            e=v*v*(3-2*v);rx,ry=mix((2.35,2.7),(1.55,3.65),e)
            return s*(28+.6*v),rx,ry,87.5-9*v
        def shape(v,a,g=0):
            cx,rx,ry,z=pal(v);k=1 if v<.78 else sqrt(max(0,1-((v-.78)/.22)**2))
            return (cx+(rx*k+g)*sg(cos(a),.8),-2+(ry*k+g)*sg(sin(a),.8),z)
        def back(v,dy,g=.05):
            cx,rx,ry,z=pal(v);sn=min(1,abs(dy)/ry)**1.25
            return (cx+s*(rx*sqrt(1-sn*sn)**.8+g),-2+dy,z)
        # Palm: wrist ellipse flaring to a slim flat hand, closed under the knuckles
        grid('GlovePalm'+n,lambda u,v:shape(v,tau*u),32,18,'glove',True,True)
        cx,rx,_,_=pal(.55)
        ball('GlovePad'+n,(cx-s*(rx-.25),-2.2,82.6),(.35,2.4,2.7),'night',16)
        ball('GloveMound'+n,(s*27.5,-4.3,84.3),(1.2,1.25,1.95),'glove',20)
        # Fingers: relaxed, slim, curling gently toward the palm (-s side)
        fx=s*28.6
        for i,(fy,tz,r,sp) in enumerate(FINGERS):
            y0=-2+fy;L=81-tz
            c=lambda d:fx-s*d*(.99+.17*i)
            silk(f'GloveFinger{n}{i}',[(c(0),y0,81.2,r),(c(.15),y0+sp*.3,79.3,r*.97),
                (c(.6),y0+sp*.6,81-L*.5,r*.84),(c(1.25),y0+sp*.85,tz+L*.18,r*.7),
                (c(1.6),y0+sp,tz+.55,r*.56),(c(1.7),y0+sp,tz+.05,r*.2)],1,'glove',28)
            ball(f'GloveKnuckle{n}{i}',(c(.15)+s*r*.93,y0+sp*.3,79.3),(.14,.3,.22),'brass',12)
            silk(f'GloveTendon{n}{i}',[back(v,fy*f,.03) for v,f in ((.52,.4),(.66,.72),(.8,.95))],.06,'slate',10)
        # Thumb on the front (-Y), tucked slightly toward the palm
        silk('GloveThumb'+n,[(s*27.7,-4.3,85.6,1.12),(s*27.3,-5.6,83.2,1.0),(s*26.9,-6.4,80.7,.86),
            (s*26.5,-6.7,78.6,.7),(s*26.3,-6.6,77.6,.52),(s*26.25,-6.5,77.05,.2)],1,'glove',28)
        ball('GloveThumbNail'+n,(s*26.55+s*.55,-6.75,78.2),(.12,.42,.55),'slate',12)
        # Cuff bands hugging the glove silhouette
        for j,(z,g,r,m) in enumerate([(86.9,.16,.2,'gold'),(86.35,.1,.09,'violet'),(87.3,.14,.12,'brass')]):
            v=(87.5-z)/9
            line(f'GloveCuff{n}{j}',[shape(v,tau*k/48,g) for k in range(48)],r,m,True)
        p=back(.12,0,.32)
        rhomb('CuffCharm'+n,p,.6,.75,.07)
        gem('CuffGem'+n,p,.4,.55,.3,s,'mint')
        # Back-of-hand charm: gold strap, rhombus frame, mint diamond, violet halo
        silk('GloveStrap'+n,[back(v,0,.09) for v in (.15,.28,.36)],.07,'gold',12)
        p=back(.45,0,.12)
        rhomb('HandCharm'+n,p,1.3,1.9,.11)
        rhomb('HandHalo'+n,(p[0]-s*.03,p[1],p[2]),.95,1.4,.05,'violet')
        gem('HandGem'+n,(p[0]+s*.04,p[1],p[2]),.7,1.05,.38,s,'mint')
        for d in (-1,1):
            ball(f'HandStud{n}{d}',(p[0],p[1]+d*1.55,p[2]),(.12,.16,.16),'gold',12)
