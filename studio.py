"""GENESIS desktop launcher and strictly local API."""
import socket, secrets, subprocess, sys, webbrowser, traceback, threading, time, argparse
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from urllib.parse import urlsplit,parse_qs,unquote
from characters import Library, action as character_action
from core import BASE, Studio, DATA, ensure, json, os, Path, uid
from metrics import benchmark

WEB=BASE/'web'

class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args): pass
    def send(self,content,kind='application/json',code=200):
        if not isinstance(content,bytes):
            content=json.dumps(content,ensure_ascii=False,allow_nan=False).encode('utf8')
        self.send_response(code)
        self.send_header("Content-Type",kind)
        self.send_header("Content-Length",str(len(content)))
        self.send_header("X-Content-Type-Options","nosniff")
        self.send_header("X-Frame-Options","DENY")
        self.send_header("Cache-Control","no-store")
        self.send_header("Content-Security-Policy","default-src 'self'; connect-src 'self' blob:; img-src 'self' data: blob:; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'; object-src 'none'; base-uri 'none'")
        self.end_headers()
        self.wfile.write(content)

    def access(self,private=True):
        host=self.headers.get('Host')
        if host!=self.server.host: return False
        if self.headers.get('Origin','http://'+host)!='http://'+host: return False
        if self.headers.get("Sec-Fetch-Site","none") not in ("none","same-origin"): return False
        return not private or self.headers.get('X-Genesis')==self.server.key

    def do_GET(self):
        route=urlsplit(self.path)
        static={'/':('index.html','text/html; charset=utf-8'),'/ui.css':('ui.css','text/css'),'/app.js':('app.js','text/javascript'),'/logo.svg':('logo.svg','image/svg+xml')}
        static.update({'/iris':static['/'],'/':('lab.html','text/html; charset=utf-8'),'/lab.js':('lab.js','text/javascript'),'/lab.css':('lab.css','text/css'),'/app.css':('app.css','text/css')})
        if not self.access(route.path not in static): return self.send({},code=403)
        try:
            if route.path in static:
                name,kind=static[route.path]
                data=(WEB/name).read_bytes()
                if name in ('index.html','lab.html'): data=data.replace(b'__KEY__',self.server.key.encode())
                return self.send(data,kind)
            q={k:v[0] for k,v in parse_qs(route.query).items()}
            s=self.server.studio
            if route.path.startswith('/api/lab/'):
                lib=Library(s.root)
                k=q.get('id')
                kind=route.path.split('/')[-1]
                if kind=='list':return self.send(lib.items())
                if kind=='report':return self.send(lib.report(k))
                if kind=='copies':return self.send(lib.working(k))
                if kind=='workers':
                    import workers
                    jobs=[]
                    for item in workers.JOBS.glob('*/state.json'):
                        try:
                            r=workers.read(item)
                            jobs.append({a:r.get(a) for a in ('provider','job','status','model','effort','reported_model','created','outputs')})
                        except (OSError,ValueError):pass
                    return self.send(sorted(jobs,key=lambda r:r['created'],reverse=True)[:30])
                if kind in ('model','original'):
                    f=lib.preview(k,int(q.get('clip',-1))) if kind=='model' else lib.source(k)
                    with f.open('rb') as src:
                        self.send_response(200)
                        self.send_header('Content-Type','application/octet-stream')
                        self.send_header('Content-Length',str(os.fstat(src.fileno()).st_size))
                        self.send_header('Cache-Control','private, no-store')
                        self.send_header('X-Content-Type-Options','nosniff')
                        self.end_headers()
                        import shutil
                        shutil.copyfileobj(src,self.wfile,1024*1024)
                    return
            v=int(q['v']) if 'v' in q else None
            if route.path=='/api/state': return self.send(s.state(v))
            if route.path=='/api/mesh': return self.send(s.mesh(v),'application/octet-stream')
            if route.path=='/api/search':
                return self.send(s.memory.decisions(q.get('q','')) if q.get('only') else s.memory.search(q.get('q',''),12))
            if route.path=='/api/ping':
                self.server.ping=time.monotonic()
                return self.send({'alive':True})
            return self.send({},code=404)
        except (ConnectionError,BrokenPipeError): return
        except Exception as e: self.send({'error':str(e)},code=400)

    def do_POST(self):
        if not self.access() or self.path not in ('/api/action','/api/lab/upload'): return self.send({},code=403)
        try:
            length=int(self.headers.get("Content-Length","0"))
            if self.path=='/api/lab/upload':
                lib=Library(self.server.studio.root)
                self.connection.settimeout(120)
                return self.send(lib.upload(self.rfile,length,unquote(self.headers['X-Filename']),self.headers['X-Role']))
            ensure(0<length<32000,'Geçersiz boyut.')
            req=json.loads(self.rfile.read(length))
            s=self.server.studio
            act=req['action']
            if act in ('lab_contact','lab_pose','lab_deviation','lab_surface','lab_blend'):
                from measurements import measure
                result=measure(Library(s.root),req['id'],act[4:],req['part'],req.get('vertex'),
                    req.get('other'),req.get('clip'),req.get('t'),req.get('right'),
                    s.memory if req.get('save') is True else None)
            elif act=='research':
                from research import query
                result=query(s.root,req['source'],req.get('term',''),req.get('refresh',False))
            elif act.startswith('lab_'):result=character_action(s,req)
            elif act.startswith('exp_'):
                import experiments
                result=experiments.action(s,req)
            elif act=='check': result=s.integrity(req['v'])
            elif act=='bench':
                with self.server.benchlock: result=benchmark()
            elif act=='checkout': result=s.checkout(req['v'],True)
            elif act=='note':
                ensure(req['kind'] in ['decision','note'],'Geçersiz tür.')
                v=req['v']
                with s.sql() as db: s.lookup(db,v)
                result={'id':s.memory.add(req['kind'],req['title'],req['text'],f'İris · V{v} · Kullanıcı')}
            elif act in ['move','import','restore']: result=s.commit(req)
            else: raise ValueError("Geçersiz işlem.")
            self.send(result)
        except (BrokenPipeError,ConnectionError): pass
        except Exception as e:
            self.send({'error':str(e)},code=400)

def serve(studio,port=0):
    srv=ThreadingHTTPServer(('127.0.0.1',port),Handler)
    srv.studio=studio
    srv.key=secrets.token_hex(24)
    srv.host='127.0.0.1:'+str(srv.server_port)
    srv.ping=time.monotonic()
    srv.benchlock=threading.Lock()
    return srv

def launch(url):
    for var,rel in [('ProgramFiles','Google/Chrome/Application/chrome.exe'),('ProgramFiles(x86)','Microsoft/Edge/Application/msedge.exe')]:
        browser=Path(os.environ.get(var,'.'))/rel
        if browser.is_file():
            subprocess.Popen([str(browser),'--app='+url,'--window-size=1520,950'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
            return
    webbrowser.open(url)

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--serve',action='store_true',help='Open a local server without launching UI')
    parser.add_argument('--summary',action='store_true')
    parser.add_argument('--port',type=int,default=0)
    args=parser.parse_args()
    s=Studio(os.getenv('GENESIS_TEST_ROOT',DATA))
    s.init()
    if args.summary:
        print(json.dumps(s.summary(),ensure_ascii=False))
        return
    srv=serve(s,args.port)
    url='http://'+srv.host+'/'
    print(url,flush=True)
    if args.serve:
        srv.serve_forever()
    else:
        launch(url)
        srv.timeout=1
        srv.daemon_threads=False
        with srv:
            while time.monotonic()-srv.ping<180:
                srv.handle_request()

if __name__=='__main__':
    main()
