"""Group 1 fps OCR frames into distinct screens and print a compact timeline.

usage: python screens.py <ocr.jsonl> <out.md> [ratio]
A new screen starts when the OCR text differs from the previous frame's
(SequenceMatcher ratio below `ratio`). Each screen keeps its LAST frame
(text being typed is fullest at the end) and lists only the lines that the
previous kept screen did not already show.
"""
import json, re, sys
from difflib import SequenceMatcher

src, out = sys.argv[1], sys.argv[2]
RATIO = float(sys.argv[3]) if len(sys.argv) > 3 else 0.8


def norm(s):
    return re.sub(r'[^a-z0-9]+', '', s.lower())


rows = [json.loads(l) for l in open(src, encoding='utf-8') if l.strip()]
for i, r in enumerate(rows):
    r['t'] = i  # f_0001 is second 0 at fps=1
    r['n'] = norm(' '.join(r['lines']))

screens, cur = [], None
for r in rows:
    if cur and SequenceMatcher(None, cur['last']['n'], r['n'], autojunk=False).ratio() >= RATIO:
        cur['last'] = r
    else:
        cur = {'first': r, 'last': r}
        screens.append(cur)


def mmss(t):
    return f'{t // 60:02d}:{t % 60:02d}'


seen, lines_out = set(), []
for sc in screens:
    last = sc['last']
    new = [l for l in last['lines'] if norm(l) and norm(l) not in seen]
    for l in last['lines']:
        seen.add(norm(l))
    span = f"{mmss(sc['first']['t'])}-{mmss(last['t'])}"
    if not last['n']:
        body = '(no text)'
    elif not new:
        body = '(same text as before)'
    else:
        body = ' | '.join(new)
        if len(body) > 600:
            body = body[:600] + ' …'
    lines_out.append(f"- [{span}] {last['frame']}: {body}")

with open(out, 'w', encoding='utf-8') as f:
    f.write(f'{len(rows)} frames -> {len(screens)} screens (ratio {RATIO})\n\n')
    f.write('\n'.join(lines_out) + '\n')
print(f'{len(rows)} frames -> {len(screens)} screens; {sum(len(x) for x in lines_out)} chars')
