"""Group 1 fps OCR frames into distinct screens and print a compact, filtered timeline.

usage: python screens.py <ocr.jsonl> <out.md> [--kind video|screen|meeting] [ratio] [--raw] [--dropped <file>]
A new screen starts when the OCR text differs from the previous frame's
(SequenceMatcher ratio below `ratio`). Each screen keeps its LAST frame
(text being typed is fullest at the end) and lists only its new lines.

The ratio follows the source: --kind video or screen (the default) uses 0.7; --kind meeting uses
0.35, because a call keeps changing text the talk does not (captions, a clock, video tiles, chat):
on a 98-minute meeting 0.7 gave 1636 screens and 0.35 gave 205. An explicit ratio overrides --kind.

Noise filter (off with --raw), applied to each screen's lines:
  - a line already shown on any earlier screen, nearly the same (OCR jitter), or mostly made of
    text already shown (a fragment of an earlier line), is dropped;
  - a line made mostly of symbols, or a fragment shorter than a word, is dropped;
  - URLs, paths, commands and lines whose numbers changed are never treated as noise.
--dropped writes every dropped line with its reason, to check that nothing useful was cut.
"""
import json, re, sys
from difflib import SequenceMatcher

args = sys.argv[1:]
RAW = '--raw' in args
DROPPED = args[args.index('--dropped') + 1] if '--dropped' in args else None
KIND = args[args.index('--kind') + 1] if '--kind' in args else 'video'
KIND_RATIO = {'video': 0.7, 'screen': 0.7, 'meeting': 0.35}
if KIND not in KIND_RATIO:
    sys.exit(f'--kind must be video, screen or meeting, not {KIND!r}')
pos = [a for i, a in enumerate(args) if not a.startswith('--') and (i == 0 or args[i - 1] not in ('--dropped', '--kind'))]
src, out = pos[0], pos[1]
RATIO = float(pos[2]) if len(pos) > 2 else KIND_RATIO[KIND]
NEAR = 0.85  # two lines this similar, with the same numbers, count as the same line
SHOWN = 0.8  # a line whose 5-letter pieces were already shown at least this much repeats old text
MIN_LETTERS = 3  # a fragment with fewer letters is noise (unless it is a number or a URL)


def norm(s):
    return re.sub(r'[^a-z0-9]+', '', s.lower())


def lnorm(s):  # line identity: any script, case-folded, no spaces or punctuation
    return re.sub(r'[\W_]+', '', s.casefold())


URLISH = re.compile(r'https?://|www\.|\b[\w-]+\.(com|org|net|io|dev|ai|app|co|tr|edu|gov)\b|[\\/][\w.-]+[\\/]'
                    r'|^\s*[$>#]\s|\s--?[a-z]|^\s*/[a-z]|\b(npm|npx|pip|git|claude|python|cd|curl|winget|brew)\s', re.I)


def grams(n):
    return {n[i:i + 5] for i in range(len(n) - 4)}


seen_grams, seen_nums, seen_text = set(), set(), ['']


def keep_reason(line, seen, seen_by_len):
    """None to keep the line, else the reason it is dropped."""
    n = lnorm(line)
    if not n:
        return 'empty'
    if n in seen:
        return 'seen'
    if URLISH.search(line):
        return None  # URLs, paths and commands: only exact repeats are dropped
    letters = sum(ch.isalpha() for ch in line)
    digits = re.findall(r'\d+', line)
    visible = sum(not ch.isspace() for ch in line)
    if not digits and (letters < MIN_LETTERS or len({ch for ch in line.casefold() if ch.isalpha()}) < 3):
        return 'short'
    if not digits and letters < 0.5 * visible:
        return 'symbols'
    if digits and letters + sum(map(len, digits)) < 0.5 * visible:
        return 'symbols'
    nums = ' '.join(digits)
    if all(d in seen_nums for d in digits):
        if len(n) < 12:
            if n in seen_text[0]:
                return 'shown'
        else:
            g = grams(n)
            if sum(x in seen_grams for x in g) >= SHOWN * len(g):
                return 'shown'
    for L in range(int(len(n) * 0.8), int(len(n) * 1.25) + 1):
        for m, mnums in seen_by_len.get(L, ()):
            if mnums == nums and SequenceMatcher(None, n, m, autojunk=False).ratio() >= NEAR:
                return 'near ' + m[:40]
    return None


rows = [json.loads(l) for l in open(src, encoding='utf-8') if l.strip()]
for i, r in enumerate(rows):
    # f_N is second N-1. Read from the name, not the row: a workday session keeps a frame only when
    # the screen reached a new state, so its frames have gaps and the row number is not the time.
    m = re.fullmatch(r'f_(\d+)\.jpg', r.get('frame', ''), re.I)
    r['t'] = int(m[1]) - 1 if m else i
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


seen, seen_by_len, lines_out, dropped = set(), {}, [], []
for sc in screens:
    last = sc['last']
    if RAW:
        new = [l for l in last['lines'] if norm(l) and norm(l) not in seen]
        seen.update(norm(l) for l in last['lines'])
    else:
        new = []
        for l in last['lines']:
            why = keep_reason(l, seen, seen_by_len)
            n = lnorm(l)
            if n and n not in seen:
                seen.add(n)
                seen_text[0] += n + '|'
                seen_by_len.setdefault(len(n), []).append((n, ' '.join(re.findall(r'\d+', l))))
            seen_grams.update(grams(n))
            seen_nums.update(re.findall(r'\d+', l))
            if why:
                if why not in ('empty', 'seen'):
                    dropped.append(f"{last['frame']}\t{why}\t{l}")
            else:
                new.append(l)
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
if DROPPED:
    open(DROPPED, 'w', encoding='utf-8').write('\n'.join(dropped) + '\n')
print(f'{len(rows)} frames -> {len(screens)} screens; {sum(len(x) for x in lines_out)} chars'
      + ('' if RAW else f'; {len(dropped)} noisy lines dropped'))
