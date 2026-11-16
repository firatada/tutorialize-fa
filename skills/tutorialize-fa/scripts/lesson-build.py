"""Build a left-to-right bilingual lesson page from lesson.json + transcript.txt, and check coverage.

Usage: python lesson-build.py <lesson.json> <transcript.txt> <out.html>
Every transcript line must fall inside some card's "covers" range; unmapped lines are printed and the
exit code is 1, so a dropped part of the recording cannot go unnoticed.

Times are mm:ss or hh:mm:ss everywhere: transcript lines "[mm:ss] text" or "[hh:mm:ss] text",
"covers" ranges, "t" entries and "@mm:ss" / "@hh:mm:ss" in card text.
Plain-text fields (title, kicker, glossary term, "t" labels, alt) are escaped; body, key, details,
sub and glossary definitions are HTML. Data the page script reads is embedded as escaped JSON.
Refuses (exit 2, no page written) when an image a card shows is not the file pii.py last wrote, as
recorded in lesson.json "pii"; warns when that pass ran with --off or without OCR.
"""
import hashlib, html, json, os, re, sys

src, tr_path, out = sys.argv[1:4]
L = json.load(open(src, encoding='utf-8'))
vid = L.get('video_id')  # YouTube id; without one, times are shown as plain text
TIME = r'\d\d:\d\d(?::\d\d)?'

# visible wording that names the source; the default keeps the original "video" wording
WORDS = {
    'video': ({'en': 'Words used in the video', 'tr': 'Videoda geçen kelimeler'},
              {'en': "Full transcript (as spoken, in the video's language)", 'tr': 'Tam döküm (videonun dilinde, söylendiği gibi)'}),
    'meeting': ({'en': 'Words used in the meeting', 'tr': 'Toplantıda geçen kelimeler'},
                {'en': "Full transcript (as spoken, in the meeting's language)", 'tr': 'Tam döküm (toplantının dilinde, söylendiği gibi)'}),
    'recording': ({'en': 'Words used in the recording', 'tr': 'Kayıtta geçen kelimeler'},
                  {'en': "Full transcript (as spoken, in the recording's language)", 'tr': 'Tam döküm (kaydın dilinde, söylendiği gibi)'}),
}
kind = L.get('source_kind', 'video')
if kind not in ('video', 'meeting', 'screen', 'audio'):
    sys.exit(f'source_kind must be video, meeting, screen or audio, not {kind!r}')
gloss_h, full_h = WORDS[kind if kind in WORDS else 'recording']

# personal data: every image the page shows must be the file pii.py wrote; otherwise no page is built
imgs = list(dict.fromkeys(c['img'] for c in L['cards'] if c.get('img')))
if imgs:
    root = os.path.dirname(os.path.abspath(src))
    pii = L.get('pii') or {}
    stale = [i for i in imgs if not os.path.exists(os.path.join(root, i)) or pii.get('images', {}).get(i) !=
             hashlib.sha256(open(os.path.join(root, i), 'rb').read()).hexdigest()[:16]]
    if stale:
        print('REFUSED: these images have not been through the personal data pass (or changed after it):\n  '
                 + '\n  '.join(stale) + f'\nrun: python {os.path.join(os.path.dirname(os.path.abspath(__file__)), "pii.py")} '
                 f'{src} <work-dir>', file=sys.stderr)
        sys.exit(2)
    if pii.get('mode') == 'off':
        print('WARNING: the personal data pass was turned OFF for this lesson (pii.py --off); '
              'its images are NOT blurred.')
    elif not pii.get('ocr'):
        print('WARNING: the personal data pass ran without OCR, so layers 1 and 2 did not run; '
              'only the visual check (layer 3) protects these images.')


def sec(t):
    p = [int(x) for x in t.split(':')]
    return p[0] * 60 + p[1] if len(p) == 2 else p[0] * 3600 + p[1] * 60 + p[2]


def link(t):
    if not vid:
        return f'<span class="at">{t}</span>'
    return f'<a href="https://www.youtube.com/watch?v={vid}&t={sec(t)}s" target="_blank" rel="noopener">{t}</a>'


def q(s):
    return html.escape(s, quote=True)


def bi(d, tag='span', cls='', text=False):
    """One element per language; text=True escapes plain-text fields."""
    if isinstance(d, str):
        d = {'en': d, 'tr': d}
    c = f' class="{cls}"' if cls else ''
    f = html.escape if text else str
    return ''.join(f'<{tag}{c} data-l="{l}" lang="{l}">{f(d[l])}</{tag}>' for l in ('en', 'tr') if l in d)


