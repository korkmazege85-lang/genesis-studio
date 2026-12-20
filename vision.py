"""GENESIS VISION: read the actual indexed buffer, never infer joints from an image."""
from contextlib import contextmanager
from pathlib import Path
import re, struct, json, mmap, math, hashlib
import numpy as np
from core import ensure

DT={5120:'i1',5121:'u1',5122:'<i2',5123:'<u2',5125:'<u4',5126:'<f4'}
DIMS={'SCALAR':1,'VEC2':2,'VEC3':3,'VEC4':4,'MAT4':16}

@contextmanager
def opened(file):
    with Path(file).open('rb') as f:
        size=f.seek(0,2)
        f.seek(0)
        head=f.read(20)
        ensure(len(head)==20,'Eksik GLB başlığı.')
        sig,version,total,jlen,k=struct.unpack('<4sIII4s',head)
        ensure((sig,version,total,k)==(b'glTF',2,size,b'JSON') and 0<jlen<=32000000 and jlen%4==0,'GLB 2.0 dosyası bekleniyor.')
        d=json.loads(f.read(jlen))
        bh=f.read(8)
        ensure(len(bh)==8 and bh[4:]==b'BIN\0','Gömülü ikili bölüm eksik.')
        length=struct.unpack('<I',bh[:4])[0]
        ensure(len(d['buffers'])==1 and 0<=length-d['buffers'][0]['byteLength']<4 and f.tell()+length==size,'GLB boyutu tutarsız.')
        ensure(not any('uri' in a for key in ('buffers','images') for a in d.get(key,[])),'Yalnız gömülü kaynaklar destekleniyor.')
        ensure(not d.get('extensionsRequired'),'Zorunlu glTF uzantısı desteklenmiyor.')
        ensure(len(d['meshes'])<=4000 and len(d.get('nodes',[]))<=50000,'Sahne sınırı aşıldı.')
        for v in d['bufferViews']:
            ensure(v.get('buffer',0)==0 and 0<=v.get('byteOffset',0)<=length and 0<=v['byteLength']<=length-v.get('byteOffset',0),'Geçersiz ikili bölüm.')
        start=28+jlen
        with mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ) as buf:
            with memoryview(buf)[start:start+length] as blob:
                yield d,blob

def accessor(d,b,i,expected=None):
    ensure(type(i) is int and 0<=i<len(d['accessors']),'Erişimci kimliği hatalı.')
    a=d['accessors'][i]
    ensure(not a.get('sparse') and 0<=a['bufferView']<len(d['bufferViews']),'Desteklenmeyen ana yüzey verisi.')
    view=d['bufferViews'][a['bufferView']]
    dtype=np.dtype(DT[a['componentType']])
    dim=DIMS[a['type']]
    stride=view.get('byteStride',dim*dtype.itemsize)
    start=a.get('byteOffset',0)
    count=a['count']
    ensure(expected is None or expected==a['type'],'Beklenmeyen vektör boyutu.')
    ensure(0<count<=15000000 and dim*dtype.itemsize<=stride<=252 and start>=0 and start+(count-1)*stride+dim*dtype.itemsize<=view['byteLength'],'Tampon aralık dışında.')
    arr=np.ndarray((count,dim),dtype,buffer=b,offset=view.get('byteOffset',0)+start,strides=(stride,dtype.itemsize)).copy()
    ensure(np.isfinite(arr).all(),'Geçersiz sayı.')
    return arr

def geometry(d,b,p):
    ensure(p.get('mode',4)==4,'Bu sürüm üçgen yüzeyleri okur.')
    v=accessor(d,b,p['attributes']['POSITION'],'VEC3')
    ensure(v.dtype.kind=='f' and len(v)<=1500000,'Ana yüzey için en çok 1,5 milyon kayan noktalı konum desteklenir.')
    ix=accessor(d,b,p['indices'],'SCALAR') if 'indices' in p else np.arange(len(v),dtype=np.uint32)
    ensure(ix.dtype.kind=='u' and ix.size%3==0 and ix.size<=9000000 and ix.max()<len(v),'Yüz endeksi aralık dışında.')
    return v,ix.reshape(-1,3)

def rig(d,b,p,node):
    if 'skin' not in node:return []
    js=d['skins'][node['skin']]['joints']
    weighted=set()
    for key,val in p['attributes'].items():
        if key.startswith('JOINTS_'):
            j=accessor(d,b,val,'VEC4')
            weights=accessor(d,b,p['attributes'][key.replace('JOINTS_','WEIGHTS_')],'VEC4')
            weighted.update(int(i) for i in np.unique(j[weights>0]))
    ensure(all(0<=i<len(js) for i in weighted),'İskelet bağlantısı geçersiz.')
    return [js[i] for i in sorted(weighted)]

