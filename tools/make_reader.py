#!/usr/bin/env python3
"""Turn Japanese text into a reading-view import file for the kanji readings app.

usage: make_reader.py input.txt output.json "Title"
Input may contain furigana in Aozora style (｜漢字《かんじ》 or 漢字《かんじ》); those readings win.
"""
import sys, json, re
sys.path.insert(0, '/home/claude/build')
import jlib, tag_names
from jlib import has_kanji, is_kanji, kata2hira, segment, base_reading
import fugashi

DECK = json.load(open('/home/claude/app/data/words.json'))
DECK_KEYS = {w['w'] + '|' + w['r'] for w in DECK}
for w in DECK:
    for t, rt in w['s']:
        if rt and len(t) == 1: jlib.READ_COUNT[(t, rt)] += 1

# readings where the tokenizer's default is the less common one
PREFER = {'私': 'わたし', '明日': 'あした', '日本': 'にほん', '一日': 'いちにち', '一人': 'ひとり', '二人': 'ふたり', '何': 'なに'}
KNUM = {'一': 1, '二': 2, '三': 3, '四': 4, '五': 5, '六': 6, '七': 7, '八': 8, '九': 9}
def parse_num(s):
    s = ''.join(str(jlib.NUMV[c]) if c in jlib.NUMV and not c.isascii() and c not in '十' and c not in KNUM else c for c in s)
    if s.isdigit():
        try: return int(s)
        except ValueError: return None
    if s == '何': return 'q'
    n, cur = 0, 0
    for c in s:
        if c in KNUM: cur = KNUM[c]
        elif c == '十': n += (cur or 1) * 10; cur = 0
        else: return None
    return n + cur
def num_counter_reading(n, ctr, r):
    if n == 'q' or 1 <= n <= 10: return jlib.counter_reading(n, ctr, r)
    if 11 <= n <= 99:
        tens, ones = divmod(n, 10)
        tr = ('' if tens == 1 else jlib.BASE[tens]) + 'じゅう'
        if ones == 0:
            cr = jlib.counter_reading(10, ctr, r)
            return cr and (('' if tens == 1 else jlib.BASE[tens]) + cr)
        if (ctr, r) == ('日', 'にち') or (ctr, r) == ('人', 'にん'):
            if ones == 4: return tr + ('よっか' if ctr == '日' else 'よにん')
            return tr + jlib.BASE[ones] + r
        cr = jlib.counter_reading(ones, ctr, r)
        return cr and tr + cr
    return None

RUBY = re.compile(r'｜([^《｜]+)《([^》]+)》|([一-鿿々〆ヶ]+)《([^》]+)》')

_TG = fugashi.Tagger()
def fits(run, rd):
    if len(run) == 1:
        rs = jlib.KD.get(run, {}).get('r', set())
        return rd in rs or base_reading(run, rd) in rs
    return bool(jlib.split_run(run, rd))

def strip_ruby(text):
    out, spans, p = [], {}, 0
    pos = 0
    for m in RUBY.finditer(text):
        out.append(text[p:m.start()]); pos += m.start() - p
        base = m.group(1) or m.group(3); rd = kata2hira(m.group(2) or m.group(4))
        if m.group(3) and len(base) > 1:
            # unmarked ruby on a long kanji run may belong only to its last kanji (緊迫感溢《あふ》れる):
            # use the shortest tail whose kanji readings fit; otherwise the whole run
            k = next((kk for kk in range(1, len(base)) if fits(base[-kk:], rd)), len(base))
            if k < len(base):
                # only split if the tokenizer also sees a word boundary there (緊迫感|溢れる, not 彷|徨わ)
                follow = RUBY.sub(lambda mm: mm.group(1) or mm.group(3), text[m.end():m.end() + 8])
                cut, at = len(base) - k, 0
                bounds = set()
                for w in _TG(base + follow): bounds.add(at); at += len(w.surface)
                if cut not in bounds: k = len(base)
            if k < len(base):
                out.append(base[:-k]); pos += len(base) - k
                base = base[-k:]
        if all(('\u3041' <= c <= '\u309f') or c == 'ー' for c in rd) and has_kanji(base):
            spans[(pos, pos + len(base))] = rd
        # otherwise it is a gloss (kanji or Latin under a meaning-ruby): keep the base text, drop the ruby
        out.append(base); pos += len(base); p = m.end()
    out.append(text[p:])
    return ''.join(out), spans

def units_for(segs):
    u = []
    for t, rt in segs:
        if not rt: continue
        if len(t) == 1 and is_kanji(t): u.append([t, base_reading(t, rt), rt])
        else: u.append([t, rt, rt])
    return u

