#!/usr/bin/env python3
"""Build the kanji-reading deck: words.json + sentences.json.

Sources (see ATTRIBUTION in app):
  - word list + readings + frequency: @langle/ja (JMdict, CC BY-SA 4.0; freq from subtitles/web/Tatoeba)
  - furigana segmentation: JmdictFurigana via jkindrix/japanese-language-data
  - kanji readings (for normalising rendaku / sokuon): KANJIDIC2 via the same repo
  - sentences: Tanaka Corpus (Japanese side of Tatoeba), cleaned by marmooo/tanaka-corpus-plus
"""
SRC = '/home/claude/src'
import json, re, glob, collections, random, sys


def is_kanji(c):
    return len(c) == 1 and ('\u4e00' <= c <= '\u9fff' or c in '々〆')
def has_kanji(s): return any(is_kanji(c) for c in s)
def kata2hira(s):
    return ''.join(chr(ord(c) - 0x60) if 'ァ' <= c <= 'ヶ' else c for c in s)
def is_hira(s): return all('ぁ' <= c <= 'ゖ' or c == 'ー' for c in s)

# ---------- langle entries + freq
E = {}
for f in glob.glob(f'{SRC}/langle/package/entries/dict-*.json'):
    E.update(json.load(open(f)))
freq = json.load(open(f'{SRC}/langle/package/freq.json'))

# ---------- kanjidic
kd = json.load(open(f'{SRC}/jld/data/core/kanji.json'))['kanji']
KD = {}
DASH = set()
for k in kd:
    rs = set()
    for r in k['readings'].get('on', []):
        rs.add(kata2hira(r).replace('-', ''))
    for r in k['readings'].get('kun', []):
        r = r.replace('-', '')
        rs.add(r.split('.')[0])
        rs.add(r.replace('.', ''))
    for r in k['readings'].get('kun', []):
        if r.startswith('-'): DASH.add((k['character'], r[1:].split('.')[0]))
    KD[k['character']] = {'r': rs, 'grade': k.get('grade'), 'freq': k.get('frequency')}
JOYO = {c for c, v in KD.items() if v['grade'] and v['grade'] <= 8}

# ---------- furigana
fur = json.load(open(f'{SRC}/jld/data/enrichment/furigana.json'))['entries']
FUR = {(e['text'], kata2hira(e['reading'])): e['segments'] for e in fur}

READ_COUNT = collections.Counter()
UNVOICE = dict(zip('がぎぐげござじずぜぞだぢづでどばびぶべぼぱぴぷぺぽ',
                   'かきくけこさしすせそたちつてとはひふへほはひふへほ'))

def base_reading(kanji, r):
    """Map a surface reading (がっ, ぼん) to the dictionary reading it comes from."""
    if kanji == '十' and r in ('じゅっ', 'じっ'): return 'じゅう'
    rs = KD.get(kanji, {}).get('r', set())
    if (kanji, r) in DASH and r[0] in UNVOICE and UNVOICE[r[0]] + r[1:] in rs:
        return UNVOICE[r[0]] + r[1:]
    if r in rs: return r
    cands = [r]
    if r and r[0] in UNVOICE: cands.append(UNVOICE[r[0]] + r[1:])
    more = []
    for c in cands:
        if c.endswith('っ'):
            for e in 'くきつちん':
                more.append(c[:-1] + e)
    cands += more
    hits = [c for c in cands[1:] if c in rs]
    if hits:
        return max(hits, key=lambda c: READ_COUNT.get((kanji, c), 0))
    return r

def segment(text, reading):
    """Return list of [ruby_text, rt or None]."""
    segs = FUR.get((text, reading))
    if segs:
        out = []
        for s in segs:
            t, rt = s['ruby'], (kata2hira(s['rt']) if s.get('rt') else None)
            if rt and len(t) > 1 and all(is_kanji(c) for c in t):
                sub = split_run(t, rt)
                if sub: out += sub; continue
            out.append([t, rt])
        return out
    # fallback: kana anchors + kanjidic backtracking per kanji
    parts = re.findall(r'[一-鿿々〆]+|[^一-鿿々〆]+', text)
    # regex: kanji runs as groups
    pat = ''.join('(.+?)' if has_kanji(p) else re.escape(kata2hira(p)) for p in parts)
    m = re.fullmatch(pat, reading)
    if not m: return None
    out, gi = [], 1
    for p in parts:
        if has_kanji(p):
            rr = m.group(gi); gi += 1
            sub = split_run(p, rr)
            out += sub if sub else [[p, rr]]
        else:
            out.append([p, None])
    return out

