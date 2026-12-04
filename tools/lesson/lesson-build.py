"""Build a left-to-right bilingual lesson page from lesson.json + transcript.txt, and check coverage.

Usage: python lesson-build.py <lesson.json> <transcript.txt> <out.html>
                             [--md <out.md>] [--md-lang en|tr] [--no-screen-text] [--work <dir>]
                             [--notes <notes.json>]
                             [--source <name>] [--recorded <date>] [--people <"A, B">] [--duration <h:mm:ss>]
--md also writes the page for a reader that is a model, not a person: one language, the decisions,
open points and actions first, the steps after, the transcript left in its own file. Each picture
keeps its path, its description, and the words the shipped (already blurred) image still shows.
Every transcript line must fall inside some card's "covers" range; unmapped lines are printed and the
exit code is 1, so a dropped part of the recording cannot go unnoticed. With --screens <screens.md>
every screen the recording reached must meet a card's range too: the words and the screens are both
the record, and a silent session has only the screens.

--notes is the reader's own layer, kept out of lesson.json so the writer can never overwrite it:
{"edits": {"<path>.<lang>": {"text": "...", "was": "..."}}, "notes": {"page"|"cards.<i>": {"text": "..."}}}.
A correction is shown only where "was" still equals what the model wrote, and a card note only where
the card still carries the title it was written under: when the cards are written again the words
move, and a note pinned to the wrong sentence is worse than a note nobody can find. Whatever no
longer fits is listed at the end of the page instead of being dropped.

"actions" (optional) lists who has to do what next, each with whether its owner was in the meeting.
Times are mm:ss or hh:mm:ss everywhere: transcript lines "[mm:ss] text" or "[hh:mm:ss] text",
"covers" ranges, "t" entries and "@mm:ss" / "@hh:mm:ss" in card text.
Plain-text fields (title, kicker, glossary term, "t" labels, alt) are escaped; body, key, details,
sub and glossary definitions are HTML. Data the page script reads is embedded as escaped JSON.
Refuses (exit 2, no page written) when an image a card shows is not the file pii.py last wrote, as
recorded in lesson.json "pii"; warns when that pass ran with --off or without OCR.
"""
import hashlib, html, json, os, re, shutil, subprocess, sys, tempfile

argv = sys.argv[1:]
opts = {}
rest = []
i = 0
while i < len(argv):
    a = argv[i]
    if a == '--no-screen-text':
        opts['no-screen-text'] = True
    elif a.startswith('--'):
        i += 1
        opts[a[2:]] = argv[i] if i < len(argv) else ''
    else:
        rest.append(a)
    i += 1
if len(rest) != 3:
    sys.exit(__doc__)
src, tr_path, out = rest
L = json.load(open(src, encoding='utf-8'))
vid = L.get('video_id')  # YouTube id; without one, times are shown as plain text

# the reader's own layer: corrections to what the model wrote, and notes that are theirs alone
OVER = {'edits': {}, 'notes': {}}
if opts.get('notes') and os.path.exists(opts['notes']):
    try:
        OVER.update(json.load(open(opts['notes'], encoding='utf-8')))
    except Exception as e:
        print(f'WARNING: {opts["notes"]} could not be read ({e}); the page is built without it.')
EDITS, MINE = OVER.get('edits') or {}, OVER.get('notes') or {}
# What the reader has ticked off. It is theirs, like a correction or a note, so it lives in the same
# layer and the writer can never overwrite it; the page is built with it already applied, so a
# reopened page is right before any script runs.
DONE = set(k for k, v in (OVER.get('done') or {}).items() if v)
USED = set()  # what fitted; the rest is shown at the end of the page rather than thrown away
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


# A name is Title Case (user-facing-text.md) and the house standard is Chicago, so the short
# function words stay lowercase in the middle. A word that already carries a capital is left exactly
# as it was, so LOS360, KVKK, D3 and a person's name survive. Case is locale sensitive: Turkish
# needs i→İ and ı→I, which str.upper() gets wrong.
SMALL = {
 'en': {'a', 'an', 'the', 'and', 'or', 'nor', 'but', 'as', 'at', 'by', 'for', 'from', 'in', 'into',
        'of', 'off', 'on', 'onto', 'to', 'up', 'with', 'within', 'over', 'under', 'per', 'via',
        'versus', 'vs', 'against', 'about', 'after', 'before', 'between'},
 'tr': {'ve', 'ile', 'veya', 'ya', 'da', 'de', 'ki', 'mi', 'mı', 'mu', 'mü', 'için', 'gibi', 'ama',
        'fakat', 'ancak', 'göre', 'kadar'},
}
UP_TR = {'i': 'İ', 'ı': 'I'}
EDGES = '"\'“”‘’(){}[].,;:!?—–-'


def titlecase(text, lang='en'):
    small = SMALL.get(lang, SMALL['en'])
    words = re.split(r'(\s+)', text or '')
    said = [i for i, w in enumerate(words) if w.strip()]
    for n, i in enumerate(said):
        w = words[i]
        core = w.strip(EDGES)
        if not core or any(ch.isupper() for ch in core):
            continue  # the writer or the speaker already decided this word's shape
        if n not in (0, len(said) - 1) and core.lower() in small:
            continue
        first = UP_TR.get(core[0], core[0].upper()) if lang == 'tr' else core[0].upper()
        at = w.index(core)
        words[i] = w[:at] + first + core[1:] + w[at + len(core):]
    return ''.join(words)


