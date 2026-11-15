"""Build a left-to-right bilingual lesson page from lesson.json + transcript.txt, and check coverage.

Usage: python lesson-build.py <lesson.json> <transcript.txt> <out.html>
Every transcript line must fall inside some card's "covers" range; unmapped lines are printed and the
exit code is 1, so a dropped part of the video cannot go unnoticed.
"""
import html, json, re, sys

src, tr_path, out = sys.argv[1:4]
L = json.load(open(src, encoding='utf-8'))
vid = L.get('video_id')  # YouTube id; without one, times are shown as plain text


def sec(t):
    p = [int(x) for x in t.split(':')]
    return p[0] * 60 + p[1] if len(p) == 2 else p[0] * 3600 + p[1] * 60 + p[2]


def link(t):
    if not vid:
        return f'<span>{t}</span>'
    return f'<a href="https://www.youtube.com/watch?v={vid}&t={sec(t)}s" target="_blank" rel="noopener">{t}</a>'


def bi(d, tag='span', cls=''):
    c = f' class="{cls}"' if cls else ''
    return ''.join(f'<{tag}{c} data-l="{l}" lang="{l}">{d[l]}</{tag}>' for l in ('en', 'tr') if l in d)


# transcript and coverage
lines = []
for raw in open(tr_path, encoding='utf-8-sig'):
    m = re.match(r'\[(\d\d:\d\d(?::\d\d)?)\]\s*(.*)', raw.strip())
    if m:
        lines.append((m[1], m[2]))
ranges = []
for i, c in enumerate(L['cards']):
    for r in c['covers']:
        a, b = r.split('-')
        ranges.append((sec(a), sec(b), i))
unmapped = [(t, s) for t, s in lines if not any(a <= sec(t) <= b for a, b, _ in ranges)]
mapped = len(lines) - len(unmapped)

# cards
parts = []
for i, c in enumerate(L['cards']):
    extra = c.get('extra')
    ts = ' · '.join(link(x['at']) + (' ' + bi(x) if 'en' in x else '') for x in c.get('t', []))
    body = ''.join(bi(b, 'div', 'body') for b in c['body'])
    fig = f'<figure><img src="{c["img"]}" alt=""></figure>' if c.get('img') else ''
    shared = c.get('shared', '')
    key = bi(c['key'], 'p', 'key') if c.get('key') else ''
    det = ''
    if c.get('details'):
        det = ('<details class="more"><summary>' + bi({'en': 'Details', 'tr': 'Ayrıntılar'}) + '</summary>'
               + bi(c['details'], 'div') + '</details>')
    parts.append(
        f'<section class="step{" extra" if extra else ""}">'
        f'<span class="num"><b>{"+" if extra else i + 1}</b>{bi(c["kicker"])}</span>'
        f'<h2>{bi(c["title"])}</h2>{body}{shared}{fig}{key}{det}'
        f'<div class="t">{ts}</div></section>')
track = '\n<div class="arrow">→</div>\n'.join(parts)
track = re.sub(r'@(\d\d:\d\d)', lambda m: link(m[1]), track)  # "@03:04" in card text becomes a video link

gloss = ''.join(f'<div class="g"><dt>{bi(g["term"]) if isinstance(g["term"], dict) else g["term"]}</dt>'
                f'{bi(g["def"], "dd")}</div>' for g in L['glossary'])
trans = ''.join(f'<div class="tl">{link(t)}<span>{html.escape(s)}</span></div>' for t, s in lines)
cov = {'en': f'Coverage: {mapped} of {len(lines)} transcript lines are covered by a step.',
       'tr': f'Kapsama: transkriptin {len(lines)} satırının {mapped} tanesi bir adıma bağlı.'}

page = open(__file__.replace('lesson-build.py', 'lesson-template.html'), encoding='utf-8').read()
for k, v in {'TITLE_EN': L['title']['en'], 'TITLE_TR': L['title']['tr'], 'H1': bi(L['title']),
             'SUB': bi(L['sub']), 'TRACK': track, 'GLOSS': gloss, 'TRANSCRIPT': trans,
             'TRANS_LANG': L['language'], 'COVERAGE': bi(cov)}.items():
    page = page.replace('{{' + k + '}}', v)
open(out, 'w', encoding='utf-8').write(page)

print(f'cards: {len(L["cards"])}  coverage: {mapped}/{len(lines)}')
for t, s in unmapped:
    print(f'  UNMAPPED [{t}] {s}')
sys.exit(1 if unmapped else 0)
