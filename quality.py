def _count(value):
    if isinstance(value, bool):
        return int(value)
    return max(0, int(value)) if isinstance(value, (int, float)) else len(value or ())


def _brief(items):
    shown = ", ".join(f"{name} ({num})" for name, num in items[:3])
    return f"{shown}, +{len(items) - 3}" if len(items) > 3 else shown


def _item(title, evidence, next_step):
    return {"title": title, "evidence": evidence, "next": next_step}


def evaluate(report):
    data = report or {}
    parts = list(data.get("parts") or ())
    clips = list(data.get("clips") or ())
    findings = []
    if data.get('converted'):
        findings.append(_item("Sabit Blender önizlemesi", "Dönüşümde kemikler ve animasyonlar çıkarıldı.", "Asıl dosyada iskelet ve şekil anahtarlarını görmek için Blender kaynağını tara."))
    elif _count(data.get("joints")) + sum(_count(p.get("joints")) for p in parts) == 0:
        findings.append(_item("Rig bulunamadı", f"Raporda 0 eklem ölçüldü ({len(parts)} parça).", "İskelet gerekiyorsa rig bağlayıp yeni revizyon üretin."))
    weight_clips = sum(1 for c in clips if bool(c.get("weightKeys")))
    if clips:
        varying = sum(bool(c.get("varyingNodes")) for c in clips)
        v_text = f"{varying} klipte düğüm hareketi var"
        if varying or weight_clips:
            findings.append(_item("Klip hareketi", f"{len(clips)} kayıttan {varying} tanesinde düğüm hareketi var. {weight_clips} klipte şekil ağırlığı sıfırdan farklı.", "Hareketi zaman çubuğundan inceleyin."))
        else:
            findings.append(_item("Kliplerde hareket kanıtı yok", f"{len(clips)} klipte {v_text}, 0 ağırlık anahtarlı klip ölçüldü.", "Kliplerdeki anahtar kare verisini kaynak dosyada doğrulayın."))
    morphs = [(str(p.get("display") or p.get("id") or "parça"), _count((p.get("morph") or {}).get("count"))) for p in parts if _count((p.get("morph") or {}).get("count")) > 0 and bool((p.get("morph") or {}).get("uniform"))]
    morphs=[(name,n) for name,n in morphs if n>1]
    if morphs and weight_clips == 0:
        findings.append(_item("Tekrarlanan şekil verisi", f"{len(morphs)} yüzeyde şekillerin konum farkları tolerans içinde aynı. Kliplerde etkin şekil ağırlığı yok.", "İfade için oynatılan kemikleri ve ağırlıkları kontrol edin."))
    degs = [(str(p.get("display") or p.get("id") or "parça"), _count((p.get("topology") or {}).get("degenerates"))) for p in parts if _count((p.get("topology") or {}).get("degenerates")) > 0]
    if degs:
        findings.append(_item("Dejenere üçgen ölçüldü", f"{len(degs)} parçada toplam {sum(n for _, n in degs)} dejenere üçgen ölçüldü ({_brief(degs)}).", "Etkilenen parçalarda sıfır alanlı üçgenleri inceleyip temizleyin."))
    return findings
