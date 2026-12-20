import * as T from 'three'
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js'
import { OrbitControls } from 'three/addons/controls/OrbitControls.js'
import { RoomEnvironment } from 'three/addons/environments/RoomEnvironment.js'
import { createElement, X, Link2, RotateCcw, Columns2 } from 'lucide'
import './paired.css'

const fmt = n => n.toLocaleString('tr-TR')
const icon = type => createElement(type).outerHTML

/** Pair of independent base poses, with one shared, dimensionless orbit. */
export async function paired({api, left, right, a, b, mode, scope, facePart}) {
  if (document.querySelector('dialog.gpair')) return
  const dialog = document.createElement('dialog')
  dialog.className = 'gpair'
  dialog.setAttribute('aria-labelledby', 'gpair-title')
  dialog.innerHTML = `
    <div class="gp-head">
      <h2 id="gpair-title">${icon(Columns2)} Yan yana incele</h2>
      <div class="gp-tools" role="group" aria-label="Gösterilen alan">
        <button data-gp-scope="full">Tümü</button>
        <button data-gp-scope="face">Yüzler</button>
        <button data-gp-scope="single">Seçili yüzeyler</button>
      </div>
      <div class="gp-tools" role="group" aria-label="Yüzey görünümü">
        <button data-gp-style="color">Renk</button>
        <button data-gp-style="clay">Kil</button>
        <button data-gp-style="wire">Tel kafes</button>
      </div>
      <button class="gp-close" aria-label="Karşılaştırmayı kapat" title="Kapat (Esc)">${icon(X)}</button>
    </div>
    <div class="gp-labels">${['A','B'].map(key =>
      '<div><span>'+key+'</span><b></b><small></small></div>').join('')}</div>
    <div class="gp-view">
      <canvas aria-label="İki modelin ortak kamerasını döndürmek için sürükleyin."></canvas>
      <div class="gp-loading" role="status">İki modelin temel pozu yükleniyor…</div>
    </div>
    <div class="gp-foot">
      <span>${icon(Link2)} Ortak kamera</span>
      <small>Görünümler ayrı ayrı sığdırıldı. Gerçek ölçekler farklı olabilir.</small>
      <div class="gp-tools" role="group" aria-label="Kamera açısı">
        <button data-gp-angle="0">Ön</button><button data-gp-angle="45">45°</button>
        <button data-gp-angle="90">Yan</button><button data-gp-angle="180">Arka</button>
        <button data-gp-angle="top">Üst</button>
      </div>
      <button class="gp-reset" title="Ön görünüme dön ve ortala">${icon(RotateCcw)} Sıfırla</button>
    </div>`
  const find = sel => dialog.querySelector(sel)
  const all = sel => Array.from(dialog.querySelectorAll(sel))
  const canvas = find('canvas')
  const resources = new Set()
  const release = res => {
    if(res.isTexture)res.source?.data?.close?.()
    res.dispose()
  }
  const keep = res => {
    if(disposed)release(res)
    else resources.add(res)
    return res
  }
  const views = [left,right].map((report,i) => {
    const label = all('.gp-labels > div')[i]
    const name = report.meta.name.replace(/_animated_-_.+$/i,'').replaceAll('_',' ').replace(/(^| )[a-z]/g,s=>s.toUpperCase())
    label.querySelector('b').textContent = name
    label.querySelector('b').title = report.meta.name
    return {report, label, choice:i===0?a:b, meshes:[], scene:new T.Scene()}
  })
  let renderer, controls, observer, disposed=false, raf=0
  function dispose(){
    if (disposed) return
    disposed = true
    cancelAnimationFrame(raf)
    observer?.disconnect()
    controls?.dispose()
    resources.forEach(release)
    resources.clear()
    renderer?.dispose()
    renderer?.forceContextLoss()
    dialog.remove()
  }
  dialog.addEventListener('close',dispose,{once:true})
  find('.gp-close').onclick = () => dialog.close()
  const buttons = all('.gp-tools button,.gp-reset')
  buttons.forEach(el=>el.disabled=true)
  document.body.append(dialog)
  dialog.showModal()

  async function load(view) {
    const bytes = await api('lab/model?id='+view.report.meta.id,null,true)
    if(disposed || !dialog.open) return
    const gltf = await new GLTFLoader().parseAsync(bytes,'')
    const entries = new Map(view.report.parts.map(p=>[p.id,p]))
    gltf.scene.updateMatrixWorld(true)
    gltf.scene.traverse(mesh=>{
      if (!mesh.isMesh) return
      keep(mesh.geometry)
      if (mesh.skeleton) keep(mesh.skeleton)
      for (const mat of [].concat(mesh.material)) {
        keep(mat)
        for (const tex of Object.values(mat)) if(tex?.isTexture) keep(tex)
      }
      if(disposed || !dialog.open)return
      const link = gltf.parser.associations.get(mesh)
      const part = entries.get(link?.meshes+'.'+(link?.primitives??0))
      if (!part) return
      mesh.frustumCulled = false
      const box = new T.Box3().expandByObject(mesh,true)
      view.meshes.push({mesh,part,box})
    })
    if(disposed || !dialog.open)return
    if(!view.meshes.length) throw Error('Karşılaştırılacak yüzey bulunamadı.')
    const sun = new T.DirectionalLight(0xfff6ef,1.6)
    const rim = new T.DirectionalLight(0x9bd3ff,1.4)
    sun.position.set(-3,6,5)
    rim.position.set(2,3,-2)
    view.scene.add(gltf.scene,sun,rim,new T.HemisphereLight(0xf2f8ff,0xcca8a4,.48))
  }
  try {
    // Serial parsing limits peak memory and allows cancellation before the second load.
    for (const view of views) {
      await load(view)
      if(disposed || !dialog.open) return
    }
    renderer = new T.WebGLRenderer({canvas,alpha:true,antialias:true})
    renderer.autoClear = false
    renderer.setPixelRatio(Math.min(window.devicePixelRatio,1.6))
    const room = new RoomEnvironment(), gen = new T.PMREMGenerator(renderer)
    const light = keep(gen.fromScene(room,.04))
    room.dispose()
    gen.dispose()
    for(const view of views){
      view.scene.environment = light.texture
      view.scene.environmentIntensity = .54
    }
    const clay = keep(new T.MeshStandardMaterial({color:0xaeb8c6,roughness:.71,side:T.DoubleSide}))
    const depth = keep(new T.MeshBasicMaterial({color:0x172331,side:T.DoubleSide,polygonOffset:true,polygonOffsetFactor:1,polygonOffsetUnits:1}))
    const wire = keep(new T.MeshBasicMaterial({color:0x85eace,wireframe:true,side:T.DoubleSide}))
    const orbit = new T.OrthographicCamera(-1,1,1,-1,.01,20)
    const camera = new T.OrthographicCamera()
    orbit.position.set(0,0,3)
    controls = new OrbitControls(orbit,canvas)
    controls.minZoom=.2
    controls.maxZoom=50
    controls.panSpeed=.55
    let style = ['color','wire','clay'].includes(mode)?mode:'color'
    let zone = scope || 'full'
    const applies = (v,p,s)=>s==='face'?facePart(p):s==='single'?p.id===v.choice?.id:s==='full'
    const supported = s=>views.every(v=>v.meshes.some(({part})=>applies(v,part,s)))
    if (!supported(zone)) zone='full'
    let width=0, height=0
    function draw(){
      raf=0
      if(disposed || width<2 || !height)return
      renderer.setScissorTest(true)
      // Do not transform the models. In particular, keep each skin's bind transform.
      views.forEach((view,index)=>{
        const w = Math.floor(width/2), x=index?width-w:0, scale=view.scale
        camera.copy(orbit)
        camera.position.multiplyScalar(scale).add(view.center)
        camera.left*=scale;camera.right*=scale
        camera.top*=scale;camera.bottom*=scale
        camera.near*=scale;camera.far*=scale
        camera.updateProjectionMatrix()
        renderer.setViewport(x,0,w,height)
        renderer.setScissor(x,0,w,height)
        renderer.clear()
        view.scene.overrideMaterial = style==='wire'?depth:style==='clay'?clay:null
        renderer.render(view.scene,camera)
        if(style==='wire'){
          view.scene.overrideMaterial = wire
          renderer.render(view.scene,camera)
        }
      })
      renderer.setScissorTest(false)
    }
    const invalidate = ()=>{if(!disposed&&!raf) raf=requestAnimationFrame(draw)}
    function mark(attr,selected) {
      all('[data-gp-'+attr+']').forEach(el=>el.setAttribute('aria-pressed',String(el.getAttribute('data-gp-'+attr)===selected)))
    }
    function fit(){
      for(const view of views) {
        const box = new T.Box3(), seen = new Set()
        let triangles=0
        for(const {mesh,part,box:bounds} of view.meshes){
          mesh.visible = applies(view,part,zone)
          if(mesh.visible){
            box.union(bounds)
            if(!seen.has(part.id))triangles+=part.topology.triangles
            seen.add(part.id)
          }
        }
        view.center=box.getCenter(new T.Vector3())
        const size=box.getSize(new T.Vector3())
        view.scale=Math.max(size.x,size.y,size.z,1e-7)
        const caption=view.label.querySelector('small')
        caption.textContent = (zone==='single'?view.choice.display:fmt(seen.size)+' yüzey')+' · '+fmt(triangles)+' üçgen'
        caption.title = caption.textContent
      }
      orbit.position.sub(controls.target)
      controls.target.set(0,0,0)
      orbit.zoom=1
      orbit.updateProjectionMatrix()
      controls.update()
      mark('scope',zone)
      invalidate()
    }
    function snap(angle){
      const r = Number(angle)*Math.PI/180
      controls.target.set(0,0,0)
      orbit.zoom=1
      if(angle==='top') orbit.position.set(0,3,.00001)
      else orbit.position.set(3*Math.sin(r),0,3*Math.cos(r))
      orbit.updateProjectionMatrix()
      controls.update()
      mark('angle',angle)
      invalidate()
    }
    function resize(){
      width=canvas.clientWidth
      height=canvas.clientHeight
      if(!height || width<2)return
      const aspect=Math.floor(width/2)/height
      orbit.top=.568/Math.min(1,aspect)
      orbit.right=orbit.top*aspect
      orbit.bottom=-orbit.top;orbit.left=-orbit.right
      orbit.updateProjectionMatrix()
      renderer.setSize(width,height,false)
      invalidate()
    }
    controls.addEventListener('change',()=>{mark('angle',null);invalidate()})
    buttons.forEach(el=>el.disabled=false)
    all('[data-gp-scope]').forEach(btn=>{
      btn.disabled=!supported(btn.dataset.gpScope)
      if(btn.disabled)btn.title=btn.dataset.gpScope==='single'?'Önce her modelden bir yüzey seçin.':'İki modelde de yüz etiketi bulunmalı.'
      btn.onclick=()=>{zone=btn.dataset.gpScope;fit()}
    })
    all('[data-gp-style]').forEach(btn=>btn.onclick=()=>{style=btn.dataset.gpStyle;mark('style',style);invalidate()})
    all('[data-gp-angle]').forEach(btn=>btn.onclick=()=>snap(btn.dataset.gpAngle))
    find('.gp-reset').onclick=()=>snap('0')
    observer=new ResizeObserver(resize)
    observer.observe(find('.gp-view'))
    fit();resize();mark('style',style);snap('0')
    find('.gp-loading').remove()
  } catch (err) {
    if(dialog.open)dialog.close()
    dispose()
    throw err
  }
}