def seg_or_group(word, rd):
    s = segment(word, rd)
    if s: return s
    # last resort: whole word as one group
    return [[word, rd]]

FIX, FIX_BASE, FIX_BASE_R = {}, {}, {}
REPL = []
def main(src, dst, title):
    raw = open(src, encoding='utf-8').read().replace('\r', '')
    for f, r in REPL: raw = re.sub(f, r, raw)
    text, ruby = strip_ruby(raw)
    tagger = fugashi.Tagger()
    toks = []  # (surface, start, reading, lemma, lemma_reading, pos1, pos2)
    pos = 0
    for line in text.split('\n'):
        for w in tagger(line):
            j = text.find(w.surface, pos)
            f = w.feature
            toks.append([w.surface, j, kata2hira(f.kana or ''), f.orthBase or w.surface,
                         kata2hira(f.kanaBase or ''), f.pos1, f.pos2])
            pos = j + len(w.surface)
    # merge: number + counter, noun + suffix, prefix + noun
    merged = []
    for t in toks:
        if merged:
            prev = merged[-1]
            adjacent = prev[1] + len(prev[0]) == t[1]
            n = parse_num(prev[0]) if adjacent and prev[6] == '数詞' else None
            if n is not None and has_kanji(t[0]) and t[5] in ('名詞', '接尾辞') and len(t[0]) <= 2:
                w = prev[0] + t[0]
                cr = PREFER.get(w) or num_counter_reading(n, t[0], t[4] or t[2])
                if cr:
                    merged[-1] = [w, prev[1], cr, w, cr, '名詞', 'counter']
                    continue
            if adjacent and t[5] == '接尾辞' and has_kanji(t[0]) and (has_kanji(prev[0]) or prev[0][-1:].isdigit()):
                nb = jlib.number_before(prev[0] + t[0], len(prev[0])) if prev[5] in ('名詞', '数詞') else None
                if nb and nb[0] == 0:
                    cr = jlib.counter_reading(nb[1], t[0], t[2])
                    if cr:
                        merged[-1] = [prev[0] + t[0], prev[1], cr, prev[0] + t[0], cr, '名詞', 'counter']
                        continue
                if nb is None or nb is False:
                    if has_kanji(prev[0]) and not prev[0][-1:].isdigit():
                        merged[-1] = [prev[0] + t[0], prev[1], prev[2] + t[2], prev[0] + t[0], prev[2] + t[2], '名詞', 'suffixed']
                        continue
            if adjacent and prev[5] == '接頭辞' and has_kanji(prev[0]) and has_kanji(t[0]):
                merged[-1] = [prev[0] + t[0], prev[1], prev[2] + t[2], prev[0] + t[3], prev[2] + t[4], t[5], t[6]]
                continue
        merged.append(list(t))
    for t in merged:
        if t[3] in PREFER and t[3] == t[0]: t[2] = t[4] = PREFER[t[3]]
        elif t[3] in PREFER and t[4] != PREFER[t[3]] and t[2] == t[4]: t[2] = t[4] = PREFER[t[3]]
        if t[0] in FIX: t[2] = FIX[t[0]]; t[3] = FIX_BASE.get(t[0], t[3]); t[4] = FIX_BASE_R.get(t[0], t[4])
    # Author furigana (Aozora 《》) win. A ruby can cover several tokens (merge them)
    # or part of one (swap in the reading for that part).
    def kana_only(x): return all(not is_kanji(c) for c in x)
    def read_of(seg): return ''.join(kata2hira(w.feature.kana or w.surface) for w in tagger(seg))
    # first cut any token that straddles a ruby edge, so every ruby lines up with whole tokens
    cuts = sorted({x for (rs, re_) in ruby for x in (rs, re_)})
    out2 = []
    for t in merged:
        st, en = t[1], t[1] + len(t[0])
        inner = [c for c in cuts if st < c < en]
        if not inner or kana_only(t[0]):
            out2.append(t); continue
        # keep okurigana-only tails attached (露《あら》わ stays one token)
        pts = [st] + inner + [en]
        pieces = [(pts[k], pts[k+1]) for k in range(len(pts) - 1)]
        if all(kana_only(text[a0:b0]) for a0, b0 in pieces[1:]) or all(kana_only(text[a0:b0]) for a0, b0 in pieces[:-1]):
            out2.append(t); continue
        for a0, b0 in pieces:
            seg = text[a0:b0]; r0 = read_of(seg)
            out2.append([seg, a0, r0, seg, r0, '名詞', 'split'])
    merged = out2
    for (rs, re_), rr in sorted(ruby.items()):
        idx = [k for k, t in enumerate(merged) if t[1] < re_ and t[1] + len(t[0]) > rs]
        if not idx: continue
        a, b = idx[0], idx[-1]
        st, en = merged[a][1], merged[b][1] + len(merged[b][0])
        if len(idx) > 1 and st == rs and en > re_ and kana_only(text[re_:en]):
            surf = text[st:en]; extra = kata2hira(text[re_:en])
            merged[a:b+1] = [[surf, st, rr + extra, surf, rr + extra, '名詞', 'ruby']]
            continue
        if len(idx) > 1 and st == rs and en == re_:
            surf = text[st:en]
            merged[a:b+1] = [[surf, st, rr, surf, rr, '名詞', 'ruby']]
            continue
        if len(idx) == 1:
            t = merged[a]; pre = text[t[1]:rs]; post = text[re_:t[1] + len(t[0])]
            if not (kana_only(pre) and kana_only(post)):
                # split the token: [pre][ruby base][post], reading the outer parts on their own
                parts = []
                for seg, st0 in ((pre, t[1]), (text[rs:re_], rs), (post, re_)):
                    if not seg: continue
                    if st0 == rs: parts.append([seg, st0, rr, seg, rr, '名詞', 'ruby']); continue
                    rd2 = ''.join(kata2hira(w.feature.kana or w.surface) for w in tagger(seg))
                    parts.append([seg, st0, rd2, seg, rd2, '名詞', 'split'])
                merged[a:a+1] = parts
                continue
            if kana_only(pre) and kana_only(post):
                new = kata2hira(pre) + rr + kata2hira(post)
                if t[3] == t[0]: t[4] = new
                elif t[3].startswith(pre + text[rs:re_]):
                    t[4] = kata2hira(pre) + rr + t[3][len(pre) + re_ - rs:] if kana_only(t[3][len(pre) + re_ - rs:]) else t[4]
                t[2] = new
                continue
        print('ruby not applied:', text[rs:re_], rr, [merged[k][0] for k in idx], file=sys.stderr)
    # emit tokens
    out, p, unknown = [], 0, 0
    for surf, st, rd, lem, lrd, p1, p2 in merged:
        if st > p: out.append(text[p:st])
        if surf in FIX and p2 in ('split', 'ruby') or (surf in FIX and len(surf) == 1): rd = FIX[surf]
        if not has_kanji(surf) or not rd:
            out.append(surf)
        else:
            segs = seg_or_group(surf, rd)
            tok = {'t': surf, 'r': rd, 's': segs, 'u': units_for(segs)}
            key = lem + '|' + lrd
            if p2 == 'counter':
                # a missed counter counts against the counter's card, if the deck has one
                ctr = surf.lstrip('0123456789０１２３４５６７８９一二三四五六七八九十百千何')
                cb = tok['u'][-1][1] if tok['u'] else ''
                ck = [w['w'] + '|' + w['r'] for w in DECK if w['w'] == ctr and w['r'] == cb]
                if ck: tok['k'] = ck[0]
            elif lem and lrd and has_kanji(lem):
                tok['k'] = key
                if key not in DECK_KEYS:
                    unknown += 1
                    if lem != surf:
                        bs = seg_or_group(lem, lrd)
                        tok['b'] = [lem, lrd, bs, units_for(bs)]
            out.append(tok)
        p = st + len(surf)
    if p < len(text): out.append(text[p:])
    # join adjacent plain strings
    tokens = []
    for x in out:
        if isinstance(x, str) and tokens and isinstance(tokens[-1], str): tokens[-1] += x
        else: tokens.append(x)
    tag_names.tag_lists([tokens])  # person names: underlined, never asked
    json.dump({'format': 'kanji-reader', 'v': 1, 'title': title, 'tokens': tokens},
              open(dst, 'w'), ensure_ascii=False, separators=(',', ':'))
    words = [t for t in tokens if isinstance(t, dict)]
    print(f'{len(words)} kanji words, {unknown} not in the deck', file=sys.stderr)

if __name__ == '__main__':
    # optional 4th arg: corrections file, lines like  重そう=おもそう 重い おもい
    if len(sys.argv) > 4:
        for line in open(sys.argv[4], encoding='utf-8'):
            if '\t' in line and not line.startswith('#'):
                f, r = line.rstrip('\n').split('\t', 1); REPL.append((f, r)); continue
            m = re.match(r'(\S+)=(\S+)(?:\s+(\S+)\s+(\S+))?', line.strip())
            if m:
                FIX[m.group(1)] = m.group(2)
                if m.group(3): FIX_BASE[m.group(1)] = m.group(3); FIX_BASE_R[m.group(1)] = m.group(4)
    main(sys.argv[1], sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else 'Imported text')
