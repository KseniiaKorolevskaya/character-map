from collections import Counter
from itertools import combinations
from bisect import bisect_right

def build_graph(characters, sentences):
    starts=[s[0] for s in sentences]
    buckets=[set() for _ in sentences]
    for c in characters:
        for m in c['mentions']:
            i=bisect_right(starts,m['start'])-1
            if i>=0 and m['end']<=sentences[i][1]:
                buckets[i].add(c['canonical_name'])
    counts=Counter(pair for b in buckets for pair in combinations(sorted(b),2))
    return {'nodes':[{'id':c['canonical_name'],'count':c['count']} for c in characters], 'edges':[{'source':a,'target':b,'weight':n} for (a,b),n in sorted(counts.items())]}
