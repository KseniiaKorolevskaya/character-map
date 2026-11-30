"""Regression tests for name normalization and missed-mention recovery."""
from types import SimpleNamespace as NS

import pytest
from analyzer import given_name, normalize_person, possible_forms, recover_mentions, analyze
from merging import merge, resolve_forms
from graph import build_graph


class FakeVocab:
    """Minimal deterministic substitute for MorphVocab; not an NER model."""
    def parse(self, word):
        lemmas = {
            'соню': ['соня'], 'соня': ['соня'], 'софья': ['софья'],
            'машу': ['маша'], 'мария': ['мария'], 'мармеладову': ['мармеладова'],
            'иван': ['иван'], 'петров': ['петров'], 'сидоров': ['сидоров'],
        }.get(word, [])
        return [NS(normal=lemma, pos='NOUN', feats={'Number': 'Sing', 'Animacy': 'Anim',
                   'Gender': 'Fem' if lemma in {'соня', 'софья', 'маша', 'мария', 'мармеладова'} else 'Masc'})
                for lemma in lemmas]


def span(raw, normal):
    obj = NS(text=raw, normal=normal)
    obj.normalize = lambda vocab: None
    return obj


def record(name, raw, start):
    return dict(name=name, text=raw, start=start, end=start + len(raw))


def token(raw, start, pos='PROPN', **feats):
    return NS(text=raw, start=start, stop=start + len(raw), pos=pos, feats=feats)


def test_inflected_alias_and_feminine_surname():
    v = FakeVocab()
    assert normalize_person(span('Соню Мармеладову', 'Соню Мармеладова'), v) == 'Софья Мармеладова'
    assert given_name('Машу', 'Машу', v) == 'Мария'
    assert given_name('Соня', 'Соня', v) == 'Софья'
    assert given_name('Иван', 'Иван', v) == 'Иван'


def test_merge_inflected_alias_without_nominative_full_name():
    v = FakeVocab()
    raw = 'Соню Мармеладову'
    name = normalize_person(span(raw, 'Соню Мармеладова'), v)
    records = [dict(record(name, raw, 0), forms=possible_forms(raw, name, v)),
               record('Софья', 'Соня', 30)]
    result = merge(resolve_forms(records))
    assert result == [dict(canonical_name='Софья Мармеладова', count=2,
                           mentions=[dict(text=raw,start=0,end=len(raw)),dict(text='Соня',start=30,end=34)])]


def test_recover_missed_alias_and_preserve_offsets():
    v = FakeVocab()
    text = 'Соня Мармеладова вошла в комнату. Соня села у окна.'
    raw = 'Соня Мармеладова'
    second = text.rindex('Соня')
    rows = [record('Софья Мармеладова', raw, 0)]
    recovered = recover_mentions([token('Соня', 0), token('Соня', second, 'NOUN')],
                                 [NS(start=0, stop=len(raw))], rows, v)
    result = merge(rows + recovered)
    assert len(result) == 1 and result[0]['count'] == 2
    assert all(text[m['start']:m['end']] == m['text'] for m in result[0]['mentions'])
    assert build_graph(result, [(0, second-1), (second, len(text))])['edges'] == []


def test_recovery_does_not_choose_ambiguous_names():
    rows = [record('Иван Петров', 'Иван Петров', 0), record('Иван Сидоров', 'Иван Сидоров', 20)]
    assert recover_mentions([token('Иван', 40)], [], rows, FakeVocab()) == []


def test_recovery_protects_other_entities_and_ignores_unknown_names():
    rows = [record('Софья Мармеладова', 'Софья Мармеладова', 0)]
    tokens = [token('София', 30), token('Анна', 40), token('соня', 50), token('Соня', 60)]
    spans = [NS(start=30, stop=35), NS(start=60, stop=64)]
    assert recover_mentions(tokens, spans, rows, FakeVocab()) == []


@pytest.mark.parametrize('text, expected', [
    ('Родион Раскольников встретил Соню Мармеладову.', (2, 2, 1)),
    ('Соня посмотрела на Раскольникова.', (2, 2, 1)),
    ('Соня Мармеладова вошла в комнату. Соня села у окна.', (1, 2, 0)),
    ('Родион Раскольников встретил Соню Мармеладову. Соня посмотрела на Раскольникова. Родя рассказал ей о своей встрече с Разумихиным.', (3, 6, 2)),
])
def test_real_natasha_regression(text, expected):
    pytest.importorskip('natasha')
    result = analyze(text)
    characters = result['characters']
    assert (len(characters), sum(c['count'] for c in characters), len(result['graph']['edges'])) == expected
    assert all(text[m['start']:m['end']] == m['text'] for c in characters for m in c['mentions'])
    if 'Мармеладов' in text:
        sonya = next(c for c in characters if c['canonical_name'] == 'Софья Мармеладова')
        assert sonya['count'] == (1 if expected == (2, 2, 1) else 2)
    if expected == (3, 6, 2):
        assert sorted(e['weight'] for e in result['graph']['edges']) == [1, 2]
