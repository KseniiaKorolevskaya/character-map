"""Conservative name clustering using whole words, never substrings."""
ALIASES = {'родя':'родион','роденька':'родион','соня':'софья','сонечка':'софья','софия':'софья','ваня':'иван','ванечка':'иван','петя':'пётр','петр':'пётр','маша':'мария','машенька':'мария','дуня':'авдотья','саша':'александр'}
# Ambiguous diminutives (e.g. Саша) are intentionally excluded.
ALIASES.pop('саша')

def key(name):
    return tuple(ALIASES.get(w,w) for w in name.lower().split())

def contains(long, short):
    return any(long[i:i+len(short)] == short
               for i in range(len(long)-len(short)+1))

def merge(records):
    groups = {}
    for r in records:
        groups.setdefault(key(r['name']), []).append(r)
    keys = list(groups)
    result = {}
    for k, rows in groups.items():
        candidates = [v for v in keys if len(v)>len(k) and contains(v, k)]
        maximal = [v for v in candidates if not any(len(w)>len(v) and contains(w, v) for w in candidates)]
        target = maximal[0] if len(maximal)==1 else k
        result.setdefault(target, []).extend(rows)
    out=[]
    for k, rows in result.items():
        name=' '.join(w.capitalize() for w in k)
        mentions=sorted([{f:r[f] for f in ('text','start','end')} for r in rows],key=lambda m:m['start'])
        out.append(dict(canonical_name=name,mentions=mentions,count=len(mentions)))
    return sorted(out,key=lambda c:(-c['count'],c['canonical_name']))


def resolve_forms(records):
    """Match alternative lemmas only to uniquely supported full names.

    Anchors are full names observed verbatim in their normalized form.
    A full name with conflicting evidence is left unchanged.
    """
    anchors = {key(r['name']) for r in records
               if len(key(r['name'])) >= 2
               and key(r['text']) == key(r['name'])}
    # Prefer maximal anchors (e.g. full name over name + patronymic).

    anchors = {a for a in anchors if not any(
        len(b) > len(a) and contains(b, a) for b in anchors)}
    output = []
    for r in records:
        current = key(r['name'])
        forms = r.get('forms', [{w} for w in current])
        candidates = set()
        for anchor in anchors:
            for i in range(len(anchor)-len(forms)+1):
                part = anchor[i:i+len(forms)]
                if all(w in options for w, options in zip(part, forms)):
                    # For multiword names require at least one unchanged word.
                    if len(forms) == 1 or any(a == b for a, b in zip(part, current)):
                        candidates.add(anchor)
        row = dict(r)
        if len(candidates) == 1 and current not in anchors:
            target = next(iter(candidates))
            # Keep a distinct full name if it was independently observed.
            row['name'] = ' '.join(w.capitalize() for w in target)
        output.append(row)
    return output