def split_run(run, rr):
    if len(run) == 1: return [[run, rr]]
    def rec(i, j):
        if i == len(run): return [] if j == len(rr) else None
        k = run[i]
        if k == '々' and i > 0: opts = KD.get(run[i-1], {}).get('r', set())
        else: opts = KD.get(k, {}).get('r', set())
        for L in range(min(len(rr) - j, 6), 0, -1):
            piece = rr[j:j+L]
            if piece in opts or base_reading(k, piece) in opts:
                rest = rec(i+1, j+L)
                if rest is not None: return [[k, piece]] + rest
        return None
    return rec(0, 0)

# ---------- counters: number + counter, with the sound changes
NUMV = {**{str(i): i for i in range(10)}, **{chr(0xFF10 + i): i for i in range(10)},
        '一': 1, '二': 2, '三': 3, '四': 4, '五': 5, '六': 6, '七': 7, '八': 8, '九': 9, '十': 10}
BASE = {1: 'いち', 2: 'に', 3: 'さん', 4: 'よん', 5: 'ご', 6: 'ろく', 7: 'なな', 8: 'はち', 9: 'きゅう', 10: 'じゅう', 'q': 'なん'}
GEM = {1: 'いっ', 6: 'ろっ', 8: 'はっ', 10: 'じゅっ'}
H2P = dict(zip('はひふへほ', 'ぱぴぷぺぽ')); H2B = dict(zip('はひふへほ', 'ばびぶべぼ'))
SPECIAL = {
    ('人', 'にん'): {1: 'ひとり', 2: 'ふたり', 4: 'よにん'},
    ('日', 'にち'): {2: 'ふつか', 3: 'みっか', 4: 'よっか', 5: 'いつか', 6: 'むいか', 7: 'なのか', 8: 'ようか', 9: 'ここのか', 10: 'とおか', 1: None},
    ('時', 'じ'): {4: 'よじ', 7: 'しちじ', 9: 'くじ'},
    ('月', 'がつ'): {4: 'しがつ', 7: 'しちがつ', 9: 'くがつ'},
    ('年', 'ねん'): {4: 'よねん'},
    ('円', 'えん'): {4: 'よえん'},
    ('分', 'ふん'): {1: 'いっぷん', 3: 'さんぷん', 4: 'よんぷん', 6: 'ろっぷん', 8: 'はっぷん', 10: 'じゅっぷん', 'q': 'なんぷん'},
    ('階', 'かい'): {3: 'さんがい', 'q': 'なんがい'},
    ('軒', 'けん'): {3: 'さんげん', 'q': 'なんげん'},
    ('足', 'そく'): {3: 'さんぞく', 'q': 'なんぞく'},
}
def counter_reading(n, word, r):
    sp = SPECIAL.get((word, r), {})
    if n in sp: return sp[n]
    h = r[0]
    if h in H2P:
        if n in GEM: return GEM[n] + H2P[h] + r[1:]
        if n in (3, 'q'): return BASE[n] + H2B[h] + r[1:]
    elif h in 'かきくけこさしすせそたちつてと' and n in GEM:
        if n == 6 and h not in 'かきくけこ': pass
        else: return GEM[n] + r
    return BASE[n] + r
def number_before(jp, j):
    """Return (start, value) of a number right before position j, value 1..10 or 'q' (何); None if none, False if too big."""
    k = j
    while k > 0 and (jp[k-1] in NUMV or jp[k-1] == '何'): k -= 1
    if k == j: return None
    run = jp[k:j]
    if k >= 2 and jp[k-1] in '、・〜～-－' and (jp[k-2] in NUMV): return False  # ranges like ２、３日
    if run == '何': return (k, 'q')
    if run in ('十', '10', '１０'): return (k, 10)
    if len(run) == 1 and run in NUMV and NUMV[run] > 0: return (k, NUMV[run])
    return False

