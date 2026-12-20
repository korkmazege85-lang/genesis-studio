"""Immutable character assets. Every binary is local, referenced by an opaque id."""
import os, re, json, shutil, threading, time, tempfile, subprocess, contextlib, sqlite3
from pathlib import Path
from core import DATA, blender_path, ensure, digest, uid, parse
import vision

MAX=768*1024*1024
LOCK=threading.RLock()
def valid_id(k):
    ensure(isinstance(k,str) and re.fullmatch('[a-f0-9]{32}',k),'Geçersiz varlık kimliği.')
    return k

def write_json(p,obj):
    p.write_text(json.dumps(obj,ensure_ascii=False,allow_nan=False,separators=(',',':')),encoding='utf8')

def copy_exact(stream,dst,n):
    ensure(type(n)==int and 0<n<=MAX,'En fazla 768 MiB dosya seçin.')
    with dst.open('xb') as out:
        while n:
            chunk=stream.read(min(n,1<<20))
            ensure(chunk and len(chunk)<=n,'Dosya aktarımı yarıda kesildi veya boyutu değişti.')
            out.write(chunk)
            n-=len(chunk)

class Library:
    def __init__(self,root=DATA):
        self.root=Path(root)/'characters'
        self.objects=self.root/'objects'
        self.copies=self.root/'copies'
        self.cache=self.root/'cache'
        for folder in [self.objects,self.copies,self.cache]:folder.mkdir(exist_ok=True,parents=True)
        with self.db() as c:
            c.executescript('''
              CREATE TABLE IF NOT EXISTS assets(
                 id TEXT PRIMARY KEY, name TEXT, ext TEXT, sha TEXT, parent TEXT, role TEXT,
                 created REAL, meta TEXT, files TEXT, op TEXT UNIQUE);
              CREATE TABLE IF NOT EXISTS copies(id TEXT PRIMARY KEY, base TEXT, sha TEXT, created REAL);
            ''')
    @contextlib.contextmanager
    def db(self):
        with contextlib.closing(sqlite3.connect(self.root/'library.sqlite',timeout=60)) as c:
            c.row_factory=sqlite3.Row
            with c:yield c

    def row(self,k):
        with self.db() as c:
            r=c.execute('SELECT * FROM assets WHERE id=?',(valid_id(k),)).fetchone()
            ensure(r,'Model bulunamadı.')
            return r

    def getfile(self,k,name):
        r=self.row(k)
        files=json.loads(r['files'])
        ensure(name in files,'Sürümde bu dosya yok.')
        p=self.objects/k/name
        ensure(not p.is_symlink() and p.is_file() and digest(p)==files[name],'Dosya bütünlüğü bozulmuş. İşlem durdu.')
        return p

    def source(self,k):
        return self.getfile(k,'source'+self.row(k)['ext'])

    def raw(self,k):
        return self.source(k) if self.row(k)['ext']=='.glb' else self.getfile(k,'converted.glb')

    def items(self):
        with self.db() as c:
            return [json.loads(r[0]) for r in c.execute('SELECT meta FROM assets ORDER BY created DESC')]

    def report(self,k):
        return parse(self.getfile(k,'report.json'))

    def check(self,k):
        r=self.row(k)
        for name in json.loads(r['files']): self.getfile(k,name)
        return dict(sha=r['sha'],ok=True)

    def upload(self,stream,length,name,role='reference',parent=None,op=None,*,_copy=None):
        name=Path(str(name)).name.strip()
        ext=Path(name).suffix.lower()
        ensure(ext in ('.blend','.glb') and role in ('reference','project'),'GLB veya Blender dosyası seçin.')
        if parent is not None:
            ensure(self.row(parent)['role']=='project' and role=='project','Referans salt okunur.')
        with LOCK,tempfile.TemporaryDirectory(dir=self.root) as tmp:
            d=Path(tmp);src=d/('source'+ext)
            if _copy is None:
                copy_exact(stream,src,length)
            else:
                cid,previous,expected=_copy
                path=self.copies/(valid_id(cid)+'.blend')
                # Close the live copy immediately so Blender can continue saving.
                with path.open('rb') as f:
                    length=os.fstat(f.fileno()).st_size
                    copy_exact(f,src,length)
            sha=digest(src)
            changed='Kopya aktarım sırasında değişti. Yeniden deneyin.'
            if _copy is not None:ensure(sha==expected,changed)
            op=op or f'import-{role}-{sha}-{parent}'
            def existing(c):
                old=c.execute('SELECT * FROM assets WHERE op=?',(op,)).fetchone()
                if old:
                    ensure(old['sha']==sha and old['ext']==ext and old['parent']==parent and old['role']==role,'Farklı içerik için yeni işlem kimliği gerekli.')
                    self.check(old['id'])
                    return json.loads(old['meta'])
            if _copy is None:
                with self.db() as c:
                    old=existing(c)
                    if old:return old
            k=uid();glb=src
            if ext=='.blend':
                from character_blend import convert
                glb=d/'converted.glb'
                convert(src,glb)
            from light_glb import make_preview
            preview=make_preview(glb,d/'preview.glb')
            data=vision.inspect_glb(glb)
            meta=dict(id=k,name=Path(name).stem[:149],ext=ext,role=role,parent=parent,created=time.time(),
                sha=sha,bytes=length,previewBytes=(d/'preview.glb').stat().st_size,
                vertices=data['vertices'],triangles=data['triangles'],joints=data['joints'],parts=len(data['parts']),clips=len(data['clips']))
            write_json(d/'report.json',dict(meta=meta,preview=preview,converted=ext=='.blend',**data))
            hashes={n.name:digest(n) for n in d.iterdir() if n.is_file()}
            ensure(hashes[src.name]==sha,'Kaynak değişmiş.')
            dest=self.objects/k
            with self.db() as c:
                # Multiple app processes can convert the same input simultaneously.
                # Publish the snapshot and acknowledge a working copy in one commit.
                c.execute('BEGIN IMMEDIATE')
                if _copy is not None:
                    ensure(not path.is_symlink() and path.is_file() and digest(path)==sha,changed)
                    acknowledged=c.execute('UPDATE copies SET sha=? WHERE id=? AND base=? AND sha=?',(sha,cid,parent,previous))
                    ensure(acknowledged.rowcount==1,changed)
                old=existing(c)
                if old:return old
                c.execute('INSERT INTO assets VALUES(?,?,?,?,?,?,?,?,?,?)',(k,meta['name'],ext,sha,parent,role,meta['created'],json.dumps(meta),json.dumps(hashes),op))
                d.rename(dest)
            return meta

    def add(self,path,role='reference',parent=None,name=None,op=None):
        src=Path(path)
        with src.open('rb') as f:
            return self.upload(f,os.fstat(f.fileno()).st_size,name or src.name,role,parent,op)

    def preview(self,k,clip=-1):
        if clip==-1:return self.getfile(k,'preview.glb')
        ensure(type(clip)==int and 0<=clip<len(self.report(k)['clips']),'Klip yok.')
        with LOCK:
            cached=self.cache/f'{k}-{clip}.glb'
            proof=cached.with_suffix('.sha')
            if cached.is_file() and proof.is_file() and digest(cached)==proof.read_text():return cached
            from light_glb import make_preview
            with tempfile.TemporaryDirectory(dir=self.root) as tmp:
                out=Path(tmp)/'clip.glb'
                make_preview(self.raw(k),out,clip)
                out.replace(cached)
                tmp_proof=Path(tmp)/'clip.sha'
                tmp_proof.write_text(digest(cached))
                tmp_proof.replace(proof)
            for old in sorted(self.cache.glob('*.glb'),key=lambda x:x.stat().st_mtime,reverse=True)[8:]:
                with contextlib.suppress(OSError):
                    old.unlink();old.with_suffix('.sha').unlink(missing_ok=True)
            return cached

    def checkout(self,k,launch=False):
        r=self.row(k)
        ensure(r['role']=='project','Referans salt okunur. Düzenlemek için proje olarak ekleyin.')
        cid=uid();path=self.copies/(cid+'.blend')
        if r['ext']=='.blend':shutil.copyfile(self.source(k),path)
        else:
            from character_blend import make_copy
            make_copy(self.preview(k),path)
        with self.db() as c:c.execute('INSERT INTO copies VALUES(?,?,?,?)',(cid,k,digest(path),time.time()))
        if launch:subprocess.Popen([blender_path(),'--factory-startup','--disable-autoexec',str(path)],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        return dict(id=cid,base=k)

    def working(self,k):
        self.row(k)
        with self.db() as c:
            rows=c.execute('SELECT * FROM copies WHERE base=? ORDER BY created DESC LIMIT 20',(k,)).fetchall()
        data=[]
        for r in rows:
            p=self.copies/(valid_id(r['id'])+'.blend')
            if p.is_file() and not p.is_symlink():
                data.append(dict(id=r['id'],time=r['created'],changed=digest(p)!=r['sha']))
        return data

    def take(self,k,cid):
        with LOCK:
            with self.db() as c:
                r=c.execute('SELECT * FROM copies WHERE id=? AND base=?',(valid_id(cid),valid_id(k))).fetchone()
            ensure(r,'Bu sürüme ait bir kopya seçin.')
            path=self.copies/(cid+'.blend')
            ensure(path.is_file() and not path.is_symlink(),'Çalışma kopyası bulunamadı.')
            before=digest(path)
            ensure(before!=r['sha'],'Kaydedilmiş değişiklik yok.')
            return self.upload(None,None,self.row(k)['name']+'.blend','project',k,_copy=(cid,r['sha'],before))

    def move(self,k,part,vertex,axis,delta,radius,op):
        ensure(self.row(k)['role']=='project','Referans salt okunur.')
        ensure(isinstance(op,str) and re.fullmatch('[A-Za-z0-9_.-]{1,90}',op),'İşlem kimliği geçersiz.')
        with LOCK,tempfile.TemporaryDirectory(dir=self.root) as tmp:
            file=Path(tmp)/'edit.glb'
            result=vision.sculpt(self.raw(k),file,part,vertex,axis,delta,radius)
            item=self.add(file,'project',k,self.row(k)['name']+'.glb','sculpt-'+op)
            return dict(item=item,measurement=result)

def action(s,req):
    lib=Library(s.root)
    k=req.get('id')
    act=req['action']
    if act=='lab_check':
        from quality import evaluate
        return dict(**lib.check(k),review=evaluate(lib.report(k)))
    if act=='lab_checkout':return lib.checkout(k,True)
    if act=='lab_take':return lib.take(k,req['copy'])
    if act=='lab_region':return vision.region(lib.raw(k),req['part'],req['vertex'])
    if act=='lab_move':
        return lib.move(k,req['part'],req['vertex'],req['axis'],req['delta'],req['radius'],req['op'])
    if act=='lab_note':
        r=lib.row(k)
        ensure(req['kind'] in ('note','decision'),'Kayıt türü hatalı.')
        return dict(id=s.memory.add(req['kind'],r['name'][:110]+' · '+str(req.get('part',''))[:20],req['text'],f"Karakter · {k} · {r['sha'][:16]}"))
    raise ValueError('Bilinmeyen karakter işlemi.')
