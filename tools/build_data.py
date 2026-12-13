#!/usr/bin/env python3
"""Build the kanji-reading deck: words.json + sentences.json.

Sources (see ATTRIBUTION in app):
  - word list + readings + frequency: @langle/ja (JMdict, CC BY-SA 4.0; freq from subtitles/web/Tatoeba)
  - furigana segmentation: JmdictFurigana via jkindrix/japanese-language-data
  - kanji readings (for normalising rendaku / sokuon): KANJIDIC2 via the same repo
  - sentences: Tanaka Corpus (Japanese side of Tatoeba), cleaned by marmooo/tanaka-corpus-plus
"""
import json, re, glob, collections, random, sys

N_CARDS = int(sys.argv[1]) if len(sys.argv) > 1 else 3000
MAX_EX = 8
SRC = '/home/claude/src'
OUT = sys.argv[2] if len(sys.argv) > 2 else '/home/claude/app/data'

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

# ---------- build candidate cards in frequency order
cards = []
seen = set()
for key in freq:
    m = re.fullmatch(r'(.+?)（(.+)）', key)
    head, forced = (m.group(1), m.group(2)) if m else (key, None)
    if not has_kanji(head) or head in seen: continue
    if any(is_kanji(c) and c not in JOYO for c in head): continue
    if not all(is_kanji(c) or '぀' <= c <= 'ヿ' for c in head): continue
    ent = E.get(key) or E.get(head)
    if not ent: continue
    readings = [kata2hira(r) for r in ent[2] if is_hira(kata2hira(r))]
    readings = list(dict.fromkeys(readings))
    if not readings: continue
    rd = kata2hira(forced) if forced else readings[0]
    pos = ent[3]
    if any(p.startswith('n-pr') for p in pos): continue
    segs = segment(head, rd)
    if not segs or not any(s[1] for s in segs): continue
    seen.add(head)
    cards.append({'w': head, 'r': rd, 'alt': [r for r in readings if r != rd][:2],
                  'spell': [head] + [s for s in ent[0] if has_kanji(s)], 'segs': segs,
                  'pos': pos})
    if len(cards) >= N_CARDS * 1.3: break

for c in cards:
    for t, rt in c['segs']:
        if rt and len(t) == 1: READ_COUNT[(t, rt)] += 1
# ---------- parse Tanaka
tok_re = re.compile(r'^(.+?)(?:\(([^)]+)\))?(?:\[(\d+)\])?(?:\{([^}]+)\})?(~)?$')
sents = []
explicit = collections.defaultdict(set)   # head -> explicit readings seen
lines = open(f'{SRC}/tanaka/tanaka.txt', encoding='utf-8').read().split('\n')
for i in range(0, len(lines) - 1):
    a = lines[i]
    if not a.startswith('A: '): continue
    b = lines[i+1]
    if not b.startswith('B: '): continue
    jp = a[3:].split('\t')[0].strip()
    toks = []
    for t in b[3:].split():
        m = tok_re.match(t)
        if not m: continue
        h, r, _, s, good = m.groups()
        r = kata2hira(r) if r else None
        if r: explicit[h].add(r)
        toks.append((h, r, s or h, bool(good)))
    sents.append((jp, toks))
print('sentences', len(sents), file=sys.stderr)

# head -> card index
by_head = collections.defaultdict(list)
for ci, c in enumerate(cards):
    for s in c['spell']: by_head[s].append(ci)
rank_of_head = {}
for ci, c in enumerate(cards):
    for s in c['spell']: rank_of_head.setdefault(s, ci)

def surface_segs(card_segs, head, surface):
    """Furigana for a surface form (食べて) from the headword's segments (食|た べる)."""
    if surface == head: return card_segs
    p = 0
    while p < min(len(head), len(surface)) and head[p] == surface[p]: p += 1
    out, pos = [], 0
    for txt, rt in card_segs:
        if pos + len(txt) <= p:
            out.append([txt, rt]); pos += len(txt)
        else: break
    covered = ''.join(t for t, _ in out)
    rest = surface[len(covered):]
    if has_kanji(rest): return None
    if rest: out.append([rest, None])
    return out

# reading lookup for any headword (for furigana on non-target words)
def head_reading(h, r):
    if r: return r
    ent = E.get(h)
    if ent:
        rs = [kata2hira(x) for x in ent[2] if is_hira(kata2hira(x))]
        if rs: return rs[0]
    return None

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

