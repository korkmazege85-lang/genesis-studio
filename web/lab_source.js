import './lab_source.css'
import {paired} from './paired.js'
import * as T from 'three'
import {GLTFLoader} from 'three/addons/loaders/GLTFLoader.js'
import {OrbitControls} from 'three/addons/controls/OrbitControls.js'
import {RoomEnvironment} from 'three/addons/environments/RoomEnvironment.js'
import {createElement,Boxes,ChevronRight,Aperture,Workflow,Globe,BookOpen,Plus,FolderOpen,Layers,Eye,EyeOff,Search,Box,ArrowUpRight,Palette,Circle,Pentagon,Bone,ScanFace,Focus,Scan,Maximize,Play,Pause,Camera,X,ShieldCheck,Diamond,Download,Move3d,Waypoints,FileBox,Check} from 'lucide'
const icons={Boxes,ChevronRight,Aperture,Workflow,Globe,BookOpen,Plus,FolderOpen,Layers,Eye,EyeOff,Search,Box,ArrowUpRight,Palette,Circle,Pentagon,Bone,ScanFace,Focus,Scan,Maximize,Play,Pause,Camera,X,ShieldCheck,Diamond,Download,Move3d,Waypoints,FileBox,Check}
const $=s=>document.querySelector(s), all=s=>Array.from(document.querySelectorAll(s))
const icon=n=>createElement(icons[n]).outerHTML
all('[data-ic]').forEach(i=>i.outerHTML=icon(i.dataset.ic))
const esc=s=>String(s??'').replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;').replaceAll("'","&#39;")
const fmt=(n,max=0)=>Number(n).toLocaleString('tr-TR',{maximumFractionDigits:max})
const mb=n=>fmt(n/1e6,1)+' MB'
const row=(label,value,style='')=>'<div class="pair"><span>'+esc(label)+'</span><strong class="'+style+'">'+esc(value)+'</strong></div>'
const sec=(title,body)=>'<div class="section">'+(title?'<h3>'+title+'</h3>':'')+body+'</div>'
const note=t=>'<div class="note">'+esc(t)+'</div>'
const opts=(items,selected)=>items.map(([id,v])=>'<option value="'+esc(id)+'" '+(String(id)===String(selected)?'selected':'')+'>'+esc(v)+'</option>').join('')
const key=$('[name=genesis]').content
async function api(path,data,binary=false){
 const upload=data instanceof File
 const headers={'X-Genesis':key}
 if(upload){headers['X-Filename']=encodeURIComponent(data.name);headers['X-Role']=$('#role').value}
 else if(data)headers['Content-Type']='application/json'
 const res=await fetch('/api/'+path,{headers,method:data?'POST':'GET',body:upload?data:data?JSON.stringify(data):undefined})
 if(!res.ok)throw Error((await res.json()).error||'Yerel oturumla bağlantı kurulamadı.')
 return binary?res.arrayBuffer():res.json()
}
const act=(a,fields={})=>api('action',{action:a,id:current?.id,...fields})
let timer,busy=false
function toast(msg){
 const t=$('#toast'); t.hidden=false;t.textContent=msg;clearTimeout(timer);timer=setTimeout(()=>t.hidden=true,5600)
}
function dialog(title,body){
 $('#title').textContent=title;$('#content').innerHTML=body
 if(!$('#dialog').open)$('#dialog').showModal()
}
const close=()=>$('#dialog').close()
$('#close').onclick=close
async function run(label,fn){
 if(busy)return
 busy=true
 const message=$('#busy');message.textContent=label;message.hidden=false
 $('.work').inert=$('header').inert=true
 try{await fn()}catch(e){
   console.error(e)
   if($('#dialog').open){
    const x=document.createElement('p');x.className='warn';x.textContent=e.message;$('#content').append(x)
   }else toast(e.message)
 }finally{busy=false;message.hidden=true;$('.work').inert=$('header').inert=false}
}
const nice=m=>m.name.replace(/_animated_-_.+$/i,'').replaceAll('_',' ').replace(/(^| )[a-z]/g,s=>s.toUpperCase())
const label=p=>{
 const raw=p.display.replace(/^MI_player_\d+_(alphard_|blackbird_)?/i,'').replace(/^\d+\s*\|\s*/,'').replaceAll('_',' ')
 const display=({face:'Yüz',eyelash:'Kaş ve kirpik',eyes:'Gözler',gaoguang:'Göz parıltısı','eye bantou':'Göz katmanı','hair 01':'Saç 01','hair 02':'Saç 02'})[raw]||(/^\d+$/.test(raw)?'Malzeme '+raw:raw)
 return display+(p.display.includes('|')?' · '+p.material:'')
}
const named=p=>(p.name+' '+p.material).toLowerCase()
const facePart=p=>/(?:^|[^\p{L}])(?:face|eyelash|brow|iris|eye|gaoguang|mouth|lip|yüz|göz|kirpik|ear|concha|helix)/u.test(named(p))
const isFace=p=>/(?:^|[^\p{L}])(?:face|yüz)/u.test(named(p))
const time=t=>new Date(t*1000).toLocaleString('tr-TR',{dateStyle:'short',timeStyle:'short'})
const canvas=$('#canvas'), scene=new T.Scene(),camera=new T.PerspectiveCamera(29,1,.01,1000)
const renderer=new T.WebGLRenderer({canvas,alpha:true,antialias:true,preserveDrawingBuffer:true})
renderer.setPixelRatio(Math.min(window.devicePixelRatio,1.7))
const env=new RoomEnvironment(),pm=new T.PMREMGenerator(renderer)
scene.environment=pm.fromScene(env,.04).texture
scene.environmentIntensity=.64
const keylight=new T.DirectionalLight(0xfff6ef,1.85)
keylight.position.set(-3,6,5);scene.add(keylight,new T.HemisphereLight(0xf2f8ff,0xcca8a4,.51))
const rim=new T.DirectionalLight(0x9bd3ff,1.45);rim.position.set(2,3,-2);scene.add(rim)
const orbit=new OrbitControls(camera,canvas),ray=new T.Raycaster()
const clay=new T.MeshStandardMaterial({color:0xcacfd9,roughness:.64,metalness:.08,side:T.DoubleSide})
const wire=new T.MeshBasicMaterial({color:0x92e5d3,wireframe:true,side:T.DoubleSide})
const ghost=new T.MeshBasicMaterial({color:0x74b3c9,transparent:true,opacity:.18,depthWrite:false})
const mark=new T.Mesh(new T.SphereGeometry(1,16,12),new T.MeshBasicMaterial({color:0xff9e4e,depthTest:false}))
mark.renderOrder=10;scene.add(mark);mark.visible=false
let items=[],current,report,selected,tab='probe',parts=[],model,mixer,duration=0,playing=false,skeleton,clip=-1
let mode='color',scope='',hidden=new Set(),pin=null,lastPin=null,dirty=true,prev=0,worldSpan=1,focusBox,compareId
const part=()=>parts.find(p=>p.id===selected)
let meshes=[]
let heat
const weightMat=new T.MeshBasicMaterial({vertexColors:true,side:T.DoubleSide})
function clearHeat(){
 if(!heat)return
 const {obj,before}=heat
 obj.geometry.dispose();obj.geometry=before;obj.material=obj.userData.original
 heat=null;dirty=true
 if($('#probeWeight')){$('#probeWeight').value='';$('#scale').hidden=true}
}
function weightPicker(){
 const obj=meshes.find(m=>m.userData.part.id===selected&&m.skeleton&&m.geometry.getAttribute('skinWeight'))
 if(!obj||!$('#probeWeight'))return
 const g=obj.geometry,j=g.getAttribute('skinIndex'),w=g.getAttribute('skinWeight')
 const slots=new Set()
 for(let i=0;i<w.count;i++)for(let k=0;k<4;k++)if(w.getComponent(i,k)>0)slots.add(j.getComponent(i,k))
 const pick=$('#probeWeight')
 pick.innerHTML=opts([['','Ağırlık haritası kapalı'],...[...slots].sort((x,y)=>x-y).map(s=>[s,obj.skeleton.bones[s]?.name||'Eklem '+s])],'')
 pick.onchange=()=>{
   const val=pick.value
   clearHeat();mode='color';styleScene();pick.value=val
   if(val==='')return
   hidden.delete(selected);if(scope==='face'&&!facePart(part()))scope=''
   obj.visible=true;tree()
   const scale=[0x20314d,0x3464b0,0x36d8c2,0xf5d572,0xf56442].map(c=>new T.Color(c))
   const out=new Float32Array(w.count*3),color=new T.Color()
   let total=0
   for(let i=0;i<w.count;i++){
     let value=0
     for(let k=0;k<4;k++)if(j.getComponent(i,k)===+val)value+=w.getComponent(i,k)
     if(value>0)total++
     const p=Math.min(4,value*4),a=Math.min(3,Math.floor(p))
     color.copy(scale[a]).lerp(scale[a+1],p-a).toArray(out,i*3)
   }
   heat={obj,before:g};obj.geometry=g.clone()
   obj.geometry.setAttribute('color',new T.BufferAttribute(out,3))
   obj.material=weightMat;dirty=true
   $('#scale').hidden=false;$('#scaleText').textContent='0 → %100 · '+fmt(total)+' nokta · İlk 4 bağ'
 }
}
const visible=p=>!hidden.has(p.id) && (scope==='face'?facePart(p):scope==='single'?p.id===selected:true)
function styleScene(){
 clearHeat()
 meshes.forEach(o=>{
   o.visible=visible(o.userData.part)
   o.material=mode==='wire'?wire:mode==='clay'?clay:mode==='skeleton'?ghost:o.userData.original
 })
 if(skeleton)skeleton.visible=mode==='skeleton'
 all('[data-mode]').forEach(b=>b.classList.toggle('on',b.dataset.mode===mode))
 $('#isolate').classList.toggle('on',scope==='single');$('#face').classList.toggle('on',scope==='face')
 dirty=true
}
function draw(t){
 const dt=Math.min(.12,(t-prev)/1000);prev=t
 if(playing&&mixer){
   mixer.update(dt)
   $('#scrub').value=mixer.time%duration;showtime()
   dirty=true
 }
 if(dirty){
   if(pin&&pin.object.visible){
     mark.visible=true; pin.object.getVertexPosition(pin.index,mark.position);pin.object.localToWorld(mark.position)
     mark.scale.setScalar(camera.position.distanceTo(orbit.target)*.0031)
   }else mark.visible=false
   renderer.render(scene,camera);dirty=false
 }
 requestAnimationFrame(draw)
}
requestAnimationFrame(draw)
orbit.addEventListener('change',()=>{dirty=true;all('[data-angle]').forEach(b=>b.classList.remove('on'))})
new ResizeObserver(()=>{
 const w=canvas.clientWidth,h=canvas.clientHeight
 if(!h||!w)return
 renderer.setSize(w,h,false);camera.aspect=w/h;camera.updateProjectionMatrix();dirty=true
}).observe($('#stage'))
function frame(angle='0',reset=true){
 if(!model)return
 model.updateMatrixWorld(true)
 if(reset||!focusBox){
   const box=new T.Box3()
   meshes.filter(m=>m.visible).forEach(m=>box.expandByObject(m,true))
   if(box.isEmpty())return
   focusBox=box
 }
 const size=focusBox.getSize(new T.Vector3()),ctr=focusBox.getCenter(new T.Vector3())
 const r=angle==='top'?0:Number(angle)*Math.PI/180, top=angle==='top'
 const width=top?size.x:Math.abs(Math.cos(r))*size.x+Math.abs(Math.sin(r))*size.z
 const height=top?size.z:size.y
 const span=Math.max(width/camera.aspect,height,1e-5)
 const depth=top?size.y:Math.abs(Math.sin(r))*size.x+Math.abs(Math.cos(r))*size.z
 const distance=span*2.38+.29*depth
 if(scope===''&&!hidden.size)worldSpan=span
 camera.near=distance/140;camera.far=Math.max(worldSpan,span)*110
 camera.position.copy(ctr).addScaledVector(top?new T.Vector3(0,1,.0001):new T.Vector3(Math.sin(r),.025,Math.cos(r)).normalize(),distance)
 camera.updateProjectionMatrix();orbit.target.copy(ctr);orbit.minDistance=distance*.012;orbit.maxDistance=camera.far/3;orbit.update()
 all('[data-angle]').forEach(b=>b.classList.toggle('on',b.dataset.angle===angle));dirty=true
}
function clearPin(){revertPreview();pin=lastPin=null;dirty=true}
function focus(s){
 clearPin();hidden.clear();scope=s
 if(s==='face')selected=(parts.find(isFace)||parts.find(facePart)||part()).id
 styleScene();frame();tree();panel()
}
$('#home').onclick=()=>focus('')
$('#reset').onclick=()=>focus('')
$('#face').onclick=()=>focus(scope==='face'?'':'face')
$('#isolate').onclick=()=>focus(scope==='single'?'':'single')
$('#maximize').onclick=()=>document.body.classList.toggle('wide')
all('[data-angle]').forEach(b=>b.onclick=()=>frame(b.dataset.angle,false))
all('[data-mode]').forEach(b=>b.onclick=()=>{mode=b.dataset.mode;styleScene()})
function dispose(){
 if(!model)return
 clearHeat()
 revertPreview()
 scene.remove(model);mixer?.stopAllAction();mixer=null
 if(skeleton){scene.remove(skeleton);skeleton.dispose();skeleton=null}
 const resources=new Set()
 for(const m of meshes){resources.add(m.geometry);resources.add(m.userData.original);if(m.skeleton)resources.add(m.skeleton)}
 resources.forEach(r=>{for(const v of Object.values(r))if(v?.isTexture){v.source?.data?.close?.();v.dispose()}r.dispose()})
 model=null;meshes=[]
}
function pause(){playing=false;$('#play').innerHTML=icon('Play')}
function showtime(){$('#duration').textContent=duration?fmt(+$('#scrub').value,2)+' / '+fmt(duration,2)+' sn':'Statik'}
async function openItem(k,anim=-1,keep=false){
 pause()
 const [data,blob]=await Promise.all([api('lab/report?id='+k),api('lab/model?id='+k+'&clip='+anim,null,true)])
 const gltf=await new GLTFLoader().parseAsync(blob,'')
 const mapped=[]
 gltf.scene.traverse(o=>{
   if(!o.isMesh)return
   const link=gltf.parser.associations.get(o)||{}
   const id=link.meshes+'.'+(link.primitives??0)
   const entry=data.parts.find(p=>p.id===id)
   if(!entry)throw Error('Parça eşleşmedi · '+id)
   o.userData={part:entry,original:o.material};o.frustumCulled=false;mapped.push(o)
 })
 if(!mapped.length)throw Error('Görünen yüzey bulunamadı.')
 dispose();clearPin()
 report=data;current=data.meta;parts=data.parts;model=gltf.scene;meshes=mapped;scene.add(model);clip=anim
 if(!keep){mode='color';scope='';hidden.clear();selected=(parts.find(isFace)||parts[0]).id;tab='probe';$('#query').value=''}
 if(!part())selected=parts[0].id
 localStorage.setItem('last',k)
 duration=gltf.animations[0]?.duration||0
 if(duration>0){
   mixer=new T.AnimationMixer(model);mixer.clipAction(gltf.animations[0]).play();mixer.setTime(0)
 }
 model.updateMatrixWorld(true)
 if(report.joints){skeleton=new T.SkeletonHelper(model);skeleton.material.depthTest=false;skeleton.renderOrder=4;scene.add(skeleton)}
 $('#clips').innerHTML=opts([[-1,'Temel poz'],...report.clips.map((c,i)=>[i,'Klip '+(i+1)+' · '+fmt(c.duration,2)+' sn'])],anim)
 $('#scrub').max=duration||1;$('#scrub').value=0
 $('#play').disabled=$('#scrub').disabled=!duration;$('#clips').disabled=!report.clips.length
 $('#clipnote').textContent=anim<0?(report.clips.length?report.clips.length+' kayıtlı klip · Oynatmak için listeden seç.':'Sabit geometri · Bu önizlemede hareket kaydı yok.'):(duration?'Klip '+(anim+1)+' · '+report.clips[anim].varyingNodes+' değişen düğüm · '+(report.clips[anim].weightKeys?'Şekil ağırlıkları var':'Şekil ağırlıkları etkin değil'):'Bu klipte oynatılabilir kanal bulunamadı.')
 $('#empty').hidden=true;all('#stage .cluster button,#reset,#capture').forEach(b=>b.disabled=false);$('#face').disabled=!parts.some(facePart)
 $('#isolate').disabled=$('#blender').disabled=false
 $('[data-mode=skeleton]').disabled=!report.joints
 $('#identity').innerHTML='<b>'+esc(nice(current))+'</b><small>'+fmt(current.vertices)+' nokta · '+fmt(current.triangles)+' üçgen</small>'
 $('#size').textContent=mb(current.bytes)+' → '+mb(current.previewBytes)+' önizleme'
 showtime();styleScene();tree();panel();if(!keep)frame()
}
$('#clips').onchange=e=>run('Klip hazırlanıyor…',async()=>{
 try{await openItem(current.id,Number(e.target.value),true); if(duration)$('#play').click()}catch(err){$('#clips').value=clip;throw err}
})
$('#play').onclick=()=>{if(playing)pause();else if(mixer){clearPin();panel();playing=true;$('#play').innerHTML=icon('Pause')}}
$('#scrub').oninput=e=>{pause();if(pin){clearPin();panel()}mixer?.setTime(Math.min(duration-.00001,+e.target.value));showtime();dirty=true}
function download(data,name){
 const link=document.createElement('a');link.href=URL.createObjectURL(data);link.download=name;link.click();setTimeout(()=>URL.revokeObjectURL(link.href),10000)
}
$('#capture').onclick=()=>{
 if(!model)return
 pause()
 dialog('Görünümü kaydet',note('Seçili yüzeyleri ve geçerli pozu kullanır. Dokuz görünüm aynı ölçekte, ortografik kamerayla çizilir.')+
  '<div class="line"><button id="singleView">Şu anki açı</button><button class="primary" id="angles">Dokuz açı</button></div>')
 $('#singleView').onclick=()=>{close();renderer.render(scene,camera);canvas.toBlob(blob=>download(blob,nice(current)+'-'+mode+'.png'))}
 $('#angles').onclick=()=>{close();run('Dokuz açı çiziliyor…',sheet)}
}
async function sheet(){
 model.updateMatrixWorld(true)
 const box=new T.Box3()
 meshes.filter(m=>m.visible).forEach(m=>box.expandByObject(m,true))
 if(box.isEmpty())throw Error('En az bir yüzey gösterin.')
 const center=box.getCenter(new T.Vector3()),size=box.getSize(new T.Vector3())
 const span=Math.max(size.y,Math.hypot(size.x,size.z),1e-5)*1.12
 const cam=new T.OrthographicCamera(-span/2,span/2,span/2,-span/2,.01*span,8*span)
 const tile=544,margin=20,W=tile*3+margin*4,H=W+106
 const origSize=renderer.getSize(new T.Vector2()),ratio=renderer.getPixelRatio()
 const paper=document.createElement('canvas');paper.width=W;paper.height=H
 const ctx=paper.getContext('2d'),title=nice(current),shot=clip===-1?'Temel poz':'Klip '+(clip+1)+'  /  '+fmt(mixer?.time%duration||0,4)+' sn'
 ctx.fillStyle='#10151b';ctx.fillRect(0,0,W,H)
 ctx.fillStyle='#77eacc';ctx.font='bold 20px Segoe UI';ctx.fillText('GENESIS    /    09',margin,38)
 ctx.fillStyle='#f2f8ff';ctx.font='600 29px Segoe UI';ctx.fillText(title,margin,78,840)
 ctx.font='19px Consolas';ctx.fillStyle='#b5c8d9';ctx.textAlign='right'
 ctx.fillText(shot+'    /    '+current.sha.slice(0,14),W-margin,42)
 ctx.fillText((preview?'Geçici düzenleme    /    ':'')+fmt(meshes.filter(m=>m.visible).length)+' yüzey    /    '+mode,W-margin,78)
 ctx.textAlign='left'
 const background=scene.background,marker=mark.visible
 try{
   renderer.setPixelRatio(1);renderer.setSize(tile,tile,false)
   scene.background=new T.Color(0x293647)
   mark.visible=false
   for(let i=0;i<9;i++){
    const x=margin+(i%3)*(tile+margin),y=106+margin+Math.floor(i/3)*(tile+margin)
    const a=i*Math.PI/4
    cam.up.set(0,i===8?0:1,i===8?-1:0)
    cam.position.copy(center).addScaledVector(i===8?new T.Vector3(0,1,0):new T.Vector3(Math.sin(a),0,Math.cos(a)),3*span)
    cam.lookAt(center);renderer.render(scene,cam)
    ctx.drawImage(canvas,x,y,tile,tile)
    ctx.fillStyle='#c9ffed';ctx.font='18px Consolas';ctx.fillText(i===8?'Üst':i*45+'°',x+17,y+31)
   }
 }finally{
    scene.background=background;mark.visible=marker
    renderer.setPixelRatio(ratio);renderer.setSize(origSize.x,origSize.y,false);dirty=true
 }
 const result=await new Promise(resolve=>paper.toBlob(resolve,'image/png'))
 if(!result)throw Error('Görüntü kaydedilemedi.')
 download(result,title+'-'+mode+'-9.png')
}
let press=null
canvas.addEventListener('pointerdown',e=>press=[e.clientX,e.clientY])
canvas.addEventListener('pointerup',e=>{
 if(!model||!press||e.button!==0||Math.hypot(e.clientX-press[0],e.clientY-press[1])>4)return
 if(preview){revertPreview();toast('Önizleme kapatıldı. Yeni bir nokta seçebilirsin.');return}
 const r=canvas.getBoundingClientRect()
 ray.setFromCamera({x:(e.clientX-r.x)*2/r.width-1,y:1-(e.clientY-r.y)*2/r.height},camera)
 const hit=ray.intersectObjects(meshes.filter(o=>o.visible),false)[0]
 if(!hit)return
 pause()
 const p=hit.object.userData.part
 let best=Infinity,point
 for(const i of [hit.face.a,hit.face.b,hit.face.c]){
   const v=hit.object.getVertexPosition(i,new T.Vector3()).applyMatrix4(hit.object.matrixWorld)
   const dist=v.distanceTo(hit.point)
   if(dist<best){best=dist;point={index:i,world:v,object:hit.object,time:mixer?mixer.time%duration:0}}
 }
 lastPin=pin;pin=point;selected=p.id;dirty=true;tree();panel()
 if(tab==='probe')$('#panel').scrollTop=0
})
function tree(){
 $('#qty').textContent=items.length+' model'
 $('#models').innerHTML=items.map(m=>'<button class="asset '+(current?.id===m.id?'selected':'')+'" data-model="'+m.id+'">'+icon(m.role==='project'?'FileBox':'Diamond')+'<span><b>'+esc(nice(m))+'</b><small>'+(m.role==='project'?'Proje':'Referans')+' · '+esc(m.ext.slice(1).toUpperCase())+(m.parent?' · Dal':'')+'</small></span>'+icon('ChevronRight')+'</button>').join('')
 all('[data-model]').forEach(b=>b.onclick=()=>run('Model yükleniyor…',()=>openItem(b.dataset.model)))
 const term=$('#query').value.trim().toLowerCase()
 const aliases={'göz':'eye|iris','goz':'eye|iris','yüz':'face','yuz':'face','saç':'hair|indigo','sac':'hair|indigo','kirpik':'eyelash','ağız':'mouth|lip','dudak':'lip'}
 $('#parts').innerHTML=parts.filter(p=>named(p).includes(term)||label(p).toLowerCase().includes(term)||aliases[term]?.split('|').some(a=>new RegExp('(?:^|[^a-z])'+a,'i').test(named(p)))).map(p=>
 '<div class="part '+(selected===p.id?'selected ':'')+(visible(p)?'':'muted')+'" data-part="'+p.id+'">'+icon('Pentagon')+'<span tabindex="0" role="button" title="'+esc(p.name+' · '+p.material)+'">'+esc(label(p))+'</span><button class="icon" title="Görünürlüğü değiştir">'+icon(visible(p)?'Eye':'EyeOff')+'</button></div>').join('')||note('Eşleşen yüzey yok.')
 all('[data-part]').forEach(b=>{
   const id=b.dataset.part
   b.querySelector('button').onclick=()=>{
     const p=parts.find(p=>p.id===id)
     if(scope==='single'||(scope==='face'&&!facePart(p)))scope=''
     if(hidden.has(id))hidden.delete(id);else hidden.add(id)
     if(meshes.every(m=>!visible(m.userData.part)))hidden.delete(id)
     styleScene();tree()
   }
   const span=b.querySelector('span')
   span.onkeydown=e=>{if(e.key==='Enter')span.click()}
   span.onclick=()=>{
      selected=id;clearPin();hidden.delete(id)
      if(scope==='face'&&!facePart(part()))scope=''
      styleScene();tree();panel();$('#panel').scrollTop=0
      if(scope==='single')frame()
   }
 })
}
$('#query').oninput=tree