def clips(d,b):
    result=[];animated=set()
    for c in d.get('animations',[]):
        paths=set(); joints=set(); nonzero=False; sec=0
        for channel in c['channels']:
            t=channel['target'];path=t['path']; paths.add(path)
            s=c['samplers'][channel['sampler']]
            times=accessor(d,b,s['input'],'SCALAR')
            sec=max(sec,float(times.max()))
            keys=accessor(d,b,s['output'])
            if s.get('interpolation')=='CUBICSPLINE':
                keys=keys.reshape(len(times),3,-1)[:,1]
            if path=='weights':
                nonzero|=bool(np.any(keys!=0))
            elif len(keys)>1 and np.any(np.abs(keys-keys[0])>1e-6) and 'node' in t:
                joints.add(t['node'])
        animated.update(joints)
        result.append(dict(name=str(c.get('name',''))[:120],duration=round(sec,4),varyingNodes=len(joints),
                           weightKeys=nonzero,paths=sorted(paths)))
    return result,animated

def morph_summary(d,b,mi,pi):
    from morph_probe import probe
    targets=d['meshes'][mi]['primitives'][pi].get('targets',[])
    if not targets:return dict(count=0,moving=0,uniform=None,top=[])
    data=probe(d,b,mi,pi)
    # Equal component-wise displacement across slots is not evidence of distinct expressions.
    same=None
    if all('POSITION' in t and 'sparse' not in d['accessors'][t['POSITION']] for t in targets):
        first=accessor(d,b,targets[0]['POSITION'],'VEC3')
        same=all(np.max(np.abs(accessor(d,b,t['POSITION'],'VEC3')-first))<=1e-5 for t in targets[1:])
    top=sorted((r for r in data if r['moved']),key=lambda r:-r['peakMm'])[:5]
    return dict(count=len(data),moving=sum(int(r['moved']>0) for r in data),uniform=same,
                top=[dict(name=str(r['name'])[:100],moved=r['moved'],index=r['index'],peakLocal=round(r['peakMm']/1000,7)) for r in top])

def inspect_glb(file):
    from topology import analyze
    with opened(file) as (d,b):
        parts=[];nodes=d.get('nodes',[]);materials=d.get('materials',[])
        animations,animated=clips(d,b)
        totals=dict(vertices=0,triangles=0)
        for mi,m in enumerate(d['meshes']):
            use=[n for n in nodes if n.get('mesh')==mi]
            for pi,p in enumerate(m['primitives']):
                ensure(len(parts)<5000,'Çok fazla yüzey.')
                v,tri=geometry(d,b,p)
                attr=p['attributes'];topo=analyze(v,tri)
                topo['localArea']=topo.pop('areaM2')
                for k in totals:totals[k]+=topo[k]
                ensure(totals['triangles']<=4000000,'Tek modelde üçgen sınırı aşıldı.')
                mat=materials[p['material']] if 'material' in p else {}
                node=use[0] if use else {}
                bones=rig(d,b,p,node)
                names=[str(nodes[j].get('name',j))[:90] for j in bones]
                name=str(m.get('name') or node.get('name') or 'Yüzey '+str(mi+1))[:140]
                material=str(mat.get('name',''))[:110]
                morph=morph_summary(d,b,mi,pi)
                parts.append(dict(id=f'{mi}.{pi}',mesh=mi,primitive=pi,name=name,material=material,
                    display=material if (name.isnumeric() or name.startswith('Object_')) and material else name,
                    topology=topo,uv=sum(k.startswith('TEXCOORD_') for k in attr),
                    texture='baseColorTexture' in mat.get('pbrMetallicRoughness',{}),
                    color='COLOR_0' in attr,skinned='skin' in node, joints=len(bones),driven=len(set(bones)&animated),
                    boneNames=names[:80],morph=morph,instances=len(use),
                    xyzMin=v.min(axis=0).tolist(),xyzMax=v.max(axis=0).tolist(),
                    shape=hashlib.sha256(v.tobytes()).hexdigest()[:16],indices=hashlib.sha256(tri.tobytes()).hexdigest()[:16]))
        ensure(parts,'Model boş.')
        return dict(**totals,parts=parts,clips=animations,skins=len(d.get('skins',[])),nodes=len(nodes),
                    joints=len({j for s in d.get('skins',[]) for j in s['joints']}),materials=len(materials),
                    images=len(d.get('images',[])),morphSlots=max(p['morph']['count'] for p in parts))

def _part(d,part):
    ensure(isinstance(part,str) and re.fullmatch(r'[0-9]{1,4}\.[0-9]{1,4}',part),'Geçersiz parça.')
    mi,pi=map(int,part.split('.'))
    ensure(mi<len(d['meshes']) and pi<len(d['meshes'][mi]['primitives']),'Yüzey bulunamadı.')
    return mi,pi

def region(file,part,index,limit=12):
    with opened(file) as (d,b):
        mi,pi=_part(d,part)
        p=d['meshes'][mi]['primitives'][pi]
        v,t=geometry(d,b,p)
        ensure(type(index)==int and 0<=index<len(v),'Nokta yok.')
        incident=t[(t==index).any(axis=1)]
        linked=np.setdiff1d(np.unique(incident),[index])
        result=dict(part=part,vertex=index,local=v[index].tolist(),adjacentCount=len(linked),faces=len(incident),
                    adjacent=[dict(index=int(i),local=v[i].tolist()) for i in linked[:limit]])
        if 'TEXCOORD_0' in p['attributes']:
            result['rawUV']=accessor(d,b,p['attributes']['TEXCOORD_0'],'VEC2')[index].tolist()
        if 'JOINTS_0' in p['attributes']:
            from skin_point import influences
            result['weights']=influences(d,b,mi,pi,index)
        return result