card_ex = collections.defaultdict(list)
sent_out = []
def pos_of(h):
    e = E.get(h)
    return set(e[3]) if e else set()
def unit_list(segs):
    u = []
    for t, rt in segs:
        if not rt: continue
        if len(t) == 1 and is_kanji(t): u.append([t, base_reading(t, rt), rt])
        else: u.append([t, rt, rt])
    return u
def card_matches(h, r, s):
    out = []
    for ci in by_head.get(h, []):
        c = cards[ci]
        if r and r != c['r']: continue
        if not r and explicit.get(h) and (explicit[h] - {c['r']}): continue
        if not all((not is_kanji(ch)) or ch in c['w'] for ch in s): continue
        if not all((not is_kanji(ch)) or ch in s for ch in c['w']): continue
        out.append(ci)
    return out
n_cov = n_all = 0
for jp, toks in sents:
    if len(jp) > 40 or len(jp) < 5: continue
    pos, spans, ok = 0, [], True
    for h, r, s, good in toks:
        j = jp.find(s, pos)
        if j < 0: ok = False; break
        spans.append((j, s, h, r, good)); pos = j + len(s)
    if not ok: continue
    n_all += 1
    hard = 0
    for j, s, h, r, good in spans:
        if has_kanji(s): hard = max(hard, rank_of_head.get(h, 99999))
    words, good_any = [], False
    for j, s, h, r, good in spans:
        if not has_kanji(s): continue
        good_any = good_any or good
        rd = head_reading(h, r)
        sg = segment(h, rd) if rd else None
        segs = surface_segs(sg, h, s) if sg else None
        if not segs: ok = False; break
        nb = number_before(jp, j) if is_kanji(s[0]) else None
        if nb is False: ok = False; break
        P = pos_of(h)
        if nb:
            if 'ctr' not in P or len(h) > 2: ok = False; break
            cr = counter_reading(nb[1], h, rd)
            if not cr: ok = False; break
            o = nb[0]
            while words and words[-1]['o'] + words[-1]['l'] > o: words.pop()  # number token absorbed
            text = jp[o:j + len(s)]
            part = cr[-len(rd):] if len(cr) > len(rd) else ''
            if len(h) == 1 and part and base_reading(h, part) == rd:
                units = [[h, rd, part]]
                nr = cr[:-len(rd)]
                numtxt = jp[o:j]
                if len(numtxt) == 1 and is_kanji(numtxt):
                    units.insert(0, [numtxt, base_reading(numtxt, nr), nr])
            else:
                units = [[text, cr, cr]]
            words.append({'o': o, 'l': len(text), 'segs': [[text, cr]], 'u': units,
                          'cards': [ci for ci in card_matches(h, r, s) if 'ctr' in cards[ci]['pos']],
                          'key': h + '|' + rd, 'cr': cr, 'good': good})
            continue
        if h == '来る' and segs and segs[0][0] == '来':
            nxt = s[1:2] or jp[j+1:j+2]
            k = 'く' if s[1:2] == 'る' or s[1:3] == 'れば' else ('こ' if nxt in 'ないよさられ' else 'き')
            segs = [['来', k]] + segs[1:]
        if s == '何' and h == '何':
            # 何 is なん before d/t/n sounds (何だ, 何で, 何の, 何と), なに before most particles
            nxt = jp[j+1:j+2]
            rr = 'なん' if nxt and nxt in 'だでのとどなね' else ('なに' if nxt and nxt in 'がをもかにへや' else rd)
            if rr != rd: rd = rr; r = rr; segs = [['何', rr]]
        sl = len(s)
        if is_kanji(h[-1]) and s.startswith(h) and len(s) > len(h):
            # nouns: underline the word, not the particle Tanaka glued on (彼女の → 彼女)
            sl = len(h); cut, out2 = 0, []
            for t, rt in segs:
                if cut + len(t) <= sl: out2.append([t, rt]); cut += len(t)
            segs = out2
        w = {'o': j, 'l': sl, 'segs': segs, 'u': unit_list(segs), 'cards': card_matches(h, r, s),
             'key': h + '|' + rd, 'cr': None, 'good': good}
        prev = words[-1] if words else None
        if prev and prev['o'] + prev['l'] == j and (P & {'suf', 'n-suf'}) and not (P - {'suf', 'n-suf', 'ctr', 'n'}) and len(h) == 1:
            # suffix glued to the word before it (音楽+的): one word
            prev['l'] += len(s); prev['segs'] = prev['segs'] + segs; prev['u'] = prev['u'] + w['u']
            prev['key'] = prev['key'].split('|')[0] + s + '|' + prev['key'].split('|')[1] + ''.join(rt or t for t, rt in segs)
            prev['cards'] = []; prev['merged'] = True
            continue
        words.append(w)
    if not ok: continue
    cov = [False] * len(jp)
    for w in words:
        for x in range(w['o'], w['o'] + w['l']): cov[x] = True
    if any(is_kanji(ch) and not cov[x] for x, ch in enumerate(jp)): continue
    if not words: continue
    n_cov += 1
    sid = len(sent_out)
    sent_out.append({'t': jp, 'w': words})
    for w in words:
        for ci in w['cards']:
            card_ex[ci].append((sid, w['o'], w['l'], w['good'], hard, len(jp), False, w['cr']))
