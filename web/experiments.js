import * as T from 'three'
import { RoomEnvironment } from 'three/addons/environments/RoomEnvironment.js'
import { FlaskConical, X, createElement } from 'lucide'
import './experiments.css'

const fmt=n=>n.toLocaleString('tr-TR',{maximumFractionDigits:3,useGrouping:false})
const date=ts=>new Date(ts*1000).toLocaleString('tr-TR',{dateStyle:'short',timeStyle:'short'})
const esc=s=>String(s).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;')
const id=()=>crypto.randomUUID().replaceAll('-','')
const decimal=s=>Number(s.trim().replace(',','.'))
const tag=v=>`<span class="tag">V${v}</span>`
const open=v=>`<button data-exp-open="${v}" title="Sahneye geç">V${v} ↗</button>`
const compare=(a,b)=>`<button data-exp-compare="${a},${b}">Kör karşılaştır</button>`
const card='Deneyler ve kör tercih'

// Both sides use one camera, exposure, environment and world-space crop.
// Cache only flat views. No extra WebGL context survives the rendering pass.
function capture(pair){
 const renderer=new T.WebGLRenderer({alpha:true,antialias:true})
 const scene=new T.Scene(), camera=new T.PerspectiveCamera(30,1.45,.1,5000)
 const bounds=new T.Box3(), lens=new T.Box3(), objects=[], views=[]
 let pmrem, room, target
 try{
  renderer.setSize(870,600,false)
  renderer.toneMapping=T.ACESFilmicToneMapping
  renderer.toneMappingExposure=1.17
  pmrem=new T.PMREMGenerator(renderer)
  room=new RoomEnvironment()
  target=pmrem.fromScene(room,.035)
  scene.environment=target.texture
  scene.environmentIntensity=.82
  for(const [col,x,y,z,intensity] of [[0xe1f5ff,2,-3,5,1.65],[0xffe1c4,-2,-2,1,1.2],[0xaad8ff,0,4,2,2.7],[0x82e9ff,2,-2,-1,.65]]){
   const sun=new T.DirectionalLight(col,intensity)
   sun.position.set(x,y,z)
   scene.add(sun)
  }
  camera.up.set(0,0,1)
  for(const item of [pair.A,pair.B]){
   const root=new T.Group()
   objects.push(root)
   const bytes=atob(item.data), buffer=new Uint8Array(bytes.length)
   for(let j=0;j<bytes.length;j++)buffer[j]=bytes.charCodeAt(j)
   const buf=buffer.buffer
   for(const p of item.parts){
    const geo=new T.BufferGeometry()
    const source=new T.InterleavedBuffer(new Float32Array(buf,p.start*24,p.tris*18),6)
    geo.setAttribute('position',new T.InterleavedBufferAttribute(source,3,0))
    geo.setAttribute('normal',new T.InterleavedBufferAttribute(source,3,3))
    let offset=0
    const mats=p.groups.map((g,i)=>{
     geo.addGroup(offset,g.count,i)
     offset+=g.count
     const color=new T.Color(...g.color)
     return new T.MeshStandardMaterial({color,emissive:color,emissiveIntensity:g.glow,
      metalness:g.metal,roughness:Math.max(g.rough,.13),side:T.DoubleSide})
    })
    const mesh=new T.Mesh(geo,mats)
    if(p.lens)lens.expandByObject(mesh)
    root.add(mesh)
   }
   bounds.expandByObject(root)
  }
  const center=bounds.getCenter(new T.Vector3()), size=bounds.getSize(new T.Vector3())
  const scale=Math.max(size.x,size.y,size.z)
  if(!Number.isFinite(scale)||scale<=0)throw Error('Geçersiz sahne sınırları.')
  camera.near=scale*.002
  camera.far=scale*20
  camera.updateProjectionMatrix()
  const detail=lens.getCenter(new T.Vector3()), lensSize=lens.getSize(new T.Vector3())
  const near=Math.max(lensSize.x*1.52,lensSize.y*1.52,lensSize.z*2.8,scale*.05)
  for(const [x,y,z,d,aim] of [[.8,-1.5,1.24,scale*2.07,center],[0,-1,.04,scale*1.78,center],[0,-.001,1,scale*2.14,center],[0,-1,.24,near,detail]]){
   camera.position.set(x,y,z).normalize().multiplyScalar(d).add(aim)
   camera.lookAt(aim)
   views.push(objects.map(root=>{
    scene.add(root)
    renderer.render(scene,camera)
    if(renderer.getContext().isContextLost())throw Error('3D görünüm oluşturulamadı.')
    const canvas=document.createElement('canvas')
    canvas.width=870
    canvas.height=600
    canvas.getContext('2d').drawImage(renderer.domElement,0,0)
    scene.remove(root)
    return canvas
   }))
  }
  return views
 }finally{
  for(const obj of objects)for(const mesh of obj.children){
   mesh.geometry.dispose()
   for(const mat of mesh.material)mat.dispose()
  }
  room?.dispose()
  pmrem?.dispose()
  target?.dispose()
  renderer.dispose()
  renderer.forceContextLoss()
 }
}