function panel(){
 clearHeat()
 revertPreview()
 if(!current)return
 all('[data-tab]').forEach(b=>b.classList.toggle('on',b.dataset.tab===tab))
 const area=$('#panel'),p=part(),t=p.topology
 const heading=sec('','<span class="tag">'+esc(p.id)+' · '+(current.role==='project'?'PROJE':'REFERANS')+'</span><div class="detail">'+esc(label(p))+'</div><small>'+esc(p.material||p.name)+'</small>')
 const scalePoint=n=>report.converted?fmt(n*1000,4)+' mm':fmt(n,8)
 const point=pin?sec('Nokta #'+pin.index, ['X','Y','Z'].map((axis,i)=>row(axis,scalePoint(pin.world.getComponent(i)))).join('')+
  (lastPin?row('Son iki nokta',scalePoint(pin.world.distanceTo(lastPin.world)),'hi'):'')+
  note(report.converted?'Dünya koordinatları · Blender ölçeği':'glTF dünya birimi · Boyutlar aktarım ölçeğine bağlıdır.')+'<div class="line"><button id="region">Komşular ve ağırlıklar</button></div>'+
  (clip>=0&&duration?'<div class="line"><button id="sample">Kareyi ölç</button></div><div id="pose"></div>':'')):''
 const summary=sec('Model özeti',row('Yüzey',parts.length)+row('İskelet eklemi',report.joints)+row('Klip',report.clips.length)+row('Malzeme / Görsel',report.materials+' / '+report.images)+
 (report.converted?note('Blender sahnesinin sabit kare dönüşümü. İskelet ve animasyon sayıları önizlemeye ait.')+'<div class="line"><button id="blendScan">Blender kaynağını tara</button></div><div id="blendResult"></div>':'')+
 '<div class="line"><button id="proof">'+icon('ShieldCheck')+'Denetle</button><button id="export">'+icon('Download')+'Kaynak</button></div>')
 if(tab==='probe'){
  area.innerHTML=heading+point+sec('Topoloji',row('Nokta',fmt(t.vertices),'hi')+row('Üçgen',fmt(t.triangles))+row('Kenar',fmt(t.edges))+
   row('Bağımsız ada',fmt(t.components))+row('Açık kenar',fmt(t.boundaryEdges))+row('Birleştirme sonrası',fmt(t.weldedBoundaryEdges))+
   row('İkiden çok yüzlü kenar',fmt(t.nonManifoldEdges))+row('Sıfır alan / tekrar',fmt(t.degenerates))+
   '<details><summary>Ölçümleri yorumla</summary>'+note('İndeksli yüzeyde UV dikişleri açık kenar sayısını artırabilir. Yakın konumlar 10⁻⁶ yerel birim hassasiyetinde eşleştirilir. Tek bir ölçüm kusuru kanıtlamaz.')+row('Tekrarlı konum',fmt(t.splitVertices))+row('Kullanılmayan nokta',fmt(t.unused))+'</details>')+
   sec('Yapı ve hareket',row('UV kanalı',p.uv)+row('Renk kaynağı',[p.color?'Nokta':'',p.texture?'Doku':''].filter(Boolean).join(' + ')||'Malzeme')+row('Ağırlık alan eklem',p.joints)+row('Anahtarı değişen',p.driven)+
   (p.boneNames.length?'<select aria-label="Eklem ağırlıklarını göster" id="probeWeight"></select><div id="scale" hidden><div class="legend"></div><small id="scaleText"></small></div><details><summary>Eklem adları</summary>'+p.boneNames.map(n=>'<div>'+esc(n)+'</div>').join('')+'</details>':'')+
   row('Şekil yuvası',p.morph.count)+
   (p.morph.count?row('Sıfır dışı fark',p.morph.moving)+(p.morph.uniform&&p.morph.count>1?note('Konum farkları tolerans içinde aynı. Her yuva ayrı bir mimik anlamına gelmez.'):'')+
   note(report.clips.some(c=>c.weightKeys)?'Modelde sıfırdan farklı ağırlık anahtarı var.':'Kliplerde etkin şekil ağırlığı bulunmadı.'):'') )+
   sec('Yüzey teması','<select id="other" aria-label="İkinci yüzey">'+opts(parts.filter(o=>o!==p).map(o=>[o.id,label(o)]),parts.find(o=>o!==p&&/eyes$|iris/i.test(named(o)))?.id)+'</select><div class="line"><button id="contact" '+(parts.length<2?'disabled':'')+'>Temel pozda tara</button></div><div id="pairs"></div>')+summary
  weightPicker()
  if($('#blendScan'))$('#blendScan').onclick=()=>run('Blender asıl sahneyi inceliyor…',async()=>{
   const payload={part:p.id}
   const r=await act('lab_blend',payload)
   const box=$('#blendResult')
   box.innerHTML=note(r.detail)
   recordButton(box,'lab_blend',payload)
  })
  $('#contact').onclick=()=>run('Üçgen çiftleri taranıyor…',async()=>{
    const payload={part:p.id,other:$('#other').value}
    const r=await act('lab_contact',payload)
    $('#pairs').innerHTML=row('Temas çifti',fmt(r.overlapPairs),'hi')+row('Süre',fmt(r.elapsedMs,1)+' ms')+note(r.warning)+(r.examples.length?'<details><summary>Örnek yüz çiftleri</summary>'+r.examples.map(e=>'<div>'+e.join(' ↔ ')+'</div>').join('')+'</details>':'')
    recordButton($('#pairs'),'lab_contact',payload)
  })
  $('#other').onchange=()=>$('#pairs').replaceChildren()
  $('#proof').onclick=()=>run('Bütünlük doğrulanıyor…',async()=>{
   const r=await act('lab_check')
   dialog('Denetim · '+nice(current),'<p class="hi">Dosya özetleri doğrulandı.</p><small>'+esc(r.sha)+'</small>'+note(report.converted?'Ölçümler Blender’ın sabit karesinden alınmıştır.':'Ölçümler asıl GLB üzerinde yapıldı.')+
    (r.review||[]).map(x=>sec(esc(x.title),esc(x.evidence)+note(x.next))).join('')+
    (report.preview.limitations||[]).map(note).join('')+'<div class="line"><button id="saveReport">JSON raporu indir</button></div>')
   $('#saveReport').onclick=()=>download(new Blob([JSON.stringify({...report,review:r.review},null,2)],{type:'application/json'}),nice(current)+'.json')
  })
  $('#export').onclick=()=>run('Kaynak hazırlanıyor…',async()=>download(new Blob([await api('lab/original?id='+current.id,null,true)]),current.name+current.ext))
 }else if(tab==='edit'){
  const editable=current.role==='project'&&!report.skins&&!report.clips.length&&!p.morph.count
  area.innerHTML=heading+point+sec('Bölgesel düzenleme',editable?
    note('Modelde bir noktaya tıkla. Yakın noktalar mesafeye göre yumuşak biçimde taşınır. Ayrı GLB sürümü oluşturulur.')+
    '<label class="label">Eksen</label><select id="axis"><option>X</option><option>Y</option><option selected>Z</option></select>'+
    '<label class="label">Hareket · mm</label><input id="delta" type="number" value="0.4" step="0.1" min="-30" max="30">'+
    '<label class="label">Etki yarıçapı · mm</label><input id="radius" type="number" value="8" step="1" min=".05" max="400">'+
    '<div class="line"><button id="simulate" '+(!pin?'disabled':'')+'>Önizle</button><button id="cancel" disabled>Vazgeç</button></div><div id="count"></div>'+
    '<div class="line"><button class="primary" id="apply" '+(!pin?'disabled':'')+'>Yeni dalda uygula</button></div>'+note('Yalnız seçili yüzey etkilenir. Kaynak Blender dosyası ve eski sürüm korunur.'):
    note(current.role==='reference'?'Bu kayıt salt okunur referans. Düzenlemek istediğin kendi modelini proje olarak ekle.':'İskeletli, şekil anahtarlı veya hareketli projeleri Blender kopyasında düzenle.'))+
    sec('Sürüm geçmişi',note('Bir sürümü seçip düzenleyerek yeni bir dal açabilirsin.')+historyHTML())+summary.replace(/<div class="line".*/,'</div>')
  if($('#simulate')){
   $('#simulate').onclick=()=>{try{simulate()}catch(e){toast(e.message)}}
   $('#cancel').onclick=revertPreview
   for(const id of ['#axis','#radius','#delta'])$(id).oninput=()=>{if(preview)$('#simulate').click()}
  }
  if($('#apply'))$('#apply').onclick=()=>run('Yeni dal oluşturuluyor ve doğrulanıyor…',async()=>{
    revertPreview()
    const r=await act('lab_move',{part:p.id,vertex:pin.index,axis:$('#axis').value,delta:$('#delta').valueAsNumber,radius:$('#radius').valueAsNumber,op:crypto.randomUUID()})
    items=await api('lab/list');compareId=current.id
    await openItem(r.item.id,-1,true)
    toast(fmt(r.measurement.vertices)+' nokta · '+fmt(r.measurement.actualMm,5)+' mm · Yeni dal doğrulandı.')
  })
  all('[data-revision]').forEach(b=>b.onclick=()=>run('Sürüm açılıyor…',()=>openItem(b.dataset.revision)))
 }else{
  const others=items.filter(m=>m.id!==current.id)
  if(!others.some(m=>m.id===compareId))compareId=current.parent||others[0]?.id
  area.innerHTML=heading+sec('Model karşılaştırması',others.length?
   '<select id="compare" aria-label="Karşılaştırılacak model">'+opts(others.map(o=>[o.id,nice(o)+' · '+o.id.slice(0,5)]),compareId)+'</select><div id="comp"></div>':note('Karşılaştırmak için ikinci bir model ekleyin.'))
  if(others.length){
   $('#compare').onchange=()=>{compareId=$('#compare').value;compareModels(p)}
   compareModels(p)
  }
 }
 if($('#region'))$('#region').onclick=()=>run('Komşuluk okunuyor…',async()=>{
   const r=await act('lab_region',{part:p.id,vertex:pin.index})
   dialog('Birinci halka · #'+r.vertex,row('Bağlı yüz',r.faces)+row('Komşu nokta',r.adjacentCount)+
      (r.rawUV?row('UV 0 · ham',r.rawUV.map(x=>fmt(x,5)).join(' / ')):'')+
      (r.weights?.length?sec('Kemik etkileri',r.weights.map(x=>row(x.name,'% '+fmt(x.weight*100,3),'hi')).join('')):'')+
      note('Kaynakta yerel XYZ · ilk 12 komşu · temel poz')+
      row('#'+r.vertex,r.local.map(x=>fmt(x,6)).join(' / '),'hi')+r.adjacent.map(q=>row('#'+q.index,q.local.map(x=>fmt(x,6)).join(' / '))).join(''))
 })
 if($('#sample'))$('#sample').onclick=()=>run('Klipten konum hesaplanıyor…',async()=>{
   const payload={part:p.id,vertex:pin.index,clip,t:pin.time}
   const r=await act('lab_pose',payload)
   const diff=pin.world.distanceTo(new T.Vector3(...r.world))
   $('#pose').innerHTML=row('Klip / Zaman',(clip+1)+' / '+fmt(r.time,4)+' sn')+row('Temel pozdan fark',fmt(r.distance,8),'hi')+row('3B görünümle fark',fmt(diff,9))+note(r.warning)
   recordButton($('#pose'),'lab_pose',payload)
 })
}
function recordButton(parent,action,payload){
 const div=document.createElement('div');div.className='line'
 const b=document.createElement('button');b.textContent='Kanıtı hafızaya ekle'
 div.append(b);parent.append(div)
 b.onclick=()=>run('Kaynak doğrulanıyor…',async()=>{
   await act(action,{...payload,save:true})
   b.textContent='Kanıt kaydedildi';b.disabled=true
 })
}
let preview
function revertPreview(){
 if(!preview)return
 const {object,original}=preview
 object.geometry.dispose();object.geometry=original
 preview=null;dirty=true
 if($('#count'))$('#count').replaceChildren()
 if($('#cancel'))$('#cancel').disabled=true
}
function simulate(){
 revertPreview()
 if(!pin)return
 const axis='XYZ'.indexOf($('#axis').value),delta=$('#delta').valueAsNumber,radius=$('#radius').valueAsNumber
 if(!(Math.abs(delta)>=.001&&Math.abs(delta)<=30&&radius>=.05&&radius<=400))throw Error('Kaydırma 0,001–30 mm, etki yarıçapı 0,05–400 mm olmalı.')
 const object=pin.object,original=object.geometry
 const q=object.matrixWorld.elements
 if([0,1,2,4,5,6,8,9,10].some(i=>Math.abs(q[i]-(i%5===0?1:0))>1e-6))throw Error('Önce Blender’da dönüş ve ölçeği uygulayın.')
 const copy=original.clone(),attrs=copy.getAttribute('position')
 const pivot=new T.Vector3().fromBufferAttribute(attrs,pin.index),p=new T.Vector3();let moved=0
 for(let i=0;i<attrs.count;i++){
   p.fromBufferAttribute(attrs,i)
   const u=1-p.distanceTo(pivot)*1000/radius
   if(u<=0)continue
   p.setComponent(axis,p.getComponent(axis)+delta*.001*u*u*(3-2*u))
   attrs.setXYZ(i,p.x,p.y,p.z);moved++
 }
 copy.computeVertexNormals();copy.computeBoundingSphere();copy.computeBoundingBox()
 preview={object,original};object.geometry=copy;dirty=true
 $('#count').innerHTML=note(fmt(moved)+' nokta · Geçici önizleme. Kayıt sırasında üçgen yönü ve yer değiştirme yeniden denetlenir.')
 $('#cancel').disabled=false
}
function historyHTML(){
 let root=current
 const find=k=>items.find(m=>m.id===k)
 while(root?.parent&&find(root.parent))root=find(root.parent)
 const family=new Set([root.id])
 for(const m of [...items].reverse())if(family.has(m.parent))family.add(m.id)
 return items.filter(m=>family.has(m.id)).map(m=>'<button data-revision="'+m.id+'" class="asset '+(m.id===current.id?'selected':'')+'"><span>'+esc(m.id.slice(0,6))+' · '+(m.parent?'← '+m.parent.slice(0,6):'İlk kayıt')+'<small>'+time(m.created)+'</small></span></button>').join('')
}
async function compareModels(p){
 const dest=$('#comp'),target=compareId
 try{
   const right=await api('lab/report?id='+target)
   if(dest!==$('#comp')||compareId!==target)return
   const both=(k,a,b)=>row(k,fmt(a)+' / '+fmt(b))
   const base=right.parts.find(q=>q.shape===p.shape&&q.indices===p.indices)||right.parts.find(q=>q.display===p.display)||(isFace(p)?right.parts.find(isFace):null)
   dest.innerHTML=note(nice(current)+' / '+nice(right.meta))+
     both('Nokta',report.vertices,right.vertices)+both('Üçgen',report.triangles,right.triangles)+both('Eklem',report.joints,right.joints)+both('Klip',report.clips.length,right.clips.length)+
     '<label class="label">Diğer modeldeki yüzey</label><select id="pick">'+opts([['','Elle eşleştir'],...right.parts.map(o=>[o.id,label(o)])],base?.id||'')+'</select><div id="diff"></div>'+
     note('Yüzey eşleşmesi bir öneridir. Sayıların yüksekliği sanatsal kaliteyi ölçmez. Blender dönüşümü sabit kareyi temsil eder.')+
     '<div class="line"><button id="paired" class="primary">Yan yana incele</button></div>'+
     '<div class="line"><button id="deviation">Nokta farkını ölç</button></div><div id="deviationResult"></div>'+
     '<div class="line"><button id="jump">Diğer modeli aç</button></div>'
   $('#paired').onclick=()=>run('İki görünüm hazırlanıyor…',async()=>{
     pause()
     await paired({api,left:report,right,a:p,b:right.parts.find(q=>q.id===$('#pick').value),mode,scope,facePart})
   })
   $('#deviation').onclick=()=>run('Konumlar karşılaştırılıyor…',async()=>{
     const payload={part:p.id,right:target,other:$('#pick').value}
     const r=await act('lab_deviation',payload)
     const box=$('#deviationResult')
     box.innerHTML=r.compatible?row('Değişen nokta',fmt(r.changed),'hi')+row('En büyük fark',fmt(r.max,8))+row('RMS',fmt(r.rms,8))+r.views.map(v=>row(v.name+' · en büyük',fmt(v.max,8))).join('')+note(r.warning):note(r.warning)
     if(r.compatible)recordButton(box,'lab_deviation',payload)
   })
   const diff=()=>{
     const q=right.parts.find(q=>q.id===$('#pick').value)
     $('#deviation').disabled=!q;$('#deviationResult').replaceChildren()
     $('#diff').innerHTML=q?both('Nokta',p.topology.vertices,q.topology.vertices)+both('Üçgen',p.topology.triangles,q.topology.triangles)+both('Açık kenar',p.topology.boundaryEdges,q.topology.boundaryEdges)+both('Eklem',p.joints,q.joints)+both('UV',p.uv,q.uv)+both('Şekil yuvası',p.morph.count,q.morph.count)+
       note((p.indices===q.indices?'Yüz indeksleri aynı. ':'Yüz indeksleri farklı. ')+(p.shape===q.shape?'Yerel konumlar aynı.':'Yerel konumlar farklı.')):''
     if(q)recordButton($('#diff'),'lab_surface',{part:p.id,right:target,other:q.id})
   }
   $('#pick').onchange=diff;diff()
   $('#jump').onclick=()=>run('Diğer model açılıyor…',async()=>{
      const match=$('#pick').value,old=current.id;await openItem(target);compareId=old
      if(match)selected=match
      tab='compare';tree();panel()
   })
 }catch(e){dest.textContent=e.message}
}
all('[data-tab]').forEach(b=>b.onclick=()=>{tab=b.dataset.tab;panel();$('#panel').scrollTop=0})

