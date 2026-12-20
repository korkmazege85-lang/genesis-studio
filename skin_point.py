"""GENESIS glTF skinning helper: decoded joint influences of one primitive vertex."""
import math
import numbers
from vision import accessor

_WEIGHT_DIVISOR = {(5126, False): 1.0, (5121, True): 255.0, (5123, True): 65535.0}


def _at(seq, i, what):
    """Strict lookup: integer index only, no bools and no negative wrap-around."""
    if isinstance(i, bool) or not isinstance(i, numbers.Integral) or not 0 <= i < len(seq):
        raise ValueError(f'invalid {what} index {i!r}')
    return seq[i]


def influences(doc, blob, mesh_index, prim_index, index):
    """Return [{node, name, weight}] for vertex `index`, heaviest first; [] when unskinned."""
    try:
        prim = _at(_at(doc['meshes'], mesh_index, 'mesh')['primitives'], prim_index, 'primitive')
        attrs, nodes, total = prim.get('attributes', {}), doc.get('nodes', []), {}
        owner = next((nd for nd in nodes if nd.get('mesh') == mesh_index), {})
        if 'skin' not in owner:
            return []
        joints = _at(doc['skins'], owner['skin'], 'skin')['joints']
        keys = {k for k in attrs if k.startswith(('JOINTS_', 'WEIGHTS_'))}
        if keys != {f'{p}_{n}' for p in ('JOINTS', 'WEIGHTS') for n in range(len(keys) // 2)}:
            raise ValueError('JOINTS_n/WEIGHTS_n must come in matching sets numbered 0..n-1')
        for n in range(len(keys) // 2):
            jid, wid = attrs[f'JOINTS_{n}'], attrs[f'WEIGHTS_{n}']
            jacc, wacc = _at(doc['accessors'], jid, 'accessor'), _at(doc['accessors'], wid, 'accessor')
            ja, wa = accessor(doc, blob, jid, 'VEC4'), accessor(doc, blob, wid, 'VEC4')
            divisor = _WEIGHT_DIVISOR.get((wacc.get('componentType'), wacc.get('normalized', False)))
            if divisor is None or jacc.get('componentType') not in (5121, 5123) or len(ja) != len(wa):
                raise ValueError(f'invalid JOINTS_{n}/WEIGHTS_{n} accessor encoding or count')
            for slot, raw in zip(_at(ja, index, 'vertex').tolist(), _at(wa, index, 'vertex').tolist()):
                if not 0 <= raw < math.inf:  # negative, NaN or infinite
                    raise ValueError(f'invalid WEIGHTS_{n} value {raw!r}')
                if raw:  # zero-weight slots may hold arbitrary joint indices
                    node = _at(joints, int(slot), 'joint')
                    total[node] = total.get(node, 0.0) + raw / divisor
        return [{'node': node, 'name': str(_at(nodes, node, 'node').get('name', '')), 'weight': weight}
                for node, weight in sorted(total.items(), key=lambda item: (-item[1], item[0]))]
    except (AttributeError, LookupError, TypeError) as exc:
        raise ValueError(f'invalid glTF skin data: {exc!r}') from exc
