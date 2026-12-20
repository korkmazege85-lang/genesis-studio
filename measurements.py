"""Measurements are computed server-side before saving a source-bound evidence note."""
from core import ensure

def _surface(lib, key, part):
    report=lib.report(key)
    p=next((x for x in report['parts'] if x['id']==part),None)
    ensure(p is not None,'Yüzey bulunamadı.')
    mode='sabit Blender önizlemesi' if report['converted'] else 'GLB'
    top=p['topology']
    desc=(f"{report['meta']['name'][:60]} · {part} · {p['display'][:80]} ({mode}) — "
          f"{top['vertices']} nokta, {top['triangles']} üçgen, {top['boundaryEdges']} açık kenar, "
          f"{p['joints']} ağırlık alan eklem, {p['driven']} anahtarları değişen eklem, "
          f"{p['uv']} UV kanalı. Doku {'var' if p['texture'] else 'yok'}, "
          f"nokta rengi {'var' if p['color'] else 'yok'}.")
    return p,desc

def measure(lib,k,kind,part,vertex=None,other=None,clip=None,t=None,right=None,save=None):
    r=lib.row(k)
    tag=r['name'][:78]+' · '+str(part)[:16]
    src='GENESIS · '+k+' · '+r['sha'][:16]
    if kind=='blend':
        ensure(r['ext']=='.blend','Bu ölçüm yalnız Blender kaynağı için kullanılabilir.')
        from blend_probe import scan
        result=scan(lib.source(k))
        tag=r['name'][:78]+' · Blender kaynağı'
        detail=(f"Asıl sahne · kare {result['frame']}. {result['armatures']} iskelet, "
                f"{result['bones']} kemik, iskelet değiştiricisi bağlı {result['boundMeshes']} mesh, "
                f"{result['shapes']} temel dışı şekil anahtarı. Dosya genelinde {result['actions']} eylem. "
                "Bağlantı sayısı tek başına hareketin çalıştığını göstermez.")
        result['detail']=detail
    elif kind=='surface':
        ensure(k!=right,'İki ayrı sürüm seçin.')
        source=lib.row(right)
        src+=' ↔ '+right+' · '+source['sha'][:16]
        a,first=_surface(lib,k,part)
        b,second=_surface(lib,right,other)
        tag+=' · Yüzey karşılaştırması'
        warning='Eşleşmeyi ve eklem etkisini hareket sırasında kontrol et. Üçgen sayısı kalite puanı vermez.'
        if r['ext']=='.blend' or source['ext']=='.blend':
            warning+=' Sabit önizlemede rig görünmez. Asıl Blender kaynağını ayrıca tara.'
        same=a['indices']==b['indices']
        detail=first+'\n'+second+'\n'+('Yüz indeksleri aynı. ' if same else 'Yüz indeksleri farklı. ')+warning
        result=dict(detail=detail,sameIndices=same,warning=warning)
    elif kind=='pose':
        from pose_probe import measure as sample
        result=sample(lib.raw(k),part,vertex,clip,t)
        tag+=' · Hareket'
        detail=(f"Hareket · nokta {vertex} · klip {clip+1} · {result['time']:.5f} sn. "
                f"Başlangıç {result['base']}, seçilen kare {result['world']}. "
                f"Yer değiştirme {result['distance']:.8g} glTF dünya birimi. {result['warning']}")
    elif kind=='contact':
        from contact import check
        result=check(lib.raw(k),part,other)
        tag+=' · Temas'
        detail=(f"Temel pozda {part} ve {other} arasında {result['overlapPairs']} üçgen çifti temas ediyor. "
                f"İlk örnekler {result['examples'][:6]}. {result['warning']}")
    elif kind=='deviation':
        from deviation import compare
        source=lib.row(right)
        src+=' ↔ '+right+' · '+source['sha'][:16]
        result=compare(lib.raw(k),lib.raw(right),part,other)
        tag+=' · Geometri farkı'
        detail=f"{source['name']} · {other} ile yerel yüzey karşılaştırması. "
        if result.get('compatible'):
            detail+=(f"{result['changed']} nokta değişti. En büyük kayma {result['max']:.8g}, "
                     f"RMS {result['rms']:.8g} yerel birim. En büyük farkın nokta indeksi {result['worst']}. ")
        detail+=result['warning']
    else:
        raise ValueError('Ölçüm türü bilinmiyor.')
    if save:
        result['evidence']=save.add('evidence',tag,detail[:3900],src)
    return result