def one_title(c):
    """The English title, which is how a card note knows the card it was written under."""
    t = c.get('title') or ''
    return t if isinstance(t, str) else (t.get('en') or next(iter(t.values()), ''))


def plain(h):
    """The words of a field without its markup: what a tooltip can show, and what typing the
    original back has to match."""
    t = re.sub(r'<[^>]+>', ' ', h)
    return re.sub(r'\s+', ' ', html.unescape(t)).strip()


def fixed(path, d):
    """The field as the reader left it. A correction carries the text it was made against, so one
    aimed at a sentence the writer has since replaced is left out instead of landing on the new one."""
    if isinstance(d, str):
        d = {'en': d, 'tr': d}
    if not path:
        return d, {}
    out, was = dict(d), {}
    for l in list(out):
        e = EDITS.get(f'{path}.{l}')
        if e and e.get('was') == out[l]:
            was[l] = out[l]
            out[l] = e.get('text', '')
            USED.add(f'{path}.{l}')
    return out, was


def bi(d, tag='span', cls='', text=False, path='', cast=None):
    """One element per language; text=True escapes plain-text fields. With a path the field is the
    reader's to change: the page edits it in place and saves it under that path. `cast` reshapes
    the words for the eye only, after the correction is in, so what is stored is never re-cased."""
    d, was = fixed(path, d)
    if cast:
        d = {l: cast(v, l) for l, v in d.items()}
    f = html.escape if text else str
    out = []
    for l in ('en', 'tr'):
        if l not in d:
            continue
        a = ''
        if path:
            a = f' data-edit="{path}.{l}"' + (' data-plain="1"' if text else '')
            if l in was:
                a += f' data-was="{q(plain(was[l]))}"'
        k = (cls + (' revised' if l in was else '')).strip()
        c = f' class="{k}"' if k else ''
        out.append(f'<{tag}{c} data-l="{l}" lang="{l}"{a}>{f(d[l])}</{tag}>')
    return ''.join(out)


NOTE_H = {'en': 'My note', 'tr': 'Notum'}
NOTE_ADD = {'en': 'Add a note', 'tr': 'Not ekle'}
APPLIED = {'en': 'Applied', 'tr': 'Uygulandı'}
IGNORED = {'en': 'Ignore', 'tr': 'Geç'}


def mark(path, cls, words):
    on = ' checked' if path in DONE else ''
    return (f'<label class="{cls}{" done" if on else ""}">'
            f'<input type="checkbox" class="tick" data-done="{path}"{on}>'
            f'{bi(words, text=True)}</label>')


def marks(ci):
    """The only things on a card that are about the world rather than the recording: the reader
    says the step was carried out, or that it is one to pass over. They are theirs, like a correction
    or a note, so they go to the same layer and the page is built with them already in place.
    Passing over comes first, because carried out is the one being looked for."""
    return ('<span class="marks">'
            + mark(f'cards.{ci}.skipped', 'appl skip', IGNORED)
            + mark(f'cards.{ci}', 'appl', APPLIED)
            + '</span>')


def note_block(key, under=None):
    """The reader's own note, which corrects nothing: it stands apart from the words the machine
    wrote, and is shown in both languages, because they wrote it once."""
    m = MINE.get(key) or {}
    t = (m.get('text') or '').strip()
    if t and under is not None and (m.get('under') or under) != under:
        t = ''  # written under a card the writer has since replaced; it is listed at the end instead
    if t:
        USED.add('note:' + key)
    body = '<br>'.join(html.escape(x) for x in t.split('\n'))
    under_a = f' data-under="{q(under)}"' if under is not None else ''
    return (f'<div class="mine{"" if t else " empty"}" data-note="{key}"{under_a}>'
            f'<div class="ml">{bi(NOTE_H, text=True)}'
            f'<button type="button" class="madd">{bi(NOTE_ADD, text=True)}</button></div>'
            f'<div class="mt">{body}</div></div>')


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

# --screens: the screens the recording reached (screens.md) must be in the lesson as well as the
# words. A person who works in silence leaves no transcript, so for them this is the whole of the
# gate; a screen belongs to a card when its stretch of time meets one of the card's ranges.
screens = []
if opts.get('screens'):
    for raw in open(opts['screens'], encoding='utf-8'):
        m = re.match(r'- \[(\d+:\d\d)-(\d+:\d\d)\] (\S+):', raw)
        if m:
            screens.append((m[1], m[2], m[3]))
screens_out = [(a, b, f) for a, b, f in screens if not any(x <= sec(b) and sec(a) <= y for x, y, _ in ranges)]

acts = L.get('actions') or []
obs = L.get('observations') or []
OBS_KINDS = {'risk': {'en': 'Risk', 'tr': 'Risk'},
             'gap': {'en': 'Gap', 'tr': 'Boşluk'},
             'suggestion': {'en': 'Suggestion', 'tr': 'Öneri'},
             'method': {'en': 'Method', 'tr': 'Yöntem'}}


def tick(path, body):
    """Work that can be finished carries the mark that it is. The box is the control and the text is
    its label, so a pointer, a tap and the keyboard all reach it, and a done item is still readable.
    The same path can be drawn twice (on its card and in the list at the end); the page keeps every
    copy of one path in step, so a tick is a tick wherever it is made."""
    on = ' checked' if path in DONE else ''
    return (f'<li class="todo{" done" if on else ""}">'
            f'<input type="checkbox" class="tick" data-done="{path}"{on}>'
            f'<span class="td">{body}</span></li>')


