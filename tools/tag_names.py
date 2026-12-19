"""Mark person names in a book or manga file (adds "n":1 to name tokens).
The app underlines names and never asks their readings.

    python3 tools/tag_names.py in.json [out.json] [+名前 ...] [-単語 ...]

+X / -X force a word to be (or not be) a name. make_reader.py and mokuro_manga.py
run this automatically on new files; use it by hand for older files or fixes.
"""
import sys, json, collections, fugashi
from jlib import is_kanji, kata2hira

TG = fugashi.Tagger()
HON = {'君', 'くん', 'さん', '様', 'さま', 'ちゃん', '先輩', '先生', '殿', '氏'}

def _texts(d):
    if 'chapters' in d: return [ch['tokens'] for ch in d['chapters']]
    if 'pages' in d: return [b['tokens'] for pg in d['pages'] for b in pg['blocks']]
    return [d['tokens']]

def tag_lists(lists, force_yes=(), force_no=()):
    """lists: token lists. Tags in place, returns {word: count} of names."""
    common = set()
    try: common = set(w['w'] for w in json.load(open(__file__.rsplit('/', 2)[0] + '/data/words.json', encoding='utf-8')))
    except Exception: pass
    seen, named, reading = collections.Counter(), collections.Counter(), {}
    spans = []
    for tokens in lists:
        text, sp = '', []
        for t in tokens:
            if isinstance(t, dict): sp.append((len(text), t)); text += t['t']
            else: text += t
        names, base = set(), 0
        for line in text.split('\n'):
            pos = 0; ws = list(TG(line))
            for i, w in enumerate(ws):
                j = line.find(w.surface, pos)
                if j < 0: continue
                nxt = ws[i + 1].surface if i + 1 < len(ws) else ''
                # a person's name, or a place-like surname followed by an honorific (久世君)
                if w.feature.pos2 == '固有名詞' and (w.feature.pos3 == '人名' or nxt in HON):
                    names.update(range(base + j, base + j + len(w.surface)))
                pos = j + len(w.surface)
            base += len(line) + 1
        for st, t in sp:
            s = t['t']; seen[s] += 1
            reading[s] = ''.join(r or x for x, r in t['s'])
            if all(st + i in names for i, c in enumerate(s) if is_kanji(c)): named[s] += 1
        spans += [t for _, t in sp]
    isname = set()
    for s, n in seen.items():
        if s in common or not any(is_kanji(c) for c in s): continue
        r = named[s] / n
        if len(s) >= 2 and n >= 2 and r >= 0.6 or len(s) == 1 and r >= 0.9 and n >= 5: isname.add(s)
        # a name given its own reading in ruby: the dictionary reads its parts differently
        elif len(s) >= 2 and n >= 3 and all(is_kanji(c) for c in s):
            ws = list(TG(s))
            if len(ws) >= 2 and \
               ''.join(kata2hira(w.feature.kana or w.surface) for w in ws) != reading[s] and \
               not any(w.feature.pos2 == '普通名詞' and len(w.surface) >= 2 or w.feature.pos1 in ('代名詞', '接尾辞', '接頭辞') or w.feature.pos2 == '数詞' for w in ws):
                isname.add(s)
    isname = (isname | set(force_yes)) - set(force_no)
    out = collections.Counter()
    for t in spans:
        if t['t'] in isname: t['n'] = 1; out[t['t']] += 1
        else: t.pop('n', None)
    return out

def main(src, dst, extra=()):
    d = json.load(open(src, encoding='utf-8'))
    out = tag_lists(_texts(d), [x[1:] for x in extra if x[0] == '+'], [x[1:] for x in extra if x[0] == '-'])
    json.dump(d, open(dst, 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
    print('names:', ' '.join(f'{k}×{v}' for k, v in out.most_common()), file=sys.stderr)

if __name__ == '__main__':
    a = sys.argv[1:]; files = [x for x in a if x[0] not in '+-']
    main(files[0], files[1] if len(files) > 1 else files[0], [x for x in a if x[0] in '+-'])