# transcript and coverage
lines = []
for raw in open(tr_path, encoding='utf-8-sig'):
    m = re.match(rf'\[({TIME})\]\s*(.*)', raw.strip())
    if m:
        lines.append((m[1], m[2]))
ranges = []
for i, c in enumerate(L['cards']):
    for r in c['covers']:  # may be empty (a summary card) or hold several ranges
        a, b = r.split('-')
        ranges.append((sec(a), sec(b), i))
unmapped = [(t, s) for t, s in lines if not any(a <= sec(t) <= b for a, b, _ in ranges)]
mapped = len(lines) - len(unmapped)

# cards; steps are numbered among steps only, so a + card between steps does not shift them
parts, n = [], 0
for c in L['cards']:
    extra = c.get('extra')
    if not extra:
        n += 1
    ts = ' · '.join(link(x['at']) + (' ' + bi(x, text=True) if 'en' in x else '') for x in c.get('t', []))
    body = ''.join(bi(b, 'div', 'body') for b in c['body'])
    fig = ''
    if c.get('img'):
        alt = c.get('alt', '')
        alt = alt if isinstance(alt, dict) else {'en': alt, 'tr': alt}
        fig = (f'<figure><img src="{q(c["img"])}" alt="{q(alt.get("en", ""))}" '
               f'data-alt-en="{q(alt.get("en", ""))}" data-alt-tr="{q(alt.get("tr", alt.get("en", "")))}"></figure>')
    shared = c.get('shared', '')
    key = bi(c['key'], 'p', 'key') if c.get('key') else ''
    det = ''
    if c.get('details'):
        det = ('<details class="more"><summary>' + bi({'en': 'Details', 'tr': 'Ayrıntılar'}) + '</summary>'
               + bi(c['details'], 'div') + '</details>')
    parts.append(
        f'<section class="step{" extra" if extra else ""}">'
        f'<span class="num"><b>{"+" if extra else n}</b>{bi(c["kicker"], text=True)}</span>'
        f'<h2>{bi(c["title"], text=True)}</h2>{body}{shared}{fig}{key}{det}'
        f'<div class="t">{ts}</div></section>')
track = '\n<div class="arrow">→</div>\n'.join(parts)
track = re.sub(rf'@({TIME})', lambda m: link(m[1]), track)  # "@03:04" or "@01:03:04" becomes a time link

gloss = ''.join(f'<div class="g"><dt>{bi(g["term"], text=True) if isinstance(g["term"], dict) else html.escape(g["term"])}</dt>'
                f'{bi(g["def"], "dd")}</div>' for g in L['glossary'])
trans = ''.join(f'<div class="tl">{link(t)}<span>{html.escape(s)}</span></div>' for t, s in lines)
hms = ' hms' if any(t.count(':') == 2 for t, _ in lines) else ''  # wider time column for hh:mm:ss
cov = {'en': f'Coverage: {mapped} of {len(lines)} transcript lines are covered by a step.',
       'tr': f'Kapsama: transkriptin {len(lines)} satırının {mapped} tanesi bir adıma bağlı.'}

# data read by the page script: JSON with <, > and & escaped, so no value can end the script element
data = json.dumps({'title': L['title']}, ensure_ascii=False)
data = data.replace('<', '\\u003c').replace('>', '\\u003e').replace('&', '\\u0026')

vals = {'TITLE_EN': html.escape(L['title']['en']), 'H1': bi(L['title'], text=True),
        'SUB': bi(L['sub']), 'TRACK': track, 'GLOSS': gloss, 'TRANSCRIPT': trans, 'TL_CLASS': hms,
        'TRANS_LANG': html.escape(L['language'], quote=True), 'COVERAGE': bi(cov),
        'GLOSS_H': bi(gloss_h), 'FULL_H': bi(full_h), 'DATA': data}
page = open(__file__.replace('lesson-build.py', 'lesson-template.html'), encoding='utf-8').read()
page = re.sub(r'\{\{(\w+)\}\}', lambda m: vals[m[1]], page)  # one pass: a value is never re-scanned
open(out, 'w', encoding='utf-8').write(page)

print(f'cards: {len(L["cards"])}  coverage: {mapped}/{len(lines)}')
for t, s in unmapped:
    print(f'  UNMAPPED [{t}] {s}')
sys.exit(1 if unmapped else 0)