# An action or an observation was said at a moment, and a card covers a stretch of moments: the one
# that covers it shows it, under the step it came out of. The whole of both lists is still printed
# after the track, because a reader who wants them all should not have to walk the cards.
def whose(item):
    """The card whose `covers` holds the moment this was said, or None."""
    at = (item.get('at') or '').strip()
    if not at:
        return None
    try:
        when = sec(at)
    except Exception:
        return None
    for a, b, i in ranges:
        if a <= when <= b:
            return i
    return None


OUT_H = {'en': 'Out of this step', 'tr': 'Bu adımdan çıkanlar'}
ACT_K = {'en': 'Action', 'tr': 'Aksiyon'}
mine = {}
for ai, a in enumerate(acts):
    i = whose(a)
    if i is not None:
        who = (a.get('who') or '').strip()
        mine.setdefault(i, []).append(
            (f'actions.{ai}', 'act', bi(ACT_K, text=True),
             (f'<b>{html.escape(who)}</b> ' if who else '')
             + bi(a['what'], path=f'actions.{ai}.what')
             + (f' <span class="at-w">@{a["at"]}</span>' if a.get('at') else '')))
for oi, o in enumerate(obs):
    i = whose(o)
    if i is not None:
        who = (o.get('who') or '').strip()
        k = OBS_KINDS.get(o.get('kind'))
        mine.setdefault(i, []).append(
            (f'observations.{oi}', o.get('kind') or '', bi(k, text=True) if k else '',
             (f'<b>{html.escape(who)}</b> ' if who else '')
             + bi(o['what'], path=f'observations.{oi}.what')
             + (f' <span class="at-w">@{o["at"]}</span>' if o.get('at') else '')))

# The verbatim lines a card quotes are written inside its Details, where they are the longest thing
# in the card and the last thing found. They are pulled out and put under the picture instead, so
# the words and the moment they were said sit together. They are taken from the field as the writer
# wrote it, never from a correction, so a reader editing the prose can never delete them.
TALK = re.compile(r'<details class="source-excerpts">.*?</details>', re.S)
TALK_H = {'en': 'What was said', 'tr': 'İlgili konuşmalar'}


def split_talk(d):
    """(the prose, the quoted lines) of a details field, per language."""
    if isinstance(d, str):
        d = {'en': d, 'tr': d}
    prose, talk = {}, {}
    for l, v in d.items():
        found = TALK.search(v or '')
        prose[l] = TALK.sub('', v or '').strip()
        if found:
            talk[l] = re.sub(r'<summary>.*?</summary>',
                             '<summary>' + html.escape(TALK_H.get(l, TALK_H['en'])) + '</summary>',
                             found[0], count=1, flags=re.S)
    return prose, talk


# cards; steps are numbered among steps only, so a + card between steps does not shift them
parts, n = [], 0
for ci, c in enumerate(L['cards']):
    extra = c.get('extra')
    if not extra:
        n += 1
    ts = ' · '.join(link(x['at']) + (' ' + bi(x, text=True) if 'en' in x else '') for x in c.get('t', []))
    body = ''.join(bi(b, 'div', 'body', path=f'cards.{ci}.body.{bj}') for bj, b in enumerate(c['body']))
    fig = ''
    if c.get('img'):
        alt = c.get('alt', '')
        alt = alt if isinstance(alt, dict) else {'en': alt, 'tr': alt}
        fig = (f'<figure><img src="{q(c["img"])}" alt="{q(alt.get("en", ""))}" '
               f'data-alt-en="{q(alt.get("en", ""))}" data-alt-tr="{q(alt.get("tr", alt.get("en", "")))}"></figure>')
    shared = c.get('shared', '')
    key = bi(c['key'], 'p', 'key', path=f'cards.{ci}.key') if c.get('key') else ''
    det, talks, left = '', '', ''
    if c.get('details'):
        prose, quoted = split_talk(c['details'])
        if any(quoted.values()):
            talks = ''.join(f'<div class="talk" data-l="{l}" lang="{l}">{v}</div>'
                            for l, v in quoted.items() if v)
        if any(prose.values()):
            det = ('<details class="more"><summary>' + bi({'en': 'Details', 'tr': 'Ayrıntılar'})
                   + '</summary>' + bi(prose, 'div', path=f'cards.{ci}.details') + '</details>')
    if mine.get(ci):
        rows = ''.join(
            tick(path, (f'<span class="kind {html.escape(kind, quote=True)}">{label}</span> ' if label else '') + text)
            for path, kind, label, text in mine[ci])
        left = f'<div class="fromstep"><h4>{bi(OUT_H)}</h4><ul>{rows}</ul></div>'
    parts.append(
        f'<section class="step{" extra" if extra else ""}">'
        f'<span class="num"><b>{"+" if extra else n}</b>{bi(c["kicker"], text=True)}{marks(ci)}</span>'
        # the reader's own note sits under the mark it belongs to, not at the foot of the card
        f'{note_block(f"cards.{ci}", under=one_title(c))}'
        f'<h2>{bi(c["title"], text=True, path=f"cards.{ci}.title")}</h2>'
        f'{body}{shared}{fig}{talks}{key}{left}{det}'
        f'<div class="t">{ts}</div></section>')
track = '\n<div class="arrow">→</div>\n'.join(parts)
track = re.sub(rf'@({TIME})', lambda m: link(m[1]), track)  # "@03:04" or "@01:03:04" becomes a time link

