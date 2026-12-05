"""Оценка Character Map: B³ и F1 извлечения именных упоминаний.
Запуск из корня проекта: python evaluate.py
Проверка формул без Natasha: python evaluate.py --self-test
"""
import argparse
import csv
import json
from collections import Counter, defaultdict
from pathlib import Path
from math import isclose

BASE = Path(__file__).resolve().parent
METHODS = ('natasha_raw', 'baseline', 'ours')
LABELS = {'natasha_raw': 'Natasha: совпадение исходных форм',
          'baseline': 'Natasha: стандартная нормализация (baseline)',
          'ours': 'Наш алгоритм'}


def f1(p, r):
    return 2 * p * r / (p + r) if p + r else 0.0


def partition(rows, text):
    """Ключ — точный диапазон [start,end), значение — ID кластера."""
    result = {}
    for row in rows:
        start, end = row['start'], row['end']
        if not (isinstance(start, int) and isinstance(end, int)
                and 0 <= start < end <= len(text)
                and text[start:end] == row['text']):
            raise ValueError(f'Некорректное упоминание: {row}')
        span = (start, end)
        if span in result:
            raise ValueError(f'Повторяющийся диапазон: {row}')
        result[span] = row['character_id']
    return result


def components(gold, pred):
    """B³ с автоматически найденными упоминаниями, без добавления фиктивных.
    Каждая пропущенная/лишняя сущность получает нулевой вклад в recall/precision.
    Суммы агрегируются по упоминаниям, а не по текстам.
    """
    g_sizes = Counter(gold.values())
    p_sizes = Counter(pred.values())
    common = gold.keys() & pred.keys()
    overlap = Counter((gold[m], pred[m]) for m in common)
    # n одинаковых вкладов n/размер кластера дают n²/размер.
    return {'gold': len(gold), 'pred': len(pred), 'tp': len(common),
            'p_credit': sum(n*n/p_sizes[p] for (g,p),n in overlap.items()),
            'r_credit': sum(n*n/g_sizes[g] for (g,p),n in overlap.items())}


def metrics(c):
    p = c['p_credit'] / c['pred'] if c['pred'] else 0.0
    r = c['r_credit'] / c['gold'] if c['gold'] else 0.0
    mp = c['tp'] / c['pred'] if c['pred'] else 0.0
    mr = c['tp'] / c['gold'] if c['gold'] else 0.0
    return {'b3_precision': p, 'b3_recall': r, 'b3_f1': f1(p,r),
            'mention_precision': mp, 'mention_recall': mr, 'mention_f1': f1(mp,mr),
            'gold': c['gold'], 'pred': c['pred'], 'tp': c['tp'],
            'fp': c['pred']-c['tp'], 'fn': c['gold']-c['tp']}


def baselines(text):
    """Общий NER; две простые группировки, без наших правил/словаря."""
    from analyzer import models, lock
    from natasha import Doc
    raw, normalized = [], []
    with lock:
        segmenter, vocab, morph, ner = models()
        doc = Doc(text)
        doc.segment(segmenter)
        doc.tag_morph(morph)
        doc.tag_ner(ner)
        for span in doc.spans:
            if span.type != 'PER':
                continue
            record = {'text': text[span.start:span.stop], 'start': span.start, 'end': span.stop}
            raw.append(dict(record, character_id=' '.join(span.text.lower().split())))
            span.normalize(vocab)
            normalized.append(dict(record, character_id=' '.join((span.normal or span.text).lower().split())))
    return raw, normalized


def our_rows(text):
    from analyzer import analyze
    rows = []
    for i, character in enumerate(analyze(text)['characters']):
        for mention in character['mentions']:
            rows.append(dict(mention, character_id=i, canonical_name=character['canonical_name']))
    return rows


def diagnostics(gold, pred, text):
    def describe(spans, clusters):
        return [{'start': a, 'end': b, 'text': text[a:b], 'character_id': clusters[(a,b)]} for a,b in sorted(spans)]
    common = gold.keys() & pred.keys()
    gold_to_pred, pred_to_gold = defaultdict(set), defaultdict(set)
    for m in common:
        gold_to_pred[gold[m]].add(pred[m])
        pred_to_gold[pred[m]].add(gold[m])
    return {'missed': describe(gold.keys()-pred.keys(), gold),
            'spurious': describe(pred.keys()-gold.keys(), pred),
            'split_gold_clusters': [g for g,v in gold_to_pred.items() if len(v)>1],
            'merged_pred_clusters': [p for p,v in pred_to_gold.items() if len(v)>1]}