export function installExperiments({api,send,run,getState,reload}){
 const dialog=document.createElement('dialog')
 dialog.id='irisExperiments'
 dialog.setAttribute('aria-labelledby','expTitle')
 const flask=createElement(FlaskConical).outerHTML
 dialog.innerHTML=`<h2>${flask}<span id="expTitle">${card}</span><span class="expBusy" role="status"></span>
  <span class="push"></span><button id="expClose" aria-label="Kapat">${createElement(X).outerHTML}</button></h2>
  <div class="expError" role="alert" hidden></div><div class="expBody"></div>`
 document.body.append(dialog)
 const $=q=>dialog.querySelector(q)
 const body=$('.expBody'), status=$('.expBusy'), error=$('.expError')
 let busy=false, dirty=false
 function addEntry(parent,nav=false){
  if(!parent)return
  const btn=document.createElement('button')
  btn.className='expKick'
  btn.title=card
  btn.setAttribute('aria-label',card)
  btn.innerHTML=flask+(nav?'':'Deneyler')
  btn.onclick=()=>{
   if(!getState())return
   dialog.showModal()
   safe('Kayıtlar okunuyor…',home)
  }
  if(nav)parent.querySelector('[data-page="tests"]').after(btn)
  else parent.insertBefore(btn,parent.querySelector('[data-page="history"]'))
 }
 addEntry(document.querySelector('.workspace nav'),true)
 addEntry(document.querySelector('#timeline h3'))

 async function safe(label,fn){
  if(busy)return
  busy=true
  body.inert=true
  error.hidden=true
  status.textContent=label
  try{await fn()}
  catch(e){error.textContent=e.message;error.hidden=false;dialog.scrollTop=0}
  finally{status.textContent='';busy=false;body.inert=false}
 }
 function finish(version){
  if(busy)return
  dialog.close()
  if(dirty||version){
   dirty=false
   run('Sürüm okunuyor…',()=>reload(version||getState().v))
  }
 }
 $('#expClose').onclick=()=>finish()
 dialog.oncancel=e=>{e.preventDefault();finish()}
 dialog.onclose=()=>{if(!dialog.open)body.replaceChildren()}
 function page(title,html){
  $('#expTitle').textContent=title
  body.innerHTML=html
  dialog.scrollTop=0
 }
 const back='<button data-exp-back>← Deneyler</button>'
 body.onclick=e=>{
  const button=e.target.closest('button')
  if(!button||busy)return
  const d=button.dataset
  if(d.expBack!==undefined)safe('Kayıtlar okunuyor…',home)
  if(d.expRead)safe('Deney okunuyor…',async()=>plan(await send({action:'exp_read',id:d.expRead})))
  if(d.expOpen)finish(+d.expOpen)
  if(d.expCompare)safe('İki görünüm hazırlanıyor…',()=>blind(...d.expCompare.split(',').map(Number)))
 }

 async function home(){
  const [data,log]=await Promise.all([api('state?v='+getState().v),send({action:'exp_list'})])
  const h=data.scene.neighbor.height_mm
  const options=data.history.map(r=>`<option value="${r.id}">V${r.id} · ${esc(r.note)}</option>`).join('')
  page(card,`<div class="expGrid">
   <form class="expCard" id="expNew">
    <div class="expKicker">01 / AYRI DAL</div><h3>Mercek yüksekliğini dene</h3>
    <p>V${data.v} tepe farkı ${fmt(h)} mm. Her adım aynı tabandan ölçülür. Ana sürüm V${data.head} korunur.</p>
    <label>Hedef tepe farkı (mm)<input name="target" inputmode="decimal" required value="${fmt(h+.4)}"></label>
    <label>Mercek Z konum farkları (mm)<input name="deltas" required value="-1; 0,2; 0,4" maxlength="140"></label>
    <small>Noktalı virgülle 1–8 konum yaz. Her konum bir deneme hakkıdır. Kesişen adaylar elenir.</small>
    <div class="line"><button class="primary">Planı kaydet</button></div>
   </form>
   <form class="expCard" id="expPair">
    <div class="expKicker">02 / KÖR TERCİH</div><h3>İki sürümü karşılaştır</h3>
    <p>A ve B sırası rastgele seçilir. İki sürümün kimliği oyunu kaydedince açıklanır.</p>
    <label>Birinci sürüm<select name="first">${options}</select></label>
    <label>İkinci sürüm<select name="second">${options}</select></label>
    <small>${data.history.length<2?'Önce bir deney adımı çalıştır veya ikinci bir sürüm oluştur.':'Tercihler kişisel gözlem olarak kaydedilir. Hiçbir sürüm otomatik uygulanmaz.'}</small>
    <div class="line"><button ${data.history.length<2?'disabled':''}>Görünümleri hazırla</button></div>
   </form>
  </div>${log.plans.length?`<h3 class="expBreak">Kayıtlı deneyler</h3>${log.plans.map(p=>`<div class="expFlex expItem">${tag(p.base)} Hedef ${fmt(p.target)} mm <small style="width:auto">${date(p.created)}</small><div class="push"></div><button data-exp-read="${p.id}">İncele</button></div>`).join('')}`:''}
  ${log.votes.length?`<h3 class="expBreak">Son kişisel tercihler</h3>${log.votes.map(r=>`<div class="expFlex expItem">A ${tag(r.A)} B ${tag(r.B)}<strong>${r.preferred?'V'+r.preferred+' seçildi':'Kararsız'}</strong><div class="push"></div>${date(r.voted)}<small>${esc([r.area,r.reason].filter(Boolean).join(' · '))}</small></div>`).join('')}`:''}`)
  const f=$('#expNew'), pair=$('#expPair')
  f.onsubmit=e=>{
   e.preventDefault()
   const target=decimal(f.elements.target.value), deltas=f.elements.deltas.value.split(';').map(decimal)
   safe('Plan kaydediliyor…',async()=>plan(await send({action:'exp_plan',target,deltas,base:data.v,id:id()})))
  }
  pair.elements.first.value=String(data.v)
  if(data.history.length>1)pair.elements.second.value=String(data.history.find(r=>r.id!==data.v).id)
  pair.onsubmit=e=>{
   e.preventDefault()
   safe('İki görünüm hazırlanıyor…',()=>blind(+pair.elements.first.value,+pair.elements.second.value))
  }
 }

 function plan(p){
  const ended=p.status!=='paused'
  const label={success:'Hedef sağlandı',exhausted:'Deneme sınırında durdu',paused:'Adım bekliyor'}[p.status]
  const initial=p.points[0], latest=p.points[p.done]
  page('Yükseklik deneyi',`<div class="expFlex">${back}<span class="push"></span>${tag(p.base)} ${date(p.created)}</div>
   <div class="expFlex expSummary"><strong>${label}</strong><span>${p.done} / ${p.deltas.length} deneme</span><span class="push"></span>Hedef ${fmt(p.target)} ± ${fmt(p.tol)} mm</div>
   <p>Her adımda mercek V${p.base} konumundan hareket eder. Kesişim veya hedefe uzaklaşma yalnız bu deney dalında kalır. Kesişmesiz bir aday toleransı karşıladığında veya haklar bittiğinde deney durur.</p>
   <div class="expFlex">Z planı ${p.deltas.map((d,i)=>`<span class="tag ${i===p.done&&!ended?'good':''}">${fmt(d)} mm</span>`).join('')}</div>
   <table><thead><tr><th>Sürüm</th><th>Z farkı</th><th>Tepe farkı</th><th>Hedefe uzaklık</th><th>Kesişim çifti</th><th>Durum</th></tr></thead>
    <tbody>${p.points.map((pt,i)=>`<tr><td>${open(pt.version)}</td><td>${fmt(pt.delta)} mm</td>
      <td>${fmt(pt.height)} mm</td><td>${fmt(pt.error)} mm</td><td class="${pt.pairs?'warn':''}">${pt.pairs}</td>
      <td>${pt.pairs?'<span class="warn">Elendi</span>':p.best===pt.version?'<strong>En yakın</strong>':!i?'Taban':pt.error>initial.error?'Geriledi':'Aday'}</td></tr>`).join('')}</tbody></table>
   <p>En yakın kesişmesiz sürüm V${p.best}. V numarasıyla incelemek veya karşılaştırmak ana dalı değiştirmez.</p>
   <div class="expFlex">${open(p.base)} Tabanı aç <span class="push"></span>${p.done?compare(p.base,p.best===p.base?latest.version:p.best):''}
    ${!ended?`<button id="expStep" class="primary">${p.done+1}. adımı çalıştır · ${fmt(p.deltas[p.done])} mm</button>`:''}</div>`)
  if(!ended)$('#expStep').onclick=()=>safe('Blender adımı doğruluyor…',async()=>{
   dirty=true
   plan(await send({action:'exp_step',id:p.id,index:p.done}))
  })
 }

 async function blind(first,second){
  const pair=await send({action:'exp_blind',first,second})
  const views=capture(pair)
  const {ticket}=await send({action:'exp_ready',id:pair.id})
  page('Kör tercih',`<div class="expGrid">${['A','B'].map(k=>`<div class="expPreview"><b>${k}</b><div id="exp${k}"></div></div>`).join('')}</div>
   <div class="expFlex expControls">
    <button data-angle="0">Çapraz</button><button data-angle="1">Ön</button><button data-angle="2">Üst</button><button data-angle="3">Mercek</button>
    <span class="push"></span><small>İki tarafta aynı kamera ve ışık</small></div>
   <form id="expVote">
    <h3>Hangi görünümü tercih ediyorsun?</h3>
    <p>Sürüm bilgileri oydan sonra görünür. Tercihin ana dalı değiştirmez.</p>
    <div class="expGrid"><label>İlgili bölge (isteğe bağlı)<input name="area" maxlength="80" placeholder="Örn. mercek kenarı"></label>
     <label>Gerekçe (isteğe bağlı)<input name="reason" maxlength="500" placeholder="Neyi farklı buldun?"></label></div>
    <div class="expFlex"><button type="button" data-exp-back>Oy vermeden çık</button><span class="push"></span><button value="tie">Kararsızım</button>
     <button value="A" class="primary">A’yı seç</button><button value="B" class="primary">B’yi seç</button></div>
   </form>`)
  const buttons=[...body.querySelectorAll('[data-angle]')]
  buttons.forEach((button,i)=>button.onclick=()=>{
   buttons.forEach((b,k)=>b.classList.toggle('active',k===i))
   $('#expA').replaceChildren(views[i][0])
   $('#expB').replaceChildren(views[i][1])
  })
  buttons[0].onclick()
  const f=$('#expVote')
  f.onkeydown=e=>{if(e.key==='Enter'&&e.target.tagName==='INPUT')e.preventDefault()}
  f.onsubmit=e=>{
   e.preventDefault()
   const choice=e.submitter?.value
   if(!choice)return
   safe('Tercih işleniyor…',async()=>{
    const result=await send({action:'exp_vote',id:pair.id,ticket,choice,reason:f.elements.reason.value,area:f.elements.area.value})
    f.innerHTML=`<div class="expFlex expSummary"><strong>${result.preferred?'V'+result.preferred+' tercih edildi':'Kararsız olarak kaydedildi'}</strong>
     <span class="push"></span>A ${open(result.A)} B ${open(result.B)}</div><p>Kişisel tercihin kaydedildi. Ana sürüm korunuyor.</p><div class="expFlex">${back}</div>`
   })
  }
 }
}
