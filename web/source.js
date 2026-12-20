import * as T from 'three'
import {OrbitControls} from 'three/addons/controls/OrbitControls.js'
import {RoomEnvironment} from 'three/addons/environments/RoomEnvironment.js'
import {createElement,FolderOpen,ChevronRight,FolderSync,Box,ArrowUpRight,Boxes,History,BookOpen,ScanLine,CircleQuestionMark,Eye,EyeOff,Search,Pentagon,Layers,Scan,Maximize,ArrowRight,SlidersHorizontal,Move3d,Minus,Plus,Check,Component,Undo2,X,Aperture,Diamond,Hexagon,CircleDot,CheckCheck,Activity,ArrowDownToLine,RotateCcw,Clock,Waypoints} from 'lucide'
const icons={FolderOpen,ChevronRight,FolderSync,Box,ArrowUpRight,Boxes,History,BookOpen,ScanLine,CircleHelp:CircleQuestionMark,Eye,EyeOff,Search,Pentagon,Layers,Scan,Maximize,ArrowRight,SlidersHorizontal,Move3d,Minus,Plus,Check,Component,Undo2,X,Aperture,Diamond,Hexagon,CircleDot,CheckCheck,Activity,ArrowDownToLine,RotateCcw,Clock,Waypoints}
const $=s=>document.querySelector(s), all=s=>Array.from(document.querySelectorAll(s))
const icon=n=>createElement(icons[n]).outerHTML
all('[data-i]').forEach(el=>el.outerHTML=icon(el.dataset.i))
const escape=s=>String(s).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;')
const key=$('meta[name=genesis]').content
async function api(path,req) {
 const res=await fetch('/api/'+path,{method:req?'POST':'GET',headers:{'X-Genesis':key,'Content-Type':'application/json'},body:req?JSON.stringify(req):undefined})
 if(!res.ok) throw Error((await res.json()).error||'Oturum kapalı. GENESIS’i yeniden açın.')
 return path.startsWith('mesh')?res.arrayBuffer():res.json()
}
const send=req=>api('action',req)
const num=(v,d=2)=>v.toLocaleString('tr-TR',{minimumFractionDigits:d,maximumFractionDigits:d})
const row=(a,b,style='')=>`<div class="row"><span>${a}</span><strong class="${style}">${b}</strong></div>`
const time=t=>new Date(t*1000).toLocaleString('tr-TR',{day:'numeric',month:'short',hour:'2-digit',minute:'2-digit'})
let timer,state,selected='lens',preview=false,wire=false,explode=false,hidden=new Set(),busy=false
const current=()=>state.history.find(x=>x.id===state.v)
const part=()=>state.scene.parts.find(x=>x.id===selected)
function toast(s,warn=false){
 clearTimeout(timer);const x=$('#toast');x.className=warn?'warn':'';x.textContent=s;x.hidden=false
 timer=setTimeout(()=>x.hidden=true,warn?6500:3500)
}
async function run(label,fn){
 if(busy)return
 busy=true;const el=$('#busy');el.textContent=label;el.hidden=false;$('.workspace').inert=true;$('header').inert=true
 try{await fn()}catch(e){toast(e.message,true);$('#status').textContent='İşlem durdu'}
 finally{busy=false;el.hidden=true;$('.workspace').inert=false;$('header').inert=false}
}
const canvas=$('#view')
function createRenderer(){
 try{return new T.WebGLRenderer({canvas,alpha:true,antialias:true})}
 catch(err){$('#busy').textContent='3D görünüm için WebGL 2 gerekli.';throw err}
}
const renderer=createRenderer()
renderer.setPixelRatio(Math.min(2,devicePixelRatio));renderer.toneMapping=T.ACESFilmicToneMapping;renderer.toneMappingExposure=1.17
const world=new T.Scene(),camera=new T.PerspectiveCamera(29,1,1,2400)
camera.up.set(0,0,1)
const ctl=new OrbitControls(camera,canvas)
ctl.minDistance=26;ctl.maxDistance=750
const env=new RoomEnvironment(),gen=new T.PMREMGenerator(renderer)
world.environment=gen.fromScene(env,.035).texture
world.environmentIntensity=.82;env.dispose();gen.dispose()
for(const [c,x,y,z,p] of [[0xe1f5ff,2,-3,5,1.65],[0xffe1c4,-2,-2,1,1.2],[0xaad8ff,0,4,2,2.7],[0x82e9ff,2,-2,-1,.65]]){
 const light=new T.DirectionalLight(c,p);light.position.set(x,y,z);world.add(light)
}
const gird=new T.GridHelper(600,60,0x86a4bf,0x83a4bc)
gird.material.transparent=true;gird.material.opacity=.115;gird.rotation.x=Math.PI/2;gird.position.z=-24
world.add(gird)
const fade=document.createElement('canvas');fade.width=fade.height=256
const ctx=fade.getContext('2d'),grad=ctx.createRadialGradient(128,128,12,128,128,128)
for(const [k,a] of [[0,.95],[.47,.8],[.75,.34],[1,0]])grad.addColorStop(k,'rgba(1,5,11,'+a+')')
ctx.fillStyle=grad;ctx.fillRect(0,0,256,256)
const shadow=new T.Mesh(new T.PlaneGeometry(162,162),new T.MeshBasicMaterial({map:new T.CanvasTexture(fade),transparent:true,depthWrite:false}))
shadow.position.z=-23.95;world.add(shadow)
const meshes=new Map()
function addMeshes(buf){
 for(const m of meshes.values()){world.remove(m);m.geometry.dispose();m.material.forEach(t=>t.dispose())}
 meshes.clear()
 for(const p of state.scene.parts){
  const geo=new T.BufferGeometry(),array=new Float32Array(buf,p.start*24,p.tris*18),inter=new T.InterleavedBuffer(array,6)
  geo.setAttribute('position',new T.InterleavedBufferAttribute(inter,3,0))
  geo.setAttribute('normal',new T.InterleavedBufferAttribute(inter,3,3))
  let start=0
  const mats=p.groups.map((g,i)=>{
   geo.addGroup(start,g.count,i);start+=g.count
   const color=new T.Color(...g.color)
   return new T.MeshStandardMaterial({color,emissive:color,emissiveIntensity:g.glow,metalness:g.metal,roughness:Math.max(g.rough,.13),side:T.DoubleSide})
  })
  const mesh=new T.Mesh(geo,mats);mesh.name=p.id;meshes.set(p.id,mesh);world.add(mesh)
 }
}
function paint(){
 renderer.render(world,camera)
 const c=$('#axes').getContext('2d')
 c.clearRect(0,0,158,158)
 const rot=camera.quaternion.clone().invert()
 const axes=['X','Y','Z'].map((a,i)=>({v:new T.Vector3().setComponent(i,1).applyQuaternion(rot),a,color:['#fd8488','#9bdc82','#74b7ff'][i]}))
 for(const {v,a,color} of axes.sort((x,y)=>x.v.z-y.v.z)){
  let x=79+v.x*52,y=79-v.y*52
  c.strokeStyle=c.fillStyle=color;c.lineWidth=3;c.beginPath();c.moveTo(79,79);c.lineTo(x,y);c.stroke()
  c.beginPath();c.arc(x,y,14,0,7);c.fill();c.fillStyle='#142532';c.font='bold 17px Segoe UI';c.textAlign='center';c.fillText(a,x,y+6)
 }
}
function angle(cam){
 let dist=Math.max(cam==='top'?315:244,289/Math.max(.3,camera.aspect))+(explode?88:0)
 const z=explode?27:-3
 ctl.target.set(0,0,z)
 camera.position.set(...({top:[0,-.0001,1],front:[0,-1,.0001],persp:[.8,-1.5,1.24]}[cam])).normalize().multiplyScalar(dist).add(ctl.target)
 ctl.update();paint()
 all('[data-cam]').forEach(b=>b.classList.toggle('active',b.dataset.cam===cam))
}
let sized=false
new ResizeObserver(()=>{
 let w=canvas.parentElement.clientWidth,h=canvas.parentElement.clientHeight
 if(!w||!h)return
 renderer.setSize(w,h,false);camera.aspect=w/h;camera.updateProjectionMatrix()
 if(!sized){angle('persp');sized=true}
 paint()
}).observe(canvas.parentElement)
ctl.addEventListener('change',paint)
ctl.addEventListener('start',()=>all('[data-cam]').forEach(b=>b.classList.remove('active')))
all('[data-cam]').forEach(b=>b.onclick=()=>angle(b.dataset.cam))
$('#home').onclick=()=>angle('persp')
$('#wire').onclick=()=>{wire=!wire;updateView()}
$('#explode').onclick=()=>{explode=!explode;updateView();angle('persp')}
$('#full').onclick=()=>document.body.classList.toggle('wide')
window.addEventListener('keydown',e=>{if(e.key==='Escape'&&!$('#modal').open)document.body.classList.remove('wide')})
const delta=()=>Number($('#delta').value.trim().replace(',','.'))
function valid(){return Math.abs(delta())>=.001&&Math.abs(delta())<=20}
function updateView(){
 if(!state)return
 state.scene.parts.forEach((p,i)=>{
  const m=meshes.get(p.id)
  m.visible=!hidden.has(p.id)
  m.position.z=(explode?(10-i)*6:0)+(preview&&p.id===selected?delta():0)
  m.material.forEach((mat,j)=>{
   mat.wireframe=wire
   const g=p.groups[j]
   mat.emissive.setRGB(...g.color).multiplyScalar(g.glow)
   if(p.id===selected)mat.emissive.add(new T.Color(preview?0x056d59:0x022829))
   mat.emissiveIntensity=1
  })
 })
 $('#wire').classList.toggle('active',wire);$('#explode').classList.toggle('active',explode)
 const flag=$('#flag');flag.textContent=[explode?'Ayrık görünüm':'',preview?'Önizleme · Z '+num(delta(),3)+' mm':'',state.head!==state.v?'Arşiv · V'+state.v:''].filter(Boolean).join(' / ');flag.hidden=!flag.textContent
 paint()
}
let startPt
canvas.onpointerdown=e=>{startPt=[e.clientX,e.clientY]}
canvas.onpointerup=e=>{
 if(!startPt||e.button!==0||Math.hypot(e.clientX-startPt[0],e.clientY-startPt[1])>4)return
 const rect=canvas.getBoundingClientRect(),r=new T.Raycaster()
 r.setFromCamera({x:2*(e.clientX-rect.left)/rect.width-1,y:1-2*(e.clientY-rect.top)/rect.height},camera)
 const hit=r.intersectObjects([...meshes.values()].filter(m=>m.visible),false)[0];if(hit)select(hit.object.name)
}
const sym=id=>id==='lens'?'Aperture':id==='ring'||id==='dial'||id==='rim'?'CircleDot':id==='trim'||id==='indicators'?'Diamond':'Hexagon'
function tree(){
 const q=$('#filter').value.toLocaleLowerCase('tr-TR')
 $('#parts').innerHTML=state.scene.parts.filter(p=>p.label.toLocaleLowerCase('tr-TR').includes(q)).map(p=>`<div class="piece ${p.id===selected?'picked':''} ${hidden.has(p.id)?'invis':''}" data-gid="${escape(p.id)}" tabindex="0">${icon(sym(p.id))}<span>${escape(p.label)}</span><button title="Görünürlüğü değiştir">${icon(hidden.has(p.id)?'EyeOff':'Eye')}</button></div>`).join('')||'<small>Eşleşen parça yok.</small>'
 all('.piece').forEach(el=>{
  const g=el.dataset.gid
  el.onclick=()=>select(g);el.onkeydown=e=>{if(e.key==='Enter'&&e.target===el)select(g)}
  el.querySelector('button').onclick=e=>{e.stopPropagation();if(hidden.has(g))hidden.delete(g);else hidden.add(g);if(g===selected)preview=false;update()}
 })
}
function select(g){
 selected=g;preview=false;hidden.delete(g);update()
}
function update(){
 tree();updateView()
 const s=state.scene,p=part(),diff=p.max.map((v,i)=>v-p.min[i])
 $('#identity').innerHTML=`<div class="name">${icon(sym(p.id))} ${escape(p.label)}</div>`
 $('#dimensions').innerHTML=row('Köşe',num(p.n,0))+row('Üçgen',num(p.tris,0))+row('Boyut · mm',diff.map(x=>num(x,1)).join(' × '))
 $('#coords').innerHTML=p.min.map((x,i)=>`<span><b style="color:${['#fd8488','#9bdc82','#74b7ff'][i]}">${'XYZ'[i]}</b>${num((x+p.max[i])/2+(preview&&i===2?delta():0))}</span>`).join('')
 $('#coords').title='Dünya koordinatlarında sınır kutusu merkezi'
 $('#apply').disabled=!preview;$('#preview').disabled=!valid()||hidden.has(selected)
 $('#preview').innerHTML=icon(preview?'X':'Eye')+(preview?'Vazgeç':'Önizle')
 $('#hint').textContent=hidden.has(selected)?'Önce parçayı görünür yapın.':!valid()?'±0,001 ile ±20 mm arasında bir değer girin.':preview?'Yalnız görünüm değişti. Uygula yeni sürüm oluşturur.':'Önizlemeden sonra yeni sürüme kaydet.'
 const a=s.neighbor
 const dz=preview?delta()*(selected==='lens'?1:selected==='ring'?-1:0):0
 $('#neighbor').innerHTML='<small>İris merceği ↔ Mercek yatağı</small>'+row('Tepe farkı',num(a.height_mm+dz,3)+' mm')+row('Kesişen yüz çifti',preview?'Bekliyor':a.intersect_pairs,!preview&&!a.intersect_pairs?'good':'warn')
 const v=s.verification
 $('#checkarea').innerHTML=`<h3 class="good">${icon('CheckCheck')} ${v?'Hareket doğrulandı':'Sahne okundu'}</h3>`+(v?row('Z · '+escape(v.gid),num(v.actual_mm,4)+' mm')+row('En büyük hata',num(v.target.max_mm,7)+' mm'):'<small>Blender kaydı ve görünüm dosyasının özeti doğrulandı.</small>')
 $('#undo').disabled=!current().parent
}
$('#filter').oninput=tree;$('#showAll').onclick=()=>{hidden.clear();$('#filter').value='';update()}
$('#delta').oninput=()=>{preview=false;update()}
for(const [id,factor] of [['minus',-1],['plus',1]])$('#'+id).onclick=()=>{let val=delta();$('#delta').value=String(Math.round(1000*((Number.isFinite(val)?val:0)+factor*.1))/1000).replace('.',',');preview=false;update()}
$('#preview').onclick=()=>{preview=!preview;update()}
const branch=r=>r.branch==='main'?'Ana dal':r.branch.startsWith('experiment_')?'Deney':r.branch.startsWith('conflict')?'Çakışma':'İnceleme'
function item(r){return `<div class="item"><span class="tag">V${r.id}</span><span>${escape(r.note)}</span><small class="${r.branch==='main'?'':'warn'}">${r.branch==='main'?time(r.ts):branch(r)}</small></div>`}
let pair=[]
async function load(v,comparing=false){
 const next=await api('state'+(v?'?v='+v:'')),buf=await api('mesh?v='+next.v)
 state=next;preview=false;hidden.clear()
 if(!comparing)pair=[current().parent,state.v]
 if(!comparing)$('#filter').value=''
 $('#comparison').hidden=!pair[0]
 if(pair[0])['before','after'].forEach((id,i)=>{
  const b=$('#'+id)
  b.textContent=(i?'Sonra':'Önce')+' · V'+pair[i]
  b.classList.toggle('chosen',pair[i]===state.v)
  b.disabled=pair[i]===state.v
  b.onclick=()=>run('Sürüm okunuyor…',()=>load(pair[i],true))
 })
 addMeshes(buf)
 if(!meshes.has(selected))selected='lens'
 const p=state.scene.parts
 $('#stats').innerHTML=num(p.reduce((a,b)=>a+b.n,0),0)+' köşe<br>'+num(p.reduce((a,b)=>a+b.tris,0),0)+' üçgen'
 $('#count').textContent=p.length;$('#vers').textContent='V'+state.v;$('#blver').textContent=state.scene.blender
 $('#footv').textContent=branch(current())+' · V'+state.v
 $('#status').textContent='Ana sürüm V'+state.head+' · Yerel kayıt'
 $('#recent').innerHTML=state.history.slice(0,2).map(item).join('')
 update()
}
const modal=$('#modal'),article=$('article')
$('#close').onclick=()=>modal.close()
function dialog(title,body){
 $('#title').textContent=title;article.innerHTML=body
 if(!modal.open)modal.showModal()
 modal.scrollTop=0
}
async function commit(req){
 modal.close()
 await run('Blender’da işleniyor…',async()=>{
  const result=await send({...req,op:crypto.randomUUID()})
  await load(result.version)
  toast(result.branch==='main'?'V'+result.version+' kaydedildi.':branch(current())+' dalında korundu. Ana sürüm değişmedi.',result.branch!=='main')
 })
}
$('#apply').onclick=()=>{if(preview&&valid())commit({action:'move',gid:selected,delta:delta(),base:state.v})}
function restore(v){
 dialog('Sürümü geri yükle',`<p>V${v} içeriği, ana dalın V${state.head} sürümünden sonra yeni bir kayıt olarak eklenecek. Önceki düzenlemeler korunur.</p><div class="line"><button id="cancel">İptal</button><button id="agree" class="primary">V${v} sürümünü geri yükle</button></div>`)
 $('#cancel').onclick=()=>modal.close();$('#agree').onclick=()=>commit({action:'restore',target:v,base:state.head})
}
$('#undo').onclick=()=>restore(current().parent)
$('#open').onclick=()=>run('Çalışma kopyası hazırlanıyor…',async()=>{
 let x=await send({action:'checkout',v:state.v})
 toast('Ayrı kopya açılıyor · '+x.id.slice(0,8)+'. Kaydettikten sonra “Kopyayı al”ı seçin.')
})
async function copies(){
 const data=await api('state')
 dialog('Blender kopyaları',`<p>Blender’da açılan kopyayı <b>Ctrl + S</b> ile kaydedin. Kaydedilmiş bir kopyayı almak yeni bir sürüm oluşturur. Eski tabanlar ayrı dala gider.</p>`+(data.copies.map(c=>`<div class="item"><span class="tag">V${c.base}</span>${c.id.slice(0,8)}.blend<small>${time(c.ts)}</small><button data-copy="${c.id}">İçe al</button></div>`).join('')||'<p>Henüz kopya yok. Üst çubuktan “Blender’da aç”ı seçin.</p>'))
 all('[data-copy]').forEach((b,i)=>b.onclick=()=>commit({action:'import',base:data.copies[i].base,copy:b.dataset.copy}))
}
$('#import').onclick=()=>run('Kopyalar okunuyor…',copies)
async function history(){
 const data=await api('state')
 dialog('Sürüm geçmişi',`<p>Ana sürüm V${data.head} · Görüntülenen V${state.v}. Eski bir sürümü açmak ana dalı değiştirmez. O sürümdeki yeni işlemler ayrı dalda korunur.</p>`+
 data.history.map(r=>`<div class="result">${item(r)}<small>${branch(r)} · ${time(r.ts)} ${r.parent?' · Taban V'+r.parent:''}</small><div class="line"><button data-view="${r.id}">${icon('Eye')} Görüntüle</button><button data-recover="${r.id}" ${r.id===data.head?'disabled':''}>${icon('RotateCcw')} Geri yükle</button></div></div>`).join(''))
 all('[data-view]').forEach(b=>b.onclick=()=>{modal.close();run('Sürüm okunuyor…',()=>load(+b.dataset.view))})
 all('[data-recover]').forEach(b=>b.onclick=()=>restore(+b.dataset.recover))
}
const categories={decision:'Karar',example:'Örnek',blueprint:'Ana plan',note:'Not',evidence:'Kanıt'}
async function memory(){
 dialog('Proje hafızası',`<div class="tabs"><label class="search">${icon('Search')}<input id="q" maxlength="500" placeholder="Örn. Yapboz, Lale, topoloji"></label><button id="dec">Yalnız kararlar</button><button id="add">${icon('Plus')} Ekle</button></div><div id="results"></div>`)
 let mine=0
 async function search(){
  const token=++mine
  const hits=await api('search?q='+encodeURIComponent($('#q').value)+($('#dec').classList.contains('active')?'&only=1':''))
  if(!$('#results')||token!==mine)return
  $('#results').innerHTML=hits.map(h=>`<div class="result"><small>${categories[h.kind]} · ${escape(h.source)}</small><b>${escape(h.title)}</b><p>${escape(h.text)}</p></div>`).join('')||'<p>Eşleşen kayıt yok.</p>'
 }
 $('#q').oninput=search;$('#dec').onclick=()=>{$('#dec').classList.toggle('active');search()}
 $('#add').onclick=()=>{
  dialog('Hafızaya ekle',`<select id="kind"><option value="note">Not</option><option value="decision">Kullanıcı kararı</option></select><p>Yalnız açıkça onayladığınız bilgiler karar olarak kaydedilmelidir.</p><input id="nt" placeholder="Başlık" maxlength="150"><textarea id="nb" placeholder="Açıklama" maxlength="4000"></textarea><button class="primary" id="save">V${state.v} ile kaydet</button><p id="err"></p>`)
  $('#save').onclick=async()=>{
   $('#save').disabled=true
   try{await send({action:'note',kind:$('#kind').value,title:$('#nt').value,text:$('#nb').value,v:state.v});await memory()}catch(e){$('#err').textContent=e.message;$('#save').disabled=false}
  }
 }
 $('#q').focus();await search()
}
async function tests(){
 const v=state.scene.verification
 dialog('Doğrulama',`<h3>V${state.v} · Dosya bütünlüğü</h3><p>Blender, sahne özeti ve 3D görünüm dosyalarını kaydedilmiş SHA-256 değerleriyle karşılaştırır.</p><button id="verify">Dosyaları kontrol et</button><div id="hash"></div><h3>Sayısal doğrulama</h3>`+(v?row('Son hareket · Z',num(v.actual_mm,7)+' mm')+row('Hedef',num(v.expected_mm,3)+' mm')+row('Tolerans','0,001 mm')+row('Diğer parçalarda sapma',num(v.other_max_mm,7)+' mm')+row('Kontrol edilen köşe',v.target.n):'<p>Bu kayıtta hareket ölçümü yok. Sahne panelinde bir Z hareketini önizleyip uygulayın.</p>')+
 `<h3>Yerel yük testi</h3><p>1.024 ve 1.000.000 sentetik noktada temiz hareketi ve tek bir hatalı noktayı karşılaştırır. Gerçek sahneyi değiştirmez.</p><button id="bench">${icon('Activity')} Testi başlat</button><div id="res"></div>`)
 if(state.changes){
  const d=state.changes
  const names={positions:'konum',bounds:'sınırlar',topology:'topoloji',label:'ad'}
  const detail=d.changed.map(entry=>{
   const piece=state.scene.parts.find(p=>p.id===entry.id)
   const labels=entry.reasons.map(k=>names[k]).join(', ')
   return row(escape(piece.label),labels)+'<small>Merkez farkı (X / Y / Z) · '+entry.center_delta_mm.map(v=>num(v,4)).join(' / ')+' mm</small>'
  }).join('')
  article.insertAdjacentHTML('afterbegin','<h3>Geometri karşılaştırması · V'+current().parent+' → V'+state.v+'</h3>'+row('Değişen / değişmeyen',d.changed.length+' / '+d.unchanged.length)+detail)
 }
 $('#verify').onclick=async()=>{
  try{const r=await send({action:'check',v:state.v});$('#hash').innerHTML='<p class="good">Dosyalar eşleşiyor · SQLite '+escape(r.sqlite)+'</p><small>'+r.sha+'</small>'}catch(e){$('#hash').textContent=e.message}
 }
 $('#bench').onclick=async e=>{
  e.currentTarget.disabled=true
  try{const r=await send({action:'bench'});if($('#res'))$('#res').innerHTML=`<p class="${r.passed?'good':'warn'}">${r.passed?'İki deney de geçti':'Deneyi inceleyin'} · ${num(r.elapsed_ms,1)} ms</p>`+r.cases.map(c=>row(num(c.n,0)+' nokta',c.corrupted.bad_count+' hata · '+c.corrupted_bytes+' bayt')).join('')}catch(e){if($('#res'))$('#res').textContent=e.message}finally{if($('#bench'))$('#bench').disabled=false}
 }
}
function help(){
 dialog('GENESIS · İlk kullanım',`<h3>01 · İris düzeneği</h3><p>Soldan veya 3D görünümden parça seçin. Kamerayı sürükleyin. Sağ tuşla kaydırın ve tekerlekle yaklaşın. Tel kafes ve ayrık görünüm yalnız ekrandaki gösterimi değiştirir.</p><h3>02 · Bir parça taşıyın</h3><p>Örneğin merceği +0,4 mm hareket ettirin. Önizle seçiliyken Uygula, Blender dosyasını farklı bir sürüme yazar ve geri okur. Bu sürüm yalnız dünya Z ekseninde ötelemeyi destekler. Komşuluk testi yalnız mercek ve yatak yüzeyleri içindir. Kesişimler ayrı inceleme dalına alınır.</p><h3>03 · Blender ile çalışın</h3><p>Blender’da aç ile ayrı kopya oluşturun. Aynı parça kimliklerini koruyun. Uygulanmamış ölçek, dönüş, rig ve modifier desteklenmez. Ctrl+S sonrası Kopyayı al ile içe aktarın. Açık dosya sürekli izlenmez.</p><h3>04 · Kayıtlar</h3><p>Soldaki saat geçmişi, kitap proje hafızasını, tarama simgesi doğrulama panelini açar. Kullanıcı kararları örneklerden ayrıdır. Oturumu bitirmek için pencereyi kapatın.</p>`)
}
all('[data-page]').forEach(b=>b.onclick=()=>{
 const page=b.dataset.page
 if(page==='studio'){if(document.body.classList.contains('wide'))document.body.classList.remove('wide');else run('Ana sürüm açılıyor…',()=>load());return}
 run('Açılıyor…',({history,memory,tests,help})[page])
})
setInterval(()=>api('ping').catch(()=>{$('#link').textContent='Bağlantı koptu'}),15000)
import {installExperiments} from './experiments.js'
installExperiments({api,send,toast,run,getState:()=>state,reload:load})
run('Sahne okunuyor…',()=>load())