def self_test():
    def check(g,p,ep,er):
        m=metrics(components(g,p))
        assert isclose(m['b3_precision'],ep) and isclose(m['b3_recall'],er),m
    g={1:'A',2:'A',3:'B'}
    check(g,g,1,1)
    check(g,{1:'a',2:'b',3:'c'},1,2/3)
    check(g,{1:'a',2:'a',3:'a'},5/9,1)
    check({1:'A',2:'A',3:'A'},{1:'b',2:'b',4:'b'},4/9,4/9)
    check(g,{},0,0)
    check({}, {1:'a'},0,0)
    check({}, {},0,0)
    m=metrics(components(g,{1:'a',2:'a',4:'a'}))
    assert isclose(m['mention_f1'],2/3)
    print('Проверка формул: 8 из 8 успешны.')


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--data', type=Path, default=BASE/'evaluation_data.json')
    parser.add_argument('--self-test',action='store_true')
    args=parser.parse_args()
    self_test()
    if args.self_test:
        return
    docs=json.loads(args.data.read_text(encoding='utf-8'))
    if not docs or len({d['id'] for d in docs})!=len(docs):
        raise ValueError('Нужны непустая выборка и уникальные ID текстов.')
    golds=[partition(d['mentions'],d['text']) for d in docs]
    subsets={'all':lambda d: True, 'without_regressions':lambda d:not d['previously_used'],
             'literary':lambda d:d['kind']=='literary'}
    totals={s:{m:Counter() for m in METHODS} for s in subsets}
    details=[]; csv_rows=[]
    print(f'Текстов: {len(docs)}; эталонных упоминаний: {sum(map(len,golds))}.')
    for d,gold in zip(docs,golds):
        print(f"[{d['id']}/{len(docs)}] {d['topic']}",flush=True)
        raw, baseline=baselines(d['text'])
        all_rows={'natasha_raw':raw,'baseline':baseline,'ours':our_rows(d['text'])}
        entry={'id':d['id'],'topic':d['topic'],'text':d['text'],'gold':d['mentions'],'approaches':{}}
        for method,rows in all_rows.items():
            pred=partition(rows,d['text'])
            c=components(gold,pred)
            for s,select in subsets.items():
                if select(d): totals[s][method].update(c)
            scores=metrics(c)
            # Empty-gold/empty-pred texts have no per-text F1 to interpret.
            if not gold and not pred:
                for k in ('b3_precision','b3_recall','b3_f1','mention_precision','mention_recall','mention_f1'): scores[k]=None
            entry['approaches'][method]={'metrics':scores,'predicted':rows,**diagnostics(gold,pred,d['text'])}
            csv_rows.append({'id':d['id'],'topic':d['topic'],'method':method,**scores})
        details.append(entry)
    summary={s:{m:metrics(c) for m,c in methods.items()} for s,methods in totals.items()}
    for s,results in summary.items():
        print('\n'+{'all':'ВСЕ 20 ТЕКСТОВ','without_regressions':'БЕЗ ДВУХ ПОВТОРНЫХ ПРИМЕРОВ','literary':'ЛИТЕРАТУРНЫЕ ФРАГМЕНТЫ'}[s])
        print(f"{'Метод':<49} {'B3-P':>7} {'B3-R':>7} {'B3-F1':>7} {'NER-F1':>7}")
        for method,v in results.items():
            print(f"{LABELS[method]:<49} {v['b3_precision']:7.4f} {v['b3_recall']:7.4f} {v['b3_f1']:7.4f} {v['mention_f1']:7.4f}")
        delta=results['ours']['b3_f1']-results['baseline']['b3_f1']
        print(f'Прирост B3-F1 относительно baseline: {delta:+.4f} ({delta*100:+.2f} п.п.)')
    (BASE/'evaluation_results.json').write_text(json.dumps({'summary':summary,'documents':details},ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    with (BASE/'evaluation_results.csv').open('w',encoding='utf-8-sig',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=list(csv_rows[0]));writer.writeheader();writer.writerows(csv_rows)
    print('\nСохранены evaluation_results.json и evaluation_results.csv.')


if __name__=='__main__':
    main()
