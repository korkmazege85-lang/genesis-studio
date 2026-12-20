"""Independent indexed half-edge measurements for validation."""
import numpy as np

def _edges(t,n):
    left=t.reshape(-1)
    right=t[:,[1,2,0]].reshape(-1)
    keys=np.minimum(left,right).astype(np.int64)*n+np.maximum(left,right)
    return np.unique(keys,return_counts=True)

def _components(edges,n,unused):
    a,b=edges//n,edges%n
    ids=np.arange(n)
    while True:
        x,y=ids[a],ids[b]
        diff=x!=y
        if not diff.any():return int(np.count_nonzero(ids==np.arange(n))-unused)
        x=x[diff];y=y[diff]
        np.minimum.at(ids,np.maximum(x,y),np.minimum(x,y))
        ids=ids[ids]

def analyze(positions,triangles):
    v=np.asarray(positions,dtype=np.float64)
    t=np.asarray(triangles)
    n=len(v)
    if (v.ndim!=2 or v.shape[1]!=3 or t.ndim!=2 or t.shape[1]!=3 or
            t.dtype.kind not in 'ui' or (t.size and (t.min()<0 or t.max()>=n)) or not np.isfinite(v).all()):
        raise ValueError('Geçersiz yüzey.')
    t=t.astype(np.int64)
    keys,cnt=_edges(t,n)
    used=len(np.unique(t))
    a,b,c=v[t[:,0]],v[t[:,1]],v[t[:,2]]
    areas=np.linalg.norm(np.cross(b-a,c-a),axis=1)*.5
    welded,index=np.unique(v.round(6),axis=0,return_inverse=True)
    u=index.reshape(-1)[t]
    u=u[(u[:,0]!=u[:,1])&(u[:,1]!=u[:,2])&(u[:,0]!=u[:,2])]
    wc=_edges(u,len(welded))[1]
    return dict(vertices=n,triangles=len(t),edges=len(keys),boundaryEdges=int((cnt==1).sum()),
        nonManifoldEdges=int((cnt>2).sum()),degenerates=int((areas<=1e-14).sum()),
        components=_components(keys,n,n-used),unused=n-used,areaM2=float(areas.sum()),
        splitVertices=n-len(welded),euler=used-len(keys)+len(t),weldedBoundaryEdges=int((wc==1).sum()))
