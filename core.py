"""GENESIS | local, immutable Blender revisions. All writes go through Studio.commit."""
from pathlib import Path
import json, time, hashlib, uuid, os, sqlite3, subprocess, shutil, contextlib, tempfile
from memory import Memory
from revision_diff import compare_parts

BASE=Path(__file__).resolve().parent
DATA=BASE/'studio'
PLAN=BASE/'GENESIS-Master-Blueprint.md'

def blender_path():
    win=Path(os.environ.get("ProgramFiles",r"C:\Program Files"))/'Blender Foundation'
    candidates=[os.environ.get('GENESIS_BLENDER'),shutil.which('blender'),
                *reversed(sorted(win.glob('Blender */blender.exe')))]
    for p in candidates:
        if p and Path(p).is_file():
            return str(p)
    raise ValueError('Blender bulunamadı. GENESIS_BLENDER yolunu ayarlayın.')

def digest(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()

def ensure(ok,why):
    if not ok: raise ValueError(why)

def uid():
    return uuid.uuid4().hex

def parse(path):
    return json.loads(path.read_text(encoding='utf8'))

def adapter(out,mode,**job):
    request=out/'job.json'
    request.write_text(json.dumps(dict(job,mode=mode,out=str(out))),encoding='utf8')
    with (out/'blender.log').open('wb') as log:
        result=subprocess.run([blender_path(),'-b','--factory-startup','--disable-autoexec','--offline-mode',
                   '--python-exit-code','1','--python',str(BASE/'adapter.py'),'--',str(request)],
                   stdout=log,stderr=subprocess.STDOUT,timeout=150,
                   creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    err=out/'error.txt'
    if err.exists():
        raise ValueError(err.read_text('utf8')[:350])
    if result.returncode or not (out/'scene.json').is_file():
        tail=(out/'blender.log').read_text(encoding='utf8',errors='replace')[-450:]
        raise ValueError('Blender işlemi tamamlanmadı. '+tail)
    request.unlink()
    return parse(out/'scene.json')

class Studio:
    def __init__(self,root=DATA):
        self.root=Path(root).resolve()
        self.store=self.root/'vault'
        self.working=self.root/'copies'
        for p in (self.store,self.working): p.mkdir(parents=True,exist_ok=True)
        self.db=self.root/'history.sqlite'
        self.memory=Memory(self.root/'memory.sqlite', PLAN)
        with self.sql() as db:
            db.executescript("""
            CREATE TABLE IF NOT EXISTS revisions(
             id INTEGER PRIMARY KEY, parent INTEGER, origin INTEGER,
             branch TEXT NOT NULL, action TEXT, note TEXT, ts REAL,
             folder TEXT UNIQUE, hashes TEXT, op TEXT UNIQUE, request TEXT);
            CREATE TABLE IF NOT EXISTS copies(
             id TEXT PRIMARY KEY, base INTEGER, ts REAL, sha TEXT);
            """)

    @contextlib.contextmanager
    def sql(self,write=False):
        con=sqlite3.connect(self.db,timeout=160)
        con.row_factory=sqlite3.Row
        try:
            if write: con.execute("BEGIN IMMEDIATE")
            with con: yield con
        finally: con.close()

    @staticmethod
    def head(db):
        return db.execute("SELECT MAX(id) FROM revisions WHERE branch='main'").fetchone()[0]

    def lookup(self,db,v):
        ensure(type(v)==int and v>0,'Geçersiz sürüm.')
        row=db.execute('SELECT * FROM revisions WHERE id=?',(v,)).fetchone()
        ensure(row is not None, 'Sürüm bulunamadı.')
        return self.store/row['folder'],json.loads(row['hashes'])

    def checked(self,db,v,all_files=False):
        folder,hashes=self.lookup(db,v)
        for name in hashes if all_files else ['scene.blend','scene.json']:
            p=folder/name
            ensure(p.is_file() and digest(p)==hashes[name],f'V{v} bütünlüğü bozuk ({name}). İşlem durduruldu.')
        return folder

    def integrity(self,v):
        with self.sql() as db:
            d=self.checked(db,v,True)
            return dict(version=v,passed=True,sha=digest(d/'scene.blend'),sqlite=db.execute("PRAGMA integrity_check").fetchone()[0])

    def init(self):
        with self.sql() as db:
            if self.head(db): return
        self.commit(dict(action="create",op="init-genesis-01"))

    def checkout(self,v,launch=False):
        with self.sql(True) as db:
            src=self.checked(db,v)/'scene.blend'
            cid=uid()
            dest=self.working/(cid+'.blend')
            shutil.copyfile(src,dest)
            db.execute("INSERT INTO copies VALUES(?,?,?,?)",(cid,v,time.time(),digest(dest)))
        if launch:
            subprocess.Popen([blender_path(),'--factory-startup','--disable-autoexec',str(dest)],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        return dict(id=cid,base=v,path=str(dest))

    def state(self,v=None):
        with self.sql() as db:
            head=self.head(db)
            v=head if v is None else v
            folder,hashes=self.lookup(db,v)
            ensure(digest(folder/'scene.json')==hashes['scene.json'],"Ölçüm kaydı değişmiş.")
            rows=[dict(r) for r in db.execute("SELECT id,parent,origin,branch,action,note,ts FROM revisions ORDER BY id DESC")]
            copies=[dict(c) for c in db.execute("SELECT id,base,ts FROM copies ORDER BY ts DESC LIMIT 30")]
            scene=parse(folder/'scene.json')
            parent=next(row['parent'] for row in rows if row['id']==v)
            changes=None
            if parent:
                prev,checks=self.lookup(db,parent)
                if (prev/'scene.json').is_file() and digest(prev/'scene.json')==checks['scene.json']:
                    changes=compare_parts(parse(prev/'scene.json')['parts'],scene['parts'])
        return dict(head=head,v=v,history=rows,copies=copies,scene=scene,changes=changes,
                    sha=hashes['scene.blend'])

    def mesh(self,v):
        with self.sql() as db:
            return (self.checked(db,v,True)/'mesh.bin').read_bytes()

    def commit(self,req,*,experiment=None):
        # SQLite obtains the write lock before checking base or deduplicating an operation.
        req=dict(req)
        ensure('experiment' not in req, 'Deneyler deney panelinden başlatılır.')
        if experiment is not None:
            ensure(req.get('action')=='move' and isinstance(experiment,str) and
                   len(experiment)==32 and all(c in '0123456789abcdef' for c in experiment),
                   'Geçersiz deney kimliği.')
            req['experiment']=experiment
        op=req.pop('op',None)
        ensure(isinstance(op,str) and 1<=len(op)<=128,'İşlem kimliği gerekli.')
        payload=json.dumps(req,sort_keys=True,allow_nan=False)
        action=req['action']
        base=req.get('base')
        origin=None
        with self.sql(True) as db, tempfile.TemporaryDirectory(dir=self.store,prefix='.job-') as tmp:
            prev=db.execute("SELECT id,request,branch FROM revisions WHERE op=?",(op,)).fetchone()
            if prev:
                ensure(prev['request']==payload,'Bu işlem kimliği başka içerikle kullanıldı.')
                return dict(version=prev['id'],branch=prev['branch'],replay=True)
            head=self.head(db)
            ensure((head is None and action=='create' and base is None) or (head is not None and action in ('move','restore','import')), 'Geçersiz işlem.')
            if head is not None:
                src=self.checked(db,base,True)
            branch='main' if head==base else 'conflict_'+uid()[:10]
            if experiment is not None:
                branch='experiment_'+experiment
            dest=Path(tmp)/uid()
            dest.mkdir()
            if action=='create':
                note='İris • Başlangıç sahnesi'
                report=adapter(dest,'create')
            elif action=='move':
                gid=req['gid']
                delta=req['delta']
                ensure(type(delta) in (int,float) and .001<=abs(delta)<=20,'Hareket 0,001–20 mm aralığında olmalı.')
                parts={p['id']:p for p in parse(src/'scene.json')['parts']}
                ensure(gid in parts,'Parça bulunamadı.')
                note=parts[gid]['label']+f' • Z {delta:+g} mm'
                report=adapter(dest,'move',source=str(src/'scene.blend'),gid=gid,delta=delta)
                # Any measured overlap of these two monitored parts is held for review.
                if report['neighbor']['intersect_pairs'] and branch=='main':
                    branch='review_'+uid()[:10]
            elif action=='import':
                copy=db.execute("SELECT * FROM copies WHERE id=? AND base=?",(req['copy'],base)).fetchone()
                ensure(copy is not None,'Çalışma kopyası veya taban geçersiz.')
                external=self.working/(copy['id']+'.blend')
                ensure(external.is_file() and not external.is_symlink(),'Çalışma kopyası bulunamadı.')
                h=digest(external)
                ensure(h!=copy['sha'],"Kopyada kayıtlı değişiklik yok. Blender'da Ctrl+S kullanın.")
                shutil.copyfile(external,dest/'scene.blend')
                ensure(h==digest(dest/'scene.blend')==digest(external),'Dosya değişiyor, kayıt bitince tekrar deneyin.')
                report=adapter(dest,'inspect')
                old=parse(src/'scene.json')
                ensure({p['id'] for p in report['parts']}=={p['id'] for p in old['parts']},
                       'Kopyadaki parça kimlikleri farklı. Dosya korunuyor.')
                if report['neighbor']['intersect_pairs'] and branch=='main':
                    branch='review_'+uid()[:10]
                note="Blender • "+copy['id'][:8]
            else:
                origin=req['target']
                orig=self.checked(db,origin,True)
                note=f'V{origin} geri yüklendi'
                for name in ['scene.json','scene.blend','mesh.bin']:
                    shutil.copyfile(orig/name,dest/name)
                report=parse(dest/'scene.json')
                ensure(not report['neighbor']['intersect_pairs'],'Kesişen sürüm ana dala alınamaz.')
            hashes={n:digest(dest/n) for n in ('scene.blend','mesh.bin','scene.json')}
            if head is not None: self.checked(db,base,True)
            if action=='restore':
                ensure(hashes==self.lookup(db,origin)[1],'Geri yükleme doğrulanamadı.')
            dest.rename(self.store/dest.name)
            new=db.execute("""INSERT INTO revisions(parent,origin,branch,action,note,ts,folder,hashes,op,request)
                VALUES (?,?,?,?,?,?,?,?,?,?)""",(base,origin,branch,action,note,time.time(),dest.name,
                         json.dumps(hashes),op,payload)).lastrowid
        # All history lives in the transactional journal; memory is a secondary search index.
        try:
            e=report['neighbor']
            self.memory.add('evidence',f'İris V{new} · {note}',f'{branch} / taban {base or "—"} / mercek çıkıntısı {e["height_mm"]:.4f} mm / kesişen üçgen çifti {e["intersect_pairs"]} / SHA-256 {hashes["scene.blend"]}',f'İris · V{new}')
        except (sqlite3.Error,ValueError): pass
        return dict(version=new,branch=branch,replay=False)

    def summary(self,v=None):
        state=self.state(v)
        scene=state['scene']
        delta=state['changes']
        return dict(head=state['head'],version=state['v'],parts=len(scene['parts']),sha=state['sha'],
                    changed_parts=None if delta is None else [p['id'] for p in delta['changed']][:24],
                    vertices=sum(p['n'] for p in scene['parts']),neighbor=scene['neighbor'],
                    verification=scene.get('verification'),revision=next(r for r in state['history'] if r['id']==state['v']))