def sculpt(file,destination,part,index,axis,delta,radius):
    """Edit a static neighbourhood on a copy without disturbing aliased accessors."""
    ensure(axis in ('X','Y','Z') and type(delta) in (float,int) and .001<=abs(delta)<=30,'Kaydırma 0,001–30 mm aralığında olmalı.')
    ensure(type(radius) in (float,int) and .05<=radius<=400,'Yarıçap 0,05–400 mm aralığında olmalı.')
    with opened(file) as (d,b):
        mi,pi=_part(d,part)
        p=d['meshes'][mi]['primitives'][pi]
        ensure(not d.get('animations') and not d.get('skins') and not p.get('targets'),'Yerel fırça yalnız statik modeller için kullanılabilir.')
        ns=d.get('nodes',[])
        uses=[i for i,n in enumerate(ns) if n.get('mesh')==mi]
        ensure(len(uses)==1,'Tek nesneye bağlı parça seçin.')
        frontier=uses
        for _ in range(100):
            if not frontier:break
            for i in frontier:
                n=ns[i]
                ensure('matrix' not in n and n.get('rotation',[0,0,0,1])==[0,0,0,1] and n.get('scale',[1,1,1])==[1,1,1],
                       'Fırça için dönüş ve ölçeği uygulanmış bir proje seçin.')
            frontier=[i for i,n in enumerate(ns) if set(n.get('children',[])).intersection(frontier)]
        else:raise ValueError('Düğüm döngüsü.')
        v,t=geometry(d,b,p)
        ensure(type(index)==int and 0<=index<len(v),'Nokta seçin.')
        old=v[index].copy()
        a='XYZ'.index(axis)
        q=np.clip(1-np.linalg.norm(v-old,axis=1)*1000/radius,0,1)
        weight=q*q*(3-2*q)
        v[:,a]+=weight*(delta/1000)
        def normals(vertices):
            x,y,z=vertices[t[:,0]],vertices[t[:,1]],vertices[t[:,2]]
            return np.cross(y-x,z-x)
        newnorm=normals(v)
        oldnorm=normals(accessor(d,b,p['attributes']['POSITION']))
        affected=(weight[t]>0).any(axis=1)
        inverted=int(np.count_nonzero(affected & ((oldnorm*newnorm).sum(axis=1)<=0) & (np.linalg.norm(oldnorm,axis=1)>1e-13)))
        ensure(not inverted,f'{inverted} üçgende yön veya alan kaybı var. Daha küçük bir hareket deneyin.')
        extra=bytearray()
        def append(key,array):
            offset=len(b)+len(extra)
            payload=array.astype('<f4').tobytes()
            view=len(d['bufferViews'])
            d['bufferViews'].append(dict(buffer=0,byteOffset=offset,byteLength=len(payload),target=34962))
            p['attributes'][key]=len(d['accessors'])
            d['accessors'].append(dict(bufferView=view,componentType=5126,count=len(array),type='VEC3',
                                       min=array.min(axis=0).tolist(),max=array.max(axis=0).tolist()))
            extra.extend(payload)
        append('POSITION',v)
        if 'NORMAL' in p['attributes']:
            nor=accessor(d,b,p['attributes']['NORMAL'],'VEC3')
            sums=np.zeros_like(v)
            for ci in range(3):np.add.at(sums,t[:,ci],newnorm)
            size=np.linalg.norm(sums,axis=1)
            changed=np.zeros(len(v),dtype=bool)
            changed[t[affected].ravel()]=True
            mask=changed & (size>1e-13)
            nor[mask]=sums[mask]/size[mask,None]
            append('NORMAL',nor)
            p['attributes'].pop('TANGENT',None)
        size=len(b)+len(extra)
        d['buffers'][0]['byteLength']=size
        meta=json.dumps(d,ensure_ascii=False,allow_nan=False,separators=(',',':')).encode()
        meta+=b' '*(-len(meta)%4)
        with Path(destination).open('xb') as f:
            f.write(struct.pack('<4sIII4s',b'glTF',2,28+len(meta)+size,len(meta),b'JSON'))
            f.write(meta);f.write(struct.pack('<I4s',size,b'BIN\0'));f.write(b);f.write(extra)
    with opened(destination) as (out,bin2):
        actual,outtri=geometry(out,bin2,out['meshes'][mi]['primitives'][pi])
        mm=float(actual[index,a]-old[a])*1000
        ensure(mm!=0 and abs(mm-delta)<.001 and np.array_equal(outtri,t) and np.array_equal(actual,v),'Geometri doğrulaması başarısız.')
    return dict(vertex=index,axis=axis,requestedMm=delta,actualMm=mm,vertices=int(np.count_nonzero(weight)),triangles=int(affected.sum()),topologyPreserved=True)