# actions: who has to do what next. A meeting hands work to people in the room and to people only
# talked about, so each one says whether its owner was there; the absent are listed after the present.
actions = ''
if acts:
    owners, order = {}, []
    for a in acts:
        who = (a.get('who') or '').strip()
        if who not in owners:
            owners[who] = []
            order.append(who)
        owners[who].append(a)
    aid = {id(a): i for i, a in enumerate(acts)}  # by identity: two identical actions are still two
    rank = {w: i for i, w in enumerate(order)}  # the order they were written in, kept inside each group
    order.sort(key=lambda w: (not any(x.get('present', True) for x in owners[w]), rank[w]))
    AWAY = {'en': 'not in the meeting', 'tr': 'toplantıda yoktu'}
    NOBODY = {'en': 'Owner not named', 'tr': 'Sahibi söylenmedi'}
    blocks = []
    for who in order:
        # "not in the meeting" is said about a person; with nobody named there is nobody it is about
        away = '' if not who or any(x.get('present', True) for x in owners[who]) else \
            f'<span class="away">{bi(AWAY, text=True)}</span>'
        name = html.escape(who) if who else bi(NOBODY, text=True)
        items = []
        for a in owners[who]:
            ai = aid[id(a)]
            when = f' <span class="due">{bi(a["when"], path=f"actions.{ai}.when")}</span>' if a.get('when') else ''
            at = f' <span class="at-w">@{a["at"]}</span>' if a.get('at') else ''
            items.append(tick(f'actions.{ai}',
                                bi(a['what'], path=f'actions.{ai}.what') + when + at))
        blocks.append(f'<div class="a"><div class="an">{name}{away}</div><ul>{"".join(items)}</ul></div>')
    head = {'en': 'Actions from the meeting', 'tr': 'Toplantıdan çıkan aksiyonlar'}
    actions = (f'<section class="acts"><h3>{bi(head)}</h3><div class="aw">'
               + ''.join(blocks) + '</div></section>')
    actions = re.sub(rf'@({TIME})', lambda m: link(m[1]), actions)

# Observations: a point somebody raised about how something works, what it risks or how it could
# be done, which nobody took on as a task. An action has an owner; this has only a source. They are
# the first thing lost from a call, because nothing in the meeting marks them, so they get a section
# of their own beside the actions rather than a sentence buried in a card.
observations = ''
if obs:
    KINDS = OBS_KINDS
    SAID_BY = {'en': 'Nobody named', 'tr': 'Söyleyen yazılmamış'}
    by_who, who_order = {}, []
    for o in obs:
        w = (o.get('who') or '').strip()
        if w not in by_who:
            by_who[w] = []
            who_order.append(w)
        by_who[w].append(o)
    oid = {id(o): i for i, o in enumerate(obs)}
    blocks = []
    for who in who_order:
        rows = []
        for o in by_who[who]:
            i = oid[id(o)]
            k = KINDS.get(o.get('kind'))
            chip = f'<span class="kind {html.escape(o.get("kind") or "", quote=True)}">{bi(k, text=True)}</span> ' if k else ''
            at = f' <span class="at-w">@{o["at"]}</span>' if o.get('at') else ''
            rows.append(tick(f'observations.{i}',
                             chip + bi(o['what'], path=f'observations.{i}.what') + at))
        name = html.escape(who) if who else bi(SAID_BY, text=True)
        blocks.append(f'<div class="a"><div class="an">{name}</div><ul>{"".join(rows)}</ul></div>')
    head = {'en': 'Observations from the meeting', 'tr': 'Toplantıda çıkan tespitler'}
    why = {'en': 'Said in passing and taken on by nobody: risks, gaps, suggestions and ways of '
                 'working. Tick one when it has been dealt with.',
           'tr': 'Konuşurken söylenen, kimsenin iş olarak üstlenmediği noktalar: riskler, boşluklar, '
                 'öneriler ve çalışma yöntemleri. Ele alındığında işaretle.'}
    observations = (f'<section class="acts obs"><h3>{bi(head)}</h3><p class="t">{bi(why)}</p>'
                    f'<div class="aw">' + ''.join(blocks) + '</div></section>')
    observations = re.sub(rf'@({TIME})', lambda m: link(m[1]), observations)

gloss = ''.join(f'<div class="g"><dt>{bi(g["term"], text=True) if isinstance(g["term"], dict) else html.escape(g["term"])}</dt>'
                f'{bi(g["def"], "dd", path=f"glossary.{gi}.def")}</div>' for gi, g in enumerate(L.get('glossary') or []))
# Who said it is a thing on its own, not the first word of the sentence: the page renames every
# line of a speaker at once, and a search can tell a name from the same word inside a sentence.
SPK = re.compile(r'^(.{1,40}?):\s+')
given = {}
if opts.get('speakers'):  # from the app: the recording's own speaker ids, so a rename can go back
    try:
        given = {v: k for k, v in (json.loads(opts['speakers']) or {}).items() if v}
    except Exception as e:
        print(f'WARNING: --speakers could not be read ({e}); names are numbered by first line.')
heard, said = {}, []
for t, s in lines:
    m = SPK.match(s)
    who = m[1] if m else ''
    said.append((t, who, s[m.end():] if m else s))
    if who:
        heard[who] = heard.get(who, 0) + 1
