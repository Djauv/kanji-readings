import json, sys
def compact(t):
    if isinstance(t, str): return t
    c = dict(t); r = ''.join(rr or x for x, rr in t['s'])
    if c.get('r') == r: del c['r']
    if c.get('u') == [[x, rr, rr] for x, rr in t['s'] if rr]: del c['u']
    if t.get('k') == t['t'] + '|' + t['r']: del c['k']
    return c
b = json.load(open(sys.argv[1]))
for ch in b['chapters']: ch['tokens'] = [compact(t) for t in ch['tokens']]
json.dump(b, open(sys.argv[2], 'w'), ensure_ascii=False, separators=(',', ':'))