print('sentences fully covered', n_cov, 'of', n_all, file=sys.stderr)

# choose examples: prefer verified, easy, short, varied surface
random.seed(1)
final = []
AFFIX = {'suf', 'pref', 'n-suf'}
dropped = []
for ci, c in enumerate(cards):
    allex = card_ex.get(ci, [])
    ex = [e for e in allex if not e[6]]
    if all(p in AFFIX for p in c['pos']) or ('ctr' not in c['pos'] and allex and len(ex) < max(1, len(allex) * 0.5)):
        dropped.append(c['w']); continue
    ex.sort(key=lambda e: (not e[3], e[4] > ci + 1500, e[4] > 6000, abs(e[5] - 16), random.random()))
    chosen, surf = [], collections.Counter()
    for e in ex:
        st = sent_out[e[0]]['t'][e[1]:e[1]+e[2]]
        chosen.append(e); surf[st] += 1
        if len(chosen) >= MAX_EX: break
    c['ex'] = [[e[0], e[1], e[2]] + ([e[7]] if e[7] else []) for e in chosen]
    final.append(c)
final = final[:N_CARDS]
print('dropped', len(dropped), ' '.join(dropped[:80]), file=sys.stderr)

# reading units
for c in final:
    units = []
    for t, rt in c['segs']:
        if not rt: continue
        if len(t) == 1 and is_kanji(t):
            units.append([t, base_reading(t, rt), rt])
        elif all(is_kanji(ch) for ch in t):
            units.append([t, rt, rt])  # jukujikun / group reading
        else:
            units.append([t, rt, rt])
    c['u'] = units

# re-index sentences to only used ones
used = sorted({e[0] for c in final for e in c['ex']})
remap = {o: n for n, o in enumerate(used)}
cidx = {id(c): n for n, c in enumerate(final)}
card_final = {ci: cidx.get(id(c), -1) for ci, c in enumerate(cards)}
S = []
for o in used:
    so = sent_out[o]; ws = []
    for w in so['w']:
        d = next((card_final[ci] for ci in w['cards'] if card_final.get(ci, -1) >= 0), -1)
        segs = [[t, rt or 0] for t, rt in w['segs']]
        ws.append([w['o'], w['l'], segs, w['u'], d] if d >= 0 else [w['o'], w['l'], segs, w['u'], -1, w['key']])
    S.append([so['t'], ws])
for c in final:
    c['ex'] = [[remap[e[0]]] + e[1:] for e in c['ex']]

def ptype(pos):
    if any(x.startswith('adj-i') for x in pos): return 'a'
    if any(x.startswith('v') and not x.startswith('vs') for x in pos): return 'v'
    return 'n'
words = [{'w': c['w'], 'r': c['r'], 'a': c['alt'], 's': c['segs'], 'u': c['u'], 'x': c['ex'], 'p': ptype(c['pos'])} for c in final]
import os; os.makedirs(OUT, exist_ok=True)
json.dump(words, open(f'{OUT}/words.json', 'w'), ensure_ascii=False, separators=(',', ':'))
json.dump(S, open(f'{OUT}/sentences.json', 'w'), ensure_ascii=False, separators=(',', ':'))
nex = [len(c['ex']) for c in final]
print('cards', len(final), 'sentences', len(S),
      'cards with >=2 ex', sum(n >= 2 for n in nex), 'with 0', sum(n == 0 for n in nex), file=sys.stderr)
if len(sys.argv) > 3:
    for ci, c in enumerate(cards):
        if c['w'] in sys.argv[3].split(','):
            for e in card_ex[ci][:12]:
                t = sent_out[e[0]]['t']; print(c['w'], e[6], t[max(0,e[1]-2):e[1]+e[2]+2], file=sys.stderr)