# a prefix is a speaker only when it recurs: "Note: " at the top of one line is not a person
WHO = [w for w in dict.fromkeys(w for _, w, _ in said if w) if heard[w] > 1]
said = [(t, w if w in WHO else '', (f'{w}: ' if w and w not in WHO else '') + s) for t, w, s in said]
speakers = [{'name': w, 'id': given.get(w, '')} for w in WHO]
trans = ''.join(
    f'<div class="tl">{link(t)}<span class="tx">'
    + (f'<b class="sp" data-sp="{html.escape(w, quote=True)}">{html.escape(w)}</b>: ' if w else '')
    + f'{html.escape(s)}</span></div>' for t, w, s in said)
hms = ' hms' if any(t.count(':') == 2 for t, _ in lines) else ''  # wider time column for hh:mm:ss
cov = {'en': f'Coverage: {mapped} of {len(lines)} transcript lines are covered by a step.',
       'tr': f'Kapsama: transkriptin {len(lines)} satırının {mapped} tanesi bir adıma bağlı.'}

# A correction whose sentence has been rewritten, and a note written under a card that is no longer
# there, are the reader's own words: they are shown here rather than dropped, where they cannot be
# mistaken for part of the lesson.
orphans = ''
left = ([(k, (v.get('text') or '')) for k, v in sorted(EDITS.items()) if k not in USED]
        + [(k, (v.get('text') or '')) for k, v in sorted(MINE.items()) if 'note:' + k not in USED])
left = [(k, t) for k, t in left if t.strip()]
if left:
    OLD_H = {'en': 'Notes from an earlier version of this page',
             'tr': 'Bu sayfanın önceki sürümünden kalan notlar'}
    OLD_W = {'en': 'The cards were written again, so these no longer have a place to sit. Nothing of '
                   'yours is deleted: copy what you still want and it stays here until you do.',
             'tr': 'Kartlar yeniden yazıldığı için bunların oturacağı yer kalmadı. Hiçbiri silinmedi: '
                   'işine yarayanı kopyala, o zamana kadar burada durur.'}
    rows = ''.join(f'<li>{html.escape(plain(t))}</li>' for k, t in left)
    orphans = (f'<section class="old"><details><summary>{bi(OLD_H, text=True)} ({len(left)})</summary>'
               f'<p class="t">{bi(OLD_W, text=True)}</p><ul>{rows}</ul></details></section>')

# The name, cased once: the page heading, the browser tab and the file a model reads all show it
# the same way, while lesson.json keeps what the writer wrote.
H1 = L['title'] if isinstance(L['title'], dict) else {'en': L['title'], 'tr': L['title']}
H1 = {l: titlecase(v, l) for l, v in fixed('title', H1)[0].items()}

# Beside the name, quietly: the day and the hour the recording was made, how long it ran and who
# was in it. It is what a reader checks before trusting anything on the page, so it is on the page
# and not only in the file a model reads.
MONTHS = {'en': ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August',
                 'September', 'October', 'November', 'December'],
          'tr': ['Ocak', 'Şubat', 'Mart', 'Nisan', 'Mayıs', 'Haziran', 'Temmuz', 'Ağustos',
                 'Eylül', 'Ekim', 'Kasım', 'Aralık']}
DAYS = {'en': ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday'],
        'tr': ['Pazartesi', 'Salı', 'Çarşamba', 'Perşembe', 'Cuma', 'Cumartesi', 'Pazar']}


# An hour means nothing without the clock it was read on, and a reader in another country has to
# be told which. An offset does not name a country on its own (+03:00 is also Moscow and Riyadh),
# so only the one this app runs on is named; every other offset shows itself as UTC±HH.
ZONES = {3 * 3600: 'TR'}


