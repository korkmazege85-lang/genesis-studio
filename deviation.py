"""Indexed base-position differences in the two meshes' shared local frame."""
import math

import numpy as np

import vision


def _geometry(path, part):
    with vision.opened(path) as (doc, blob):
        mesh, primitive = vision._part(doc, part)
        return vision.geometry(doc, blob, doc["meshes"][mesh]["primitives"][primitive])


def compare(pathA, pathB, partA, partB):
    """Measure distances per stored vertex, with no registration or resampling.

    The fourth measurement is the projection toward a camera on the +X/+Z
    diagonal. No camera samples are used to fit either surface.
    """
    a, ia = _geometry(pathA, partA)
    b, ib = _geometry(pathB, partB)
    if len(a) != len(b) or not np.array_equal(ia, ib):
        return dict(compatible=False, warning=(
            "Nokta sayısı veya üçgen indeksleri farklı. Nokta eşleştirmesi yapılmadı."))
    del ia, ib
    peaks = np.zeros(4)
    totals = np.zeros(4)
    changed = worst = 0
    block = 65536
    for start in range(0, len(a), block):
        chunk = slice(start, start + block)
        x, y, z = np.subtract(b[chunk], a[chunk], dtype=np.float64).T
        front = x*x + y*y
        side = z*z + y*y
        oblique = (x-z)**2 * .5 + y*y
        full = front + z*z
        changed += int(np.count_nonzero(full))
        index = int(full.argmax())
        if full[index] > peaks[0]:
            worst = start + index
        for i, values in enumerate((full, front, side, oblique)):
            totals[i] += values.sum()
            peaks[i] = max(peaks[i], values.max())

    def metrics(i):
        return dict(max=math.sqrt(peaks[i]), rms=math.sqrt(totals[i] / len(a)))

    views = [dict(name=name, **metrics(i)) for i, name in enumerate(("Ön", "Yan", "45°"), 1)]
    return dict(compatible=True, changed=changed, worst=worst, **metrics(0), views=views,
                warning=("Temel pozlar aynı yerel eksen ve ölçekte varsayıldı. "
                         "Birim yereldir. İndeks eşitliği anatomik eşleşmeyi kanıtlamaz. "
                         "Üç açı da mevcut noktaların izdüşümüdür."))