function addFile(drop){
 dialog('Kütüphaneye ekle','<input type="file" id="file" accept=".glb,.blend"><label class="label">Kayıt türü</label><select id="role"><option value="reference">Referans · Salt okunur</option><option value="project">Proje · Ayrı sürümlerde düzenle</option></select>'+
  note('Gömülü kaynakları olan GLB veya güvendiğin bir Blender dosyası seç. En fazla 768 MiB. Bilgisayarında kopyası tutulur. Blender dosyası sabit kare olarak incelenir.')+
  '<div class="line"><button id="upload" class="primary">İçe aktar ve incele</button></div>')
 if(drop){const dt=new DataTransfer();dt.items.add(drop);$('#file').files=dt.files}
 $('#upload').onclick=()=>{
  const file=$('#file').files[0]
  if(!file)return
  if(file.size>768*1024*1024){dialog('Dosya boyutu',note('En fazla 768 MiB.'));return}
  close()
  run('Dosya kopyalanıyor ve topoloji ölçülüyor…',async()=>{
   const data=await api('lab/upload',file)
   items=await api('lab/list');tree();await openItem(data.id)
  })
 }
}
$('#new').onclick=$('#start').onclick=()=>addFile()
document.ondragover=e=>e.preventDefault()
document.ondrop=e=>{e.preventDefault();if(!busy&&e.dataTransfer.files.length)addFile(e.dataTransfer.files[0])}
$('#blender').onclick=()=>run('Kopyalar denetleniyor…',async()=>{
 if(current.role==='reference'){
  dialog('Salt okunur referans',note('Bu sürüm saklı kalır. Düzenleme yetkin olan bir dosya için Model ekle menüsünden Proje türünü seçebilirsin.'))
  return
 }
 const copies=await api('lab/copies?id='+current.id)
 dialog('Blender çalışma kopyaları',
  note(current.ext==='.glb'?'Blender için temel pozun ayrı bir kopyası açılır. Klipler ve atlanan şekil anahtarları aktarılmaz.':'Asıl Blender dosyasının ayrı bir kopyası açılır.')+
  note('Blender’da Ctrl+S ile kaydet. Pencereyi yeniden açtığında değişen kopyayı ayrı bir sürüme alabilirsin.')+
  '<div class="line"><button id="launch" class="primary">Yeni kopyayı Blender’da aç</button></div>'+
  copies.map(c=>'<div class="result line"><span>'+time(c.time)+' · '+c.id.slice(0,6)+'</span><button data-copy="'+c.id+'" '+(c.changed?'':'disabled')+'>'+(c.changed?'Sürüm olarak al':'Değişmedi')+'</button></div>').join(''))
 $('#launch').onclick=()=>{close();run('Blender kopyası açılıyor…',async()=>{const c=await act('lab_checkout');toast('Kopya hazır · '+c.id.slice(0,6))})}
 all('[data-copy]').forEach(b=>b.onclick=()=>{close();run('Kopya okunuyor…',async()=>{
  const r=await act('lab_take',{copy:b.dataset.copy});items=await api('lab/list');await openItem(r.id)
 })})
})
$('#jobs').onclick=()=>run('Ajan çalışmaları okunuyor…',async()=>{
 const data=await api('lab/workers'),names={applied:'Alındı',ready:'İnceleme bekliyor',running:'Çalışıyor',queued:'Sırada',failed:'Başarısız'}
 dialog('Ajan teslimleri',note('Bu bilgisayardaki GENESIS görev kayıtları. Model ve efor, CLI’a gönderilen seçimlerdir. Değişiklikler incelemeden sonra projeye alınır.')+
  (data.map(j=>'<div class="result">'+row(j.provider==='claude'?'Claude Code':'Antigravity',names[j.status]||j.status,j.status==='applied'?'hi':'')+'<b>'+esc((j.outputs||[]).join(' · '))+'</b><small>'+esc([j.model,j.effort,j.reported_model,time(j.created),j.job.slice(0,7)].filter(Boolean).join(' · '))+'</small></div>').join('')||note('Henüz görev yok.')))
})
$('#memory').onclick=()=>{
 dialog('Proje hafızası','<form class="line" id="find"><input placeholder="Örnek, kanıt veya karar ara" id="term"><button>Ara</button></form><div id="hits"></div>'+
  (current?sec('Not · '+esc(nice(current))+' / '+esc(selected),'<textarea id="text" maxlength="3800" placeholder="Gözlem veya karar"></textarea><div class="line"><select id="kind"><option value="note">Gözlem</option><option value="decision">Karar</option></select><button id="save" class="primary">Kaydet</button></div>'):''))
 $('#find').onsubmit=e=>{e.preventDefault();run('Aranıyor…',async()=>{
   const hits=await api('search?q='+encodeURIComponent($('#term').value))
   $('#hits').innerHTML=hits.map(h=>'<div class="result"><b>'+esc(h.title)+'</b><p>'+esc(h.text)+'</p><small>'+esc(h.kind)+' · '+esc(h.source)+'</small></div>').join('')||note('Kayıt bulunamadı.')
 })}
 if($('#save'))$('#save').onclick=()=>run('Kaydediliyor…',async()=>{
    await act('lab_note',{text:$('#text').value,part:selected,kind:$('#kind').value});close();toast('Sürüm ve yüzey bilgisiyle hafızaya eklendi.')
 })
}
$('#research').onclick=()=>{
 dialog('Araştırma ve oyun radarı','<form id="researchForm"><select id="source"><option value="github">GitHub · Depolar</option><option value="arxiv">arXiv · Makaleler</option><option value="steam">Steam TR · Çok satanlar</option></select><div class="line"><input id="q" maxlength="160" placeholder="Örn. blender topology"><button class="primary">Ara</button></div>'+note('Yalnız sorgu seçili kaynağa gider. Steam listesi Türkiye içindir. Arama orada yerel filtredir. 30 dakika önbellek kullanılır.')+'</form><div id="results"></div>')
 $('#source').onchange=()=>{$('#q').placeholder=$('#source').value==='steam'?'Tüm liste için boş bırak':'Arama terimi'}
 async function search(refresh){
  const results=$('#results')
  results.textContent='Kaynak okunuyor…'
  try{
   const data=await api('action',{action:'research',source:$('#source').value,term:$('#q').value,refresh})
   if(results!==$('#results'))return
   results.innerHTML='<div class="line"><small>'+time(data.fetched)+(data.stale?' · Eski kayıt':'')+'</small><button id="refresh">Yenile</button></div>'+note(data.warning||'')+
     (data.items.map(o=>'<div class="result">'+(/^https:\/\//.test(o.url)?'<a target="_blank" rel="noopener noreferrer" href="'+esc(o.url)+'">'+esc(o.title)+'</a>':esc(o.title))+'<small>'+esc(o.detail)+'</small></div>').join('')||note('Sonuç bulunamadı.'))
   $('#refresh').onclick=()=>search(true)
  }catch(e){results.textContent=e.message}
 }
 $('#researchForm').onsubmit=e=>{e.preventDefault();search(false)}
}
setInterval(()=>api('ping').catch(()=>$('#status').textContent='Bağlantı kesildi'),15000)
run('Kütüphane okunuyor…',async()=>{
 items=await api('lab/list')
 tree()
 if(!items.length){
    $('#empty').hidden=false
    all('#stage .cluster button,.timeline button,.timeline select,.timeline input,#blender,#reset').forEach(b=>b.disabled=true)
 }else await openItem(items.find(m=>m.id===localStorage.getItem('last'))?.id||items[0].id)
})