def clock(d):
    off = d.utcoffset()
    if off is None:
        return ''
    secs = int(off.total_seconds())
    named = ZONES.get(secs)
    if named:
        return named
    sign = '+' if secs >= 0 else '-'
    h, m = divmod(abs(secs) // 60, 60)
    return f'UTC{sign}{h}' + (f':{m:02d}' if m else '')


def when_said(stamp, lang):
    """'Monday, 23 November 2026 · TR 14:17' from an ISO timestamp; the date alone without a time."""
    import datetime as _dt
    try:
        d = _dt.datetime.fromisoformat(stamp)
    except Exception:
        return stamp or ''
    day = f'{d.day} {MONTHS[lang][d.month - 1]} {d.year}'
    name = DAYS[lang][d.weekday()]
    out = f'{day} {name}' if lang == 'tr' else f'{name}, {day}'
    if len(stamp) <= 10:
        return out
    zone = clock(d)
    return out + f' · {(zone + " ") if zone else ""}{d:%H:%M}'


meta_line = ''
if opts.get('recorded') or opts.get('people') or opts.get('duration'):
    meta_line = '<div class="meta">'
    for l in ('en', 'tr'):
        bits = [when_said(opts.get('recorded', ''), l)] if opts.get('recorded') else []
        if opts.get('duration'):
            bits.append(opts['duration'])
        if opts.get('people'):
            bits.append(opts['people'])
        meta_line += (f'<span data-l="{l}" lang="{l}">'
                      + html.escape(' · '.join(x for x in bits if x)) + '</span>')
    meta_line += '</div>'

# data read by the page script: JSON with <, > and & escaped, so no value can end the script element
# 'media' is what the recording carries, so the page knows whether to open a picture or only sound;
# the file itself is served by the app, which is also the only place the page can ask for it.
# 'dir' is where this lesson sits on disk. A card copied for a model carries paths, not pictures:
# a terminal cannot draw an image, but it can open the file at a path.
data = json.dumps({'title': H1, 'vid': vid or '', 'speakers': speakers,
                   'media': opts.get('media') or '',
                   'dir': os.path.dirname(os.path.abspath(out))}, ensure_ascii=False)
data = data.replace('<', '\\u003c').replace('>', '\\u003e').replace('&', '\\u0026')

vals = {'TITLE_EN': html.escape(titlecase(L['title'].get('en', ''), 'en')),
        'H1': bi(L['title'], text=True, path='title', cast=titlecase), 'META': meta_line,
        'SUB': bi(L['sub'], path='sub'), 'MINE': note_block('page'), 'OLD': orphans,
        'TRACK': track, 'ACTIONS': actions, 'OBSERVATIONS': observations, 'GLOSS': gloss,
        'TRANSCRIPT': trans, 'TL_CLASS': hms,
        'TRANS_LANG': html.escape(L['language'], quote=True), 'COVERAGE': bi(cov),
        'GLOSS_H': bi(gloss_h), 'FULL_H': bi(full_h), 'DATA': data}

# ------------------------------------------------------------------ the page for a model
# A model reads prose, not markup, and pays for every token it is given. So this is one language,
# no HTML, the conclusions first and the transcript left where it is. A picture it cannot see is
# still usable, because it arrives with a description and with the words the picture itself shows.
MINE_H = 'Note from the person who recorded this'
# "Refuted" and not "superseded": the point was not quietly replaced by a later one, somebody in
# the recording said it was wrong. The reader is told which it is, and the card carries how, so the
# strike-through is never the whole story (a struck line with no reason reads as a mistake by us).
TAGS = {'decision': {'en': 'Decided', 'tr': 'Karar'},
        'open': {'en': 'Open', 'tr': 'Açık'},
        'refuted': {'en': 'Refuted', 'tr': 'Çürütülmüş'}}
TAG_SPAN = r'<span class="tag (?:decision|open|refuted|superseded)">.*?</span>'  # no group: split on
TAG_KIND = r'class="tag (\w+)"'
# Lessons written before the rename still say `superseded`; they keep building, and read the new way.
KIND_WAS = {'superseded': 'refuted'}
WHY_SPAN = re.compile(r'<span class="why"(?:\s+data-at="([^"]*)")?\s*>(.*?)</span>', re.S)


def one(d, lang):
    """One language out of a bilingual field."""
    if isinstance(d, str):
        return d
    return d.get(lang) or d.get('en') or next(iter(d.values()), '')


def to_text(h):
    """HTML to plain text, keeping only what carries meaning: lists, paragraphs, emphasis."""
    t = re.sub(TAG_SPAN, '', h, flags=re.S)
    # the refutation is the point of a struck line, so it is never dropped on the way to plain text
    t = WHY_SPAN.sub(lambda m: f' — {m[2]}' + (f' (@{m[1]})' if m[1] else ''), t)
    t = re.sub(r'<span class="view">(.*?)</span>', r'\1:', t, flags=re.S)
    t = re.sub(r'</?(?:b|strong)>', '**', t)
    t = re.sub(r'</?(?:i|em)>', '*', t)
    t = re.sub(r'</?code>', '`', t)
    t = re.sub(r'</?s>', '~~', t)
    t = re.sub(r'<li>', '\n- ', t)
    t = re.sub(r'</(?:p|div|li|tr)>', '\n', t)
    t = re.sub(r'<br\s*/?>', '\n', t)
    t = re.sub(r'</?(?:td|th)>', ' | ', t)
    t = re.sub(r'<[^>]+>', '', t)
    t = html.unescape(t)
    t = re.sub(r'[ \t]+', ' ', t)
    return re.sub(r'\n{3,}', '\n\n', t).strip()


SAID = re.compile(r'^@\d\d:\d\d(?::\d\d)? [^:]{1,40}: ')


def without_quotes(text):
    """The same transcript, pasted under a card, is the biggest thing in the file and the one thing
    the reader already has. A run of lines shaped like spoken turns is cut and replaced by where to
    read them; a single such line, which is prose about what someone said, is kept."""
    rows, keep, run = text.split('\n'), [], []

    def flush():
        if len(run) < 5:
            keep.extend(run)
        else:
            first, last = run[0][1:9].strip(), run[-1][1:9].strip()
            while keep and (not keep[-1].strip() or keep[-1].strip().startswith('**')):
                keep.pop()
            keep.append(f'(The exchanges themselves, {first}-{last}, are in `transcript.txt`.)')
        run.clear()

    for row in rows:
        if SAID.match(row.strip()):
            run.append(row.strip())
        else:
            flush()
            keep.append(row)
    flush()
    return re.sub(r'\n{3,}', '\n\n', '\n'.join(keep)).strip()


def marked(card, ci):
    """Every decision, open point and superseded item the card carries, with the time it was said."""
    when = (card.get('t') or [{}])[0].get('at') or (card['covers'][0].split('-')[0] if card.get('covers') else '')
    found = []
    fields = [fixed(f'cards.{ci}.key', card['key'])[0]] if card.get('key') else []
    fields += [fixed(f'cards.{ci}.body.{j}', b)[0] for j, b in enumerate(card.get('body', []))]
    if card.get('details'):  # details is one bilingual field, not a list
        fields.append(fixed(f'cards.{ci}.details', card['details'])[0])
    for f in fields:
        for lang in (['en', 'tr'] if isinstance(f, dict) else [None]):
            text = f if lang is None else f.get(lang, '')
            if lang and lang != md_lang:
                continue
            bits = re.split(f'({TAG_SPAN})', text, flags=re.S)
            kind = None
            for b in bits:
                m = re.fullmatch(TAG_SPAN, b or '', flags=re.S)
                if m:
                    kind = re.search(TAG_KIND, m[0])[1]
                    kind = KIND_WAS.get(kind, kind)
                elif kind and to_text(b):
                    found.append((kind, to_text(b), when))
                    kind = None
    return found


def ocr_pass(folder, lang):
    """One Windows OCR pass over a folder of images, with each word's box."""
    ps = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'ocr-dir.ps1')
    if os.name != 'nt' or not os.path.exists(ps):
        return {}
    jsonl = os.path.join(tempfile.mkdtemp(prefix='lesson-md-'), 'ocr.jsonl')
    try:
        done = subprocess.run(['powershell', '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', ps,
                               '-Dir', folder, '-Out', jsonl, '-Lang', lang, '-Words'],
                              capture_output=True, text=True, timeout=900,
                              creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        if done.returncode or not os.path.exists(jsonl):
            return {}
        out = {}
        for row in open(jsonl, encoding='utf-8'):
            try:
                r = json.loads(row)
            except Exception:
                continue
            out[r['frame']] = r.get('words') or [[[w, 0, 0, 0, 0]] for w in r.get('lines', [])]
        return out
    except Exception:
        return {}
    finally:
        shutil.rmtree(os.path.dirname(jsonl), ignore_errors=True)


def readable(words):
    """How much of a reading looks like words rather than noise. Two recognisers are run over a
    screen, one for the recording's language and one for English, because the speech and the
    interface are often not in the same language; this is what decides between them."""
    flat = [w[0] for line in words for w in line]
    if not flat:
        return 0
    return sum(1 for w in flat if len(w) > 1 and sum(c.isalpha() for c in w) / len(w) > 0.8)


def screen_words(root, imgs, lang, work=None):
    """The words a model can be told a picture shows.

    Read from the **unblurred** original when the working folder is at hand, then every word that
    falls inside a region the personal data pass covered is dropped: the clean image reads far
    better than the blurred one, and nothing that was hidden comes back as text beside it. Without
    the working folder the shipped image is read instead, which is safe but noisier."""
    if opts.get('no-screen-text') or not imgs:
        return {}
    originals = os.path.join(work or '', 'pii', 'originals')
    clean = bool(work) and all(os.path.exists(os.path.join(originals, os.path.basename(i))) for i in imgs)
    folder = originals if clean else os.path.join(root, 'img')
    hidden = {}
    if clean:
        try:
            for name, regions in json.loads(open(os.path.join(work, 'pii', 'regions.json'),
                                                 encoding='utf-8').read()).items():
                hidden[name] = [r['box'] for r in regions if not r.get('kept')]
        except Exception:
            hidden = {}
            clean = False
            folder = os.path.join(root, 'img')
    best = {}
    for lg in dict.fromkeys([lang, 'en']):
        for name, words in ocr_pass(folder, lg).items():
            if readable(words) > readable(best.get(name, [])):
                best[name] = words
    said = {}
    for name, words in best.items():
        out = []
        for line in words:
            kept = []
            for text, x, y, w, h in line:
                over = any(x < bx + bw and bx < x + w and y < by + bh and by < y + h
                           for bx, by, bw, bh in hidden.get(name, []))
                if not over:
                    kept.append(text)
            if kept:
                out.append(' '.join(kept))
        said[name] = (out, clean)
    return said


if opts.get('md'):
    md_lang = opts.get('md-lang', 'en')
    root = os.path.dirname(os.path.abspath(src))
    seen = screen_words(root, imgs, L.get('language', 'en'), opts.get('work'))
    head = [f"# {one(fixed('title', L['title'])[0], md_lang)}", '',
            to_text(one(fixed('sub', L['sub'])[0], md_lang)), '']
    meta = [('source', opts.get('source') or os.path.basename(os.path.dirname(os.path.abspath(src)))),
            ('kind', kind), ('recorded', (opts.get('recorded', '') or '')[:10]), ('duration', opts.get('duration', '')),
            ('people', opts.get('people', '')), ('spoken language', L.get('language', '')),
            ('coverage', f'{mapped}/{len(lines)} transcript lines')]
    front = ['---'] + [f'{k}: {v}' for k, v in meta if v] + ['---', '']
    use = ['## How to read this', '',
           '- Every point carries the time it was said, as `@mm:ss`; the recording and the full '
           'transcript (`transcript.txt`) sit in this folder.',
           '- **Decided** is settled and can be acted on. **Open** is not a decision: raise it, do not '
           'build on it. **Superseded** was said and then replaced.',
           '- A picture is a file in `img/`. Open it when the words below it are not enough; it has '
           'already had personal data blurred out.', '']
    if any((v.get('text') or '').strip() for v in MINE.values()):
        use[-1:] = [f'- A line beginning **{MINE_H}** was written by them, by hand, not by the model '
                    'that wrote the rest of this page. Where it disagrees with a card, it wins.', '']
    if (MINE.get('page') or {}).get('text', '').strip():
        use += [f'## {MINE_H}', '', MINE['page']['text'].strip(), '']
    body = []
    picked = {'decision': [], 'open': [], 'refuted': []}
    for ci, c in enumerate(L['cards']):
        for k, text, when in marked(c, ci):
            picked[k].append(f"- {text}" + (f' @{when}' if when else ''))
    for k in ('decision', 'open', 'refuted'):
        if picked[k]:
            body += [f'## {one(TAGS[k], md_lang)}', ''] + picked[k] + ['']
    if obs:
        OB_H = {'en': 'Observations', 'tr': 'Tespitler'}
        body += [f'## {one(OB_H, md_lang)}', '',
                 '(Raised by somebody and taken on by nobody.)', '']
        for oi, o in enumerate(obs):
            who = (o.get('who') or '').strip() or ('Nobody named' if md_lang == 'en' else 'Söyleyen yazılmamış')
            kind = o.get('kind') or ''
            when = f' @{o["at"]}' if o.get('at') else ''
            mark = ' [done]' if f'observations.{oi}' in DONE else ''
            body.append(f'- **{who}**{f" ({kind})" if kind else ""}: '
                        + to_text(one(fixed(f'observations.{oi}.what', o['what'])[0], md_lang))
                        + when + mark)
        body += ['']
    if acts:
        body += ['## Actions', '']
        for ai, a in enumerate(acts):
            who = (a.get('who') or '').strip() or ('Owner not named' if md_lang == 'en' else 'Sahibi söylenmedi')
            away = '' if a.get('present', True) or not (a.get('who') or '').strip() else \
                (' (not in the meeting)' if md_lang == 'en' else ' (toplantıda yoktu)')
            when = f" — {to_text(one(fixed(f'actions.{ai}.when', a['when'])[0], md_lang))}" if a.get('when') else ''
            at = f" @{a['at']}" if a.get('at') else ''
            body += [f"- **{who}**{away}: "
                     f"{to_text(one(fixed(f'actions.{ai}.what', a['what'])[0], md_lang))}{when}{at}"]
        body += ['']
    if L.get('glossary'):
        body += ['## Glossary', '', '| Term | Meaning |', '| --- | --- |']
        for gi, g in enumerate(L.get('glossary') or []):
            body += [f"| {one(g['term'], md_lang)} | "
                     f"{to_text(one(fixed(f'glossary.{gi}.def', g['def'])[0], md_lang))} |"]
        body += ['']
    body += ['## Steps', '']
    n = 0
    for ci, c in enumerate(L['cards']):
        if not c.get('extra'):
            n += 1
        when = (c.get('t') or [{}])[0].get('at') or (c['covers'][0].split('-')[0] if c.get('covers') else '')
        body += [f"### {'+' if c.get('extra') else f'{n}.'} {one(fixed(f'cards.{ci}.title', c['title'])[0], md_lang)}"
                 + (f' @{when}' if when else ''), '',
                 f"*{one(c['kicker'], md_lang)}*", '']
        for bj, b in enumerate(c.get('body', [])):
            body += [without_quotes(to_text(one(fixed(f'cards.{ci}.body.{bj}', b)[0], md_lang))), '']
        for p, w in ((f'cards.{ci}', APPLIED), (f'cards.{ci}.skipped', IGNORED)):
            if p in DONE:
                # the same field the copied text carries, so one mark reads the same wherever it is met
                body += [f"**{one(w, md_lang)}: {'evet' if md_lang == 'tr' else 'yes'}**", '']
        mine = MINE.get(f'cards.{ci}') or {}
        if mine.get('text', '').strip() and (mine.get('under') or one_title(c)) == one_title(c):
            body += [f"**{MINE_H}:** {mine['text'].strip()}", '']
        if c.get('key'):
            key = re.sub(TAG_SPAN, lambda m: f'**{one(TAGS[re.search(TAG_KIND, m[0])[1]], md_lang)}:**',
                         one(fixed(f'cards.{ci}.key', c['key'])[0], md_lang), flags=re.S)
            body += [to_text(key).replace('\\*\\*', '**'), '']
        if c.get('img'):
            alt = one(c.get('alt') or '', md_lang)
            body += [f"![{alt}]({c['img']})"]
            lines_seen, clean = seen.get(os.path.basename(c['img']), ([], False))
            if lines_seen:
                mark = '' if clean else ' (read from the blurred image, so expect slips)'
                body += ['', f'On screen{mark}: ' + ' · '.join(lines_seen[:40])]
            body += ['']
        if c.get('details'):
            body += ['Details:', '',
                     without_quotes(to_text(one(fixed(f'cards.{ci}.details', c['details'])[0], md_lang))), '']
        if c.get('covers'):
            body += [f"Covers: {', '.join(c['covers'])}", '']
    body += ['## Full transcript', '',
             'Not repeated here: it is `transcript.txt` in this folder, one line per spoken segment, '
             'each starting with its time.', '']
    open(opts['md'], 'w', encoding='utf-8').write('\n'.join(front + head + use + body).rstrip() + '\n')

page = open(__file__.replace('lesson-build.py', 'lesson-template.html'), encoding='utf-8').read()
page = re.sub(r'\{\{(\w+)\}\}', lambda m: vals[m[1]], page)  # one pass: a value is never re-scanned
open(out, 'w', encoding='utf-8').write(page)

print(f'cards: {len(L["cards"])}  coverage: {mapped}/{len(lines)}  actions: {len(acts)}'
      + (f'  screens: {len(screens) - len(screens_out)}/{len(screens)}' if opts.get('screens') else '')
      + (f'  md: {opts["md"]}' if opts.get('md') else ''))
for t, s in unmapped:
    print(f'  UNMAPPED [{t}] {s}')
for a, b, f in screens_out:
    print(f'  UNMAPPED SCREEN [{a}-{b}] {f}')
sys.exit(1 if unmapped or screens_out else 0)
