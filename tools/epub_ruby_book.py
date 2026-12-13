#!/usr/bin/env python3
"""Convert a fully-furiganaed EPUB (every kanji in <ruby><rb>..</rb><rt>..</rt></ruby>) into a
kanji-reader book. Readings come from the book; the tokenizer only decides word boundaries.

usage: epub_ruby_book.py book.epub out.json BOOK_ID "Title" file1.xhtml file2.xhtml ...
Chapters start at every <h2> (第N章); paragraphs before the first <h2> of a file become their own
chapter titled by the file's <h1> (front matter) or are kept as the start of chapter 1.
"""
import sys, re, json, zipfile, html
sys.path.insert(0, '/home/claude/build')
import jlib
from jlib import is_kanji, kata2hira, base_reading
import fugashi

TG = fugashi.Tagger()
DECK = json.load(open('/home/claude/app/data/words.json'))
DECK_KEYS = {w['w'] + '|' + w['r'] for w in DECK}
for w in DECK:
    for t, rt in w['s']:
        if rt and len(t) == 1: jlib.READ_COUNT[(t, rt)] += 1

def parse_para(frag):
    """HTML fragment → (plain text, per-char ruby list: list of (start, end, reading))."""
    frag = re.sub(r'<sup>.*?</sup>', '', frag, flags=re.S)           # footnote markers
    frag = re.sub(r'<span[^>]*pagebreak[^>]*/>', '', frag)
    out, rubies, pos = [], [], 0
    for m in re.finditer(r'<ruby><rb>(.*?)</rb><rt>(.*?)</rt></ruby>|<[^>]+>|([^<]+)', frag, flags=re.S):
        if m.group(1) is not None:
            base = html.unescape(re.sub(r'<[^>]+>', '', m.group(1))); rd = kata2hira(html.unescape(re.sub(r'<[^>]+>', '', m.group(2))))
            rubies.append((pos, pos + len(base), rd)); out.append(base); pos += len(base)
        elif m.group(3) is not None:
            t = html.unescape(m.group(3)).replace('\n', '')
            out.append(t); pos += len(t)
    return ''.join(out), rubies

def tokens_for(text, rubies):
    rmap = {}
    for st, en, rd in rubies: rmap[st] = (en, rd)
    toks, p = [], 0
    for w in TG(text):
        j = text.find(w.surface, p)
        if j < 0: continue
        if j > p: toks.append(text[p:j])
        surf = w.surface; p = j + len(surf)
        if not any(is_kanji(c) for c in surf):
            toks.append(surf); continue
        segs, i, ok = [], 0, True
        while i < len(surf):
            r = rmap.get(j + i)
            if r and r[0] <= j + len(surf):
                segs.append([text[j + i:r[0]], r[1]]); i = r[0] - j
            else:
                c = surf[i]
                if is_kanji(c): ok = False; segs.append([c, None])
                elif segs and segs[-1][1] is None: segs[-1][0] += c
                else: segs.append([c, None])
                i += 1
        if not ok:
            # a kanji with no ruby of its own (rare): fall back to the tokenizer reading for the whole word
            rd = kata2hira(w.feature.kana or '')
            if not rd: toks.append(surf); continue
            segs = jlib.segment(surf, rd) or [[surf, rd]]
        reading = ''.join(r if r else kata2hira(x) for x, r in segs)
        units = []
        for x, r in segs:
            if not r: continue
            units.append([x, base_reading(x, r), r] if len(x) == 1 and is_kanji(x) else [x, r, r])
        f = w.feature
        lem, lrd = f.orthBase or surf, kata2hira(f.kanaBase or '')
        key = surf + '|' + reading if (lem == surf or not lrd) else lem + '|' + lrd
        tok = {'t': surf, 'r': reading, 's': segs, 'u': units, 'k': key}
        if key not in DECK_KEYS and lem != surf and lrd and any(is_kanji(c) for c in lem):
            bs = jlib.segment(lem, lrd) or [[lem, lrd]]
            tok['b'] = [lem, lrd, bs, [[x, base_reading(x, r), r] if len(x) == 1 and is_kanji(x) else [x, r, r] for x, r in bs if r]]
        toks.append(tok)
    if p < len(text): toks.append(text[p:])
    return toks

def main(epub, out, book_id, title, files):
    z = zipfile.ZipFile(epub)
    chapters = []
    for fn in files:
        doc = z.read('OEBPS/' + fn).decode('utf-8')
        body = doc[doc.find('<body'):]
        h1 = re.search(r'<h1[^>]*>(.*?)</h1>', body, flags=re.S)
        book = parse_para(h1.group(1))[0].strip() if h1 else ''
        cur = None
        for m in re.finditer(r'<(h1|h2|p)\b([^>]*)>(.*?)</\1>', body, flags=re.S):
            tag, attrs, inner = m.groups()
            if tag == 'h1': continue
            cls = re.search(r'class="([^"]+)"', attrs)
            if cls and re.match(r'(note|linef|fn)', cls.group(1)): continue   # footnotes
            text, rubies = parse_para(inner)
            text = text.strip()
            if not text: continue
            if tag == 'h2':
                if cur and cur['title'] == book and not cur['paras_have_verses']:
                    # a book's own introduction: keep it at the start of chapter 1
                    intro = cur['paras']; chapters.pop()
                else: intro = []
                cur = {'title': f'{book}　{text}', 'paras': intro, 'paras_have_verses': True}
                chapters.append(cur); continue
            if cur is None:
                cur = {'title': book or fn, 'paras': [], 'paras_have_verses': False}; chapters.append(cur)
            # drop the verse number
            mm = re.match(r'(\d+)\s+', text)
            if mm:
                cut = mm.end(); text = text[cut:]
                rubies = [(a - cut, b - cut, r) for a, b, r in rubies if a >= cut]
            cur['paras'].append((text, rubies))
    book_out = {'format': 'kanji-reader-book', 'v': 1, 'id': book_id, 'title': title, 'chapters': []}
    n_words = 0
    for n, ch in enumerate(chapters):
        toks = []
        for text, rubies in ch['paras']:
            toks.append('　'); toks += tokens_for(text, rubies); toks.append('\n')
        merged = []
        for x in toks:
            if isinstance(x, str) and merged and isinstance(merged[-1], str): merged[-1] += x
            else: merged.append(x)
        n_words += sum(isinstance(x, dict) for x in merged)
        book_out['chapters'].append({'id': f'c{n:03d}', 'n': n, 'title': ch['title'], 'tokens': merged})
    json.dump(book_out, open(out, 'w'), ensure_ascii=False, separators=(',', ':'))
    print(len(chapters), 'chapters,', n_words, 'kanji words', file=sys.stderr)

if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4], sys.argv[5:])
