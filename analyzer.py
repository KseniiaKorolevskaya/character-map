# Совместимость pymorphy2 с Python 3.11 и 3.12
import inspect
if not hasattr(inspect, 'getargspec'):
    def getargspec(func):
        spec = inspect.getfullargspec(func)
        return spec.args, spec.varargs, spec.varkw, spec.defaults
    inspect.getargspec = getargspec

import re
from bisect import bisect_right
from functools import lru_cache
from threading import Lock
from merging import ALIASES, merge, key, resolve_forms, contains
from graph import build_graph

lock = Lock()


@lru_cache(maxsize=1)
def models():
    from natasha import Segmenter, MorphVocab, NewsEmbedding, NewsMorphTagger, NewsNERTagger
    emb = NewsEmbedding()
    return Segmenter(), MorphVocab(), NewsMorphTagger(emb), NewsNERTagger(emb)


def given_name(raw, normal, vocab):
    """Use a known alias even if the contextual lemmatizer kept its inflection."""
    raw_lower, normal_lower = raw.lower(), normal.lower()
    if normal_lower in ALIASES:
        return ALIASES[normal_lower].capitalize()
    if raw_lower in ALIASES:
        return ALIASES[raw_lower].capitalize()
    # Do not replace an already normalized, unrelated name on a guess.
    if raw_lower != normal_lower or normal_lower in ALIASES.values():
        return normal
    candidates = {
        ALIASES[p.normal.lower()]
        for p in vocab.parse(raw_lower)
        if p.pos == 'NOUN' and p.feats.get('Number') == 'Sing'
        and p.normal.lower() in ALIASES
    }
    if len(candidates) == 1:
        return next(iter(candidates)).capitalize()
    return normal


def normalize_person(span, vocab):
    """Normalize given names and correct regular inflected feminine surnames."""
    span.normalize(vocab)
    normal = span.normal or span.text
    words = normal.split()
    original = span.text.split()
    if not words or len(words) != len(original):
        return normal
    # First normalize the given name; surname correction depends on its gender.
    words[0] = given_name(original[0], words[0], vocab)
    if len(words) < 2:
        return ' '.join(words)
    parses = vocab.parse(words[0].lower())
    feminine = any(p.pos == 'NOUN' and p.feats.get('Animacy') == 'Anim' and p.feats.get('Gender') == 'Fem' for p in parses)
    masculine = any(p.pos == 'NOUN' and p.feats.get('Animacy') == 'Anim' and p.feats.get('Gender') == 'Masc' for p in parses)
    if not feminine or masculine:
        return ' '.join(words)
    for i in range(1, len(words)):
        raw = original[i]
        match = re.fullmatch(r'(.+(?:ов|ев|ёв|ин|ын))(?:у|ой|ою|е|а)', raw, re.I)
        if match:
            words[i] = match.group(1) + 'а'
        elif re.fullmatch(r'.+(?:ск|цк)(?:ую|ой|ою|ая)', raw, re.I):
            words[i] = re.sub(r'(?:ую|ой|ою|ая)$', 'ая', raw, flags=re.I)
    return ' '.join(words)


def possible_forms(raw, normal, vocab):
    """Keep dictionary alternatives for matching against observed full names."""
    raw_words = raw.split()
    normalized = key(normal)
    if len(raw_words) != len(normalized):
        return [{word} for word in normalized]
    result = []
    for word, lemma in zip(raw_words, normalized):
        options = {lemma}
        for p in vocab.parse(word.lower()):
            if p.pos in {'NOUN', 'ADJ'} and p.feats.get('Number') == 'Sing':
                options.update(key(p.normal))
        result.append(options)
    return result


def recover_mentions(tokens, spans, records, vocab):
    """Recover missed capitalized single-token mentions of known full names.

    Never invent a new character, overwrite another NER span or choose between
    multiple full-name candidates. Preserve the original offsets.
    """
    anchors = {key(r['name']) for r in records if len(key(r['name'])) >= 2}
    anchors = {a for a in anchors if not any(len(b) > len(a) and contains(b, a) for b in anchors)}
    if not anchors:
        return []
    # Index canonical components by full-name candidate.
    by_word = {}
    for anchor in anchors:
        for word in anchor:
            by_word.setdefault(word, set()).add(anchor)
    # Protect ALL NER spans (PER, LOC, ORG, etc.), not just people.
    occupied = sorted((s.start, s.stop) for s in spans)
    recovered = []
    index = 0
    for token in tokens:
        while index < len(occupied) and occupied[index][1] <= token.start:
            index += 1
        if index < len(occupied) and occupied[index][0] < token.stop:
            continue
        raw = token.text
        if not raw or not raw[0].isupper() or not all(c.isalpha() or c == '-' for c in raw):
            continue
        # PROPN/animate NOUN or a dictionary alias provide supporting evidence.
        pos = getattr(token, 'pos', None)
        feats = getattr(token, 'feats', None) or {}
        alias = raw.lower() in ALIASES
        if not (pos == 'PROPN' or (pos == 'NOUN' and feats.get('Animacy') == 'Anim') or alias):
            continue
        options = possible_forms(raw, given_name(raw, raw, vocab), vocab)[0]
        candidates = set()
        for option in options:
            candidates.update(by_word.get(option, ()))
        if len(candidates) != 1:
            continue
        anchor = next(iter(candidates))
        recovered.append(dict(name=' '.join(w.capitalize() for w in anchor),
                              text=raw, start=token.start, end=token.stop))
    return recovered


def analyze(text):
    from natasha import Doc
    with lock:
        segmenter, vocab, morph, ner = models()
        doc = Doc(text)
        doc.segment(segmenter)
        doc.tag_morph(morph)
        doc.tag_ner(ner)
        records = []
        for span in doc.spans:
            if span.type != 'PER':
                continue
            name = normalize_person(span, vocab)
            records.append(dict(name=name, text=text[span.start:span.stop], start=span.start, end=span.stop,
                                forms=possible_forms(span.text, name, vocab)))
        records = resolve_forms(records)
        recovered = recover_mentions(doc.tokens, doc.spans, records, vocab)
        sentences = [(s.start, s.stop) for s in doc.sents]
    characters = merge(records + recovered)
    warnings = []
    if not characters:
        warnings.append('Имена персонажей не обнаружены.')
    elif len(characters) < 3:
        warnings.append('Мало персонажей для информативного графа.')
    if recovered:
        warnings.append(f'Дополнительно найдено упоминаний по известным именам: {len(recovered)}. Проверьте их в контексте.')
    return dict(characters=characters, graph=build_graph(characters, sentences), warnings=warnings)
