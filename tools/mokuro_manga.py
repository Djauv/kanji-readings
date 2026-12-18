#!/usr/bin/env python3
"""Turn mokuro OCR output for one manga volume into a manga file for the kanji readings app.

usage: mokuro_manga.py VOLUME.mokuro output.json "Title"
       mokuro_manga.py _ocr/VOLUME_FOLDER output.json "Title"   (older mokuro: one JSON per page)

The output holds the text of every speech bubble with readings, plus where each bubble sits on its page.
The page images are not included: import them into the app alongside this file.
"""
import sys, os, json, glob, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import make_reader


def load_pages(src):
    if os.path.isdir(src):
        pages = []
        for f in sorted(glob.glob(os.path.join(src, '*.json'))):
            p = json.load(open(f, encoding='utf-8'))
            p.setdefault('img_path', os.path.splitext(os.path.basename(f))[0] + '.jpg')
            pages.append(p)
        return pages
    return json.load(open(src, encoding='utf-8'))['pages']


def block_text(b):
    # mokuro splits a bubble into lines; manga lines run straight on, so join without spaces
    return ''.join(l.strip() for l in b.get('lines', [])).replace('\n', '')


def main(src, dst, title):
    pages = load_pages(src)
    texts = []
    for p in pages:
        for b in p.get('blocks', []):
            texts.append(block_text(b))
    # tokenize all bubbles in one pass, one bubble per line, then split the tokens back up
    with tempfile.TemporaryDirectory() as td:
        tin, tout = os.path.join(td, 'in.txt'), os.path.join(td, 'out.json')
        open(tin, 'w', encoding='utf-8').write('\n'.join(texts) + '\n')
        make_reader.main(tin, tout, title)
        tokens = json.load(open(tout, encoding='utf-8'))['tokens']
    per, curb = [], []
    for t in tokens:
        if isinstance(t, str):
            parts = t.split('\n')
            for k, part in enumerate(parts):
                if part: curb.append(part)
                if k < len(parts) - 1: per.append(curb); curb = []
        else:
            curb.append(t)
    if curb: per.append(curb)
    assert len(per) >= len(texts), (len(per), len(texts))
    out, bi = [], 0
    for p in pages:
        blocks = []
        for b in p.get('blocks', []):
            toks = per[bi]; bi += 1
            if not ''.join(x if isinstance(x, str) else x['t'] for x in toks).strip(): continue
            blocks.append({'box': [round(v) for v in b['box']], 'v': 1 if b.get('vertical') else 0, 'tokens': [compact(t) for t in toks]})
        out.append({'img': os.path.basename(p.get('img_path', '')), 'w': p.get('img_width'), 'h': p.get('img_height'), 'blocks': blocks})
    json.dump({'format': 'kanji-manga', 'v': 1, 'title': title, 'pages': out}, open(dst, 'w', encoding='utf-8'),
              ensure_ascii=False, separators=(',', ':'))
    n = sum(len(p['blocks']) for p in out)
    print(f'{len(out)} pages, {n} bubbles', file=sys.stderr)


def compact(t):
    if isinstance(t, str): return t
    c = dict(t); r = ''.join(rr or x for x, rr in t['s'])
    if c.get('r') == r: del c['r']
    if c.get('u') == [[x, rr, rr] for x, rr in t['s'] if rr]: del c['u']
    if t.get('k') == t['t'] + '|' + t['r']: del c['k']
    return c


if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else 'Manga')
