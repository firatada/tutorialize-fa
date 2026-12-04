"""Find and blur personal data in a lesson's images, by default, before the page is built.

  python pii.py <lesson.json> <work-dir> [--lang <tag>] [--names "Name Surname,Other Person"]
                [--add <img>:<x>,<y>,<w>,<h>[:<type>] ...] [--keep <id> ...] [--reset-edits]
                [--off] [--sheet <out.jpg>] [--no-faces] [--scales 2,3]

Every image a card of lesson.json shows (its "img") goes through three layers:
  layer 1, patterns: Turkish ID numbers (checksum), IBANs (mod 97), payment cards (Luhn), phone
           numbers, e-mail addresses, street addresses, and dates next to a birth label. A number
           split over several OCR words still matches; its box is the union of those words.
  layer 2, labels:   the value beside or under a label from pii-labels.json (names, ID, phone,
           address, ...), plus any word matching a name given with --names.
  faces:   OpenCV's YuNet face detector, when setup installed OpenCV and the model (--no-faces
           turns it off).
  layer 3, visual:   rectangles the agent adds with --add after looking at every image.
Each region is blurred unless it was kept with --keep <img>#<n> (ids from the last run's report). --names, --add and --keep are remembered in
<work-dir>/pii/edits.json, so a re-run with no options repeats them; --reset-edits forgets them.

The originals stay in <work-dir>/pii/originals/; the files in the lesson's img/ are always the
blurred results. A re-run starts again from the originals, so keeping a region brings it back.
An image that changed since the last run (re-cropped, replaced) is taken as a new original.
--off copies the originals into img/ unblurred, for this run only, and says so in lesson.json.

OCR (Windows only) runs on enlarged copies (--scales, default 2 and 3) in the lesson's language and
in English, and the boxes are scaled back to the image's own pixels. Results are cached by file hash.
Writes <work-dir>/pii/pii-review.jpg (before and after, every region numbered with its type and
layer; --sheet sets another path), <work-dir>/pii/report.txt, <work-dir>/pii/regions.json, and the
"pii" line of lesson.json, which lesson-build.py checks: it refuses to build when an image is not
the one this pass wrote.
"""
import hashlib, json, os, re, shutil, subprocess, sys, unicodedata
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from difflib import SequenceMatcher
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, str(Path(__file__).resolve().parent))
from keyframes import blur_boxes, save as save_image  # noqa: E402

HERE = Path(__file__).resolve().parent
SHEET_PAGE = 30000  # px: a JPEG's own limit is 65535, and a page this tall still opens quickly


# ---------------------------------------------------------------- text helpers
def fold(s):
    """Case, accents and the Turkish dotless i folded away: 'İSTANBUL' and 'istanbul' compare equal."""
    s = s.replace('ı', 'i').replace('İ', 'i').replace('I', 'i')
    s = unicodedata.normalize('NFKD', s.casefold())
    return ''.join(c for c in s if not unicodedata.combining(c))


def key(s):
    return re.sub(r'[^0-9a-z]+', '', fold(s))


def similar(a, b):
    return SequenceMatcher(None, a, b, autojunk=False).ratio()


def mask(s):
    s = s.strip()
    return s if len(s) <= 2 else s[0] + '•' * (len(s) - 2) + s[-1]


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()[:16]


# ---------------------------------------------------------------- validators
def tc_ok(d):
    if len(d) != 11 or d[0] == '0':
        return False
    n = list(map(int, d))
    return (sum(n[0:9:2]) * 7 - sum(n[1:8:2])) % 10 == n[9] and sum(n[:10]) % 10 == n[10]


def luhn_ok(d):
    if not 13 <= len(d) <= 19 or d[0] not in '23456':
        return False
    s = 0
    for i, ch in enumerate(reversed(d)):
        x = int(ch) * (2 if i % 2 else 1)
        s += x - 9 if x > 9 else x
    return s % 10 == 0


IBAN_LEN = {'TR': 26, 'DE': 22, 'GB': 22, 'FR': 27, 'ES': 24, 'IT': 27, 'NL': 18, 'BE': 16, 'AT': 20,
            'CH': 21, 'PL': 28, 'PT': 25, 'IE': 22, 'SE': 24, 'NO': 15, 'DK': 18, 'FI': 18, 'GR': 27,
            'AE': 23, 'SA': 24, 'XK': 20, 'AL': 28, 'RO': 24, 'BG': 22, 'HU': 28, 'CZ': 24, 'LU': 20}


def iban_ok(s):
    if not (15 <= len(s) <= 34) or IBAN_LEN.get(s[:2], len(s)) != len(s):
        return False
    r = s[4:] + s[:4]
    return int(''.join(str(int(c, 36)) for c in r)) % 97 == 1


PHONE_GROUPS = {  # how phone numbers are written, as digit-group sizes (brackets, dashes, dots and
    10: ([10], [3, 3, 2, 2], [3, 3, 4], [3, 7], [3, 2, 2, 3]),    # spaces all separate groups)
    11: ([11], [4, 3, 2, 2], [4, 3, 4], [4, 7], [1, 3, 3, 2, 2], [1, 3, 3, 4], [1, 3, 7]),
    12: ([12], [2, 3, 3, 2, 2], [2, 3, 3, 4], [2, 10], [2, 3, 7]),
}


def phone_kind(d, groups, plus):
    """'phone' when the digits, and the way they are grouped, look like a phone number, else None.
    Grouping matters: '5.49%, 10.000' joins to ten digits starting with 5 but is not written as a
    phone number."""
    sizes = [len(g) for g in groups]
    if plus and 8 <= len(d) <= 15:
        return 'phone'  # +<country> <number>
    if sizes not in PHONE_GROUPS.get(len(d), ()):
        return None
    if len(d) == 10 and re.match(r'5[0-6]\d', d):
        return 'phone'  # Turkish mobile without the 0
    if len(d) == 11 and re.match(r'0[2-5]\d', d):
        return 'phone'  # Turkish number with the 0
    if len(d) == 12 and re.match(r'90[2-5]', d) and len(groups) > 1:
        return 'phone'  # 90 5xx ... written without the +
    if len(d) == 10 and len(groups) > 1 and d[0] in '2345':
        return 'phone'  # Turkish landline grouped as 212 555 12 34
    if len(d) == 10 and sizes == [3, 3, 4]:
        return 'phone'  # 555-123-4567, (555) 123-4567
    return None


# ---------------------------------------------------------------- OCR
def ocr_lines(images, work, langs, scales):
    """{image name: [line, ...]} where a line is [[text, x, y, w, h], ...] in the image's own pixels.
    Every (language, scale) pass is a separate entry in the list, so a word read badly in one pass can
    be read well in another."""
    if os.name != 'nt':
        return None
    cache = work / 'ocr-cache'
    cache.mkdir(parents=True, exist_ok=True)
    jobs = {}  # (lang, scale) -> [(name, sha, factor)]
    for name, path in images.items():
        h = sha(path)
        for lang in langs:
            for s in scales:
                if not (cache / f'{h}-{lang}-{s}.json').exists():
                    jobs.setdefault((lang, s), []).append((name, path, h))

    def run(job):
        (lang, s), items = job
        d = work / 'ocr-in' / f'{lang}-{s}'
        shutil.rmtree(d, ignore_errors=True)
        d.mkdir(parents=True)
        factor = {}
        for i, (name, path, h) in enumerate(items):
            im = Image.open(path).convert('RGB')
            f = min(s, 9000 / max(im.size))  # Windows OCR refuses images over 10000 px
            im.resize((round(im.width * f), round(im.height * f)), Image.LANCZOS).save(d / f'{i:04d}.jpg', quality=95)
            factor[f'{i:04d}.jpg'] = (h, f)
        out = d / 'ocr.jsonl'
        rc = subprocess.call(['powershell', '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', str(HERE / 'ocr-dir.ps1'),
                              '-Dir', str(d), '-Out', str(out), '-Lang', lang, '-Words'],
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        if rc or not out.exists():
            return f'OCR {lang} x{s} failed (exit {rc})'
        for row in map(json.loads, out.read_text(encoding='utf-8').splitlines()):
            h, f = factor[row['frame']]
            lines = [[[w[0], w[1] / f, w[2] / f, w[3] / f, w[4] / f] for w in line] for line in row.get('words', [])]
            (cache / f'{h}-{lang}-{s}.json').write_text(json.dumps(lines, ensure_ascii=False), encoding='utf-8')
        shutil.rmtree(d, ignore_errors=True)
        return None

    with ThreadPoolExecutor(4) as ex:
        for err in ex.map(run, jobs.items()):
            if err:
                print('warning:', err)
    res = {}
    for name, path in images.items():
        h = sha(path)
        res[name] = [json.loads((cache / f'{h}-{lang}-{s}.json').read_text(encoding='utf-8'))
                     for lang in langs for s in scales if (cache / f'{h}-{lang}-{s}.json').exists()]
    return res


def ocr_langs(lang):
    """The lesson's language and English (screens are often English), keeping only installed recognisers."""
    out = subprocess.run(['powershell', '-NoProfile', '-Command',
                          '$null=[Windows.Media.Ocr.OcrEngine, Windows.Foundation, ContentType = WindowsRuntime];'
                          '[Windows.Media.Ocr.OcrEngine]::AvailableRecognizerLanguages | % LanguageTag'],
                         capture_output=True, text=True).stdout.split()
    want = []
    for tag in (lang, 'en'):
        hit = [t for t in out if t.lower() == tag.lower() or t.lower().startswith(tag.lower() + '-')]
        if hit and hit[0] not in want:
            want.append(hit[0])
    return want or out[:1]


# ---------------------------------------------------------------- geometry
def union(boxes):
    x0 = min(b[0] for b in boxes); y0 = min(b[1] for b in boxes)
    x1 = max(b[0] + b[2] for b in boxes); y1 = max(b[1] + b[3] for b in boxes)
    return [x0, y0, x1 - x0, y1 - y0]


def overlap(a, b):
    """Share of the smaller box that lies inside the other."""
    w = min(a[0] + a[2], b[0] + b[2]) - max(a[0], b[0])
    h = min(a[1] + a[3], b[1] + b[3]) - max(a[1], b[1])
    if w <= 0 or h <= 0:
        return 0.0
    return w * h / max(1e-6, min(a[2] * a[3], b[2] * b[3]))


def iou(a, b):
    w = min(a[0] + a[2], b[0] + b[2]) - max(a[0], b[0])
    h = min(a[1] + a[3], b[1] + b[3]) - max(a[1], b[1])
    if w <= 0 or h <= 0:
        return 0.0
    return w * h / (a[2] * a[3] + b[2] * b[3] - w * h)


class Seg:
    """A run of OCR words on one line with no column-sized gap inside it."""

    def __init__(self, words):
        self.words = words
        self.box = union([w[1:] for w in words])
        self.h = max(w[4] for w in words)
        self.text = ' '.join(w[0] for w in words)
        self.keys = [key(w[0]) for w in words]
        self.label = None  # (type, number of label words) when the segment starts with a label


def segments(lines):
    out = []
    for line in lines:
        if not line:
            continue
        line = sorted(line, key=lambda w: w[1])
        h = sorted(w[4] for w in line)[len(line) // 2]
        cur = [line[0]]
        for w in line[1:]:
            if w[1] - (cur[-1][1] + cur[-1][3]) > 1.6 * h:
                out.append(Seg(cur)); cur = []
            cur.append(w)
        out.append(Seg(cur))
    return out


# ---------------------------------------------------------------- layer 1: patterns
CONF = str.maketrans({'O': '0', 'o': '0', 'D': '0', 'l': '1', 'I': '1', '|': '1', 'i': '1', 'B': '8', 'S': '5', 'Z': '2'})


def digitish(t):
    """A word that is mostly digits, with OCR's usual letter-for-digit slips undone."""
    core = re.sub(r'[\s.\-/()+:,]', '', t)
    if len(core) >= 3 and sum(c.isdigit() for c in core) >= 0.6 * len(core):
        return t.translate(CONF)
    return t


def number_runs(seg):
    """Digit groups that are written next to each other (only spaces, dots, dashes, slashes or
    brackets between them), as [(digits, word index, preceded by '+'), ...] per run."""
    runs, cur, prev_end, s = [], [], None, ''
    for wi, w in enumerate(seg.words):
        t = digitish(w[0])
        base = len(s) + (1 if s else 0)
        s += (' ' if s else '') + t
        for m in re.finditer(r'\d+', t):
            a = base + m.start()
            gap = s[prev_end:a] if prev_end is not None else None
            plus = s[:a].rstrip()[-1:] in ('+', '•')
            if gap is not None and re.fullmatch(r'[\s.\-/()]{0,3}', gap):
                cur.append((m[0], wi, plus))
            else:
                if cur:
                    runs.append(cur)
                cur = [(m[0], wi, plus)]
            prev_end = base + m.end()
    if cur:
        runs.append(cur)
    return runs


def numbers(seg):
    found = []
    for run in number_runs(seg):
        used = [False] * len(run)
        spans = sorted(((i, j) for i in range(len(run)) for j in range(i, len(run))), key=lambda ij: -(ij[1] - ij[0]))
        for i, j in spans:
            if any(used[i:j + 1]):
                continue
            groups = [g for g, _, _ in run[i:j + 1]]
            d, plus = ''.join(groups), run[i][2]
            if d.startswith('00') and not plus:  # 00 <country> is the same as +<country>
                d, plus = d[2:], True
            kind = ('id number' if tc_ok(d) else 'payment card' if luhn_ok(d) and (len(groups) == 1 or all(len(g) in (4, 5, 6) for g in groups))
                    else phone_kind(d, groups, plus))
            if kind:
                used[i:j + 1] = [True] * (j - i + 1)
                found.append((kind, sorted({wi for _, wi, _ in run[i:j + 1]}), d))
    return found


IBAN_START = re.compile(r'([A-Z]{2})\s?(\d{2})')


def ibans(seg):
    found = []
    words = [w[0].upper() for w in seg.words]
    for wi, w in enumerate(words):
        m = IBAN_START.match(w)
        if not m:
            continue
        acc, idx = '', []
        for k in range(wi, min(len(words), wi + 10)):
            part = re.sub(r'[^A-Z0-9]', '', words[k])
            if m[1] == 'TR' and k > wi:
                part = part.translate(CONF).upper()
            acc += part
            idx.append(k)
            if iban_ok(acc):
                found.append(('iban', list(idx), acc))
                break
            if len(acc) > 34:
                break
    return found


EMAIL = re.compile(r'[\w.+-]{2,}\s?[@©æ]\s?[\w-]+(?:\.[\w-]+)*(?:\.[a-z]{2,6}\b|[.,]\s?(?:com|net|org|edu|gov|io)\b)', re.I)
EMAIL_FUZZY = re.compile(r'[\w.+-]{3,}(?:@|ae|æ|©|a|e)?(?:g\w{0,2}ma\W?\w{0,2}l|gnw\w?l|hotmai\w?|outlook|yahoo|icloud|yandex|proton\w*)\W?\s?(?:com|net|org)', re.I)


def emails(seg):
    found = []
    for rx in (EMAIL, EMAIL_FUZZY):
        for m in rx.finditer(seg.text):
            found.append(('email', words_in_span(seg, m.start(), m.end()), m[0]))
    for wi, w in enumerate(seg.words):  # OCR garbles the domain ("x.@grnad cırn"), but '@' inside a
        if re.search(r'\w[@©]\w|\w\.?[@©]\w', w[0]):  # word still marks an address (or a handle)
            tld = not re.search(r'[@©]\w+[.,]\w{2,}', w[0]) and wi + 1 < len(seg.words) and len(seg.keys[wi + 1]) <= 4
            idx = [wi] + ([wi + 1] if tld else [])  # "...@gmail" + "cırn": the domain's end
            found.append(('email', idx, ' '.join(seg.words[i][0] for i in idx)))
    return found


def words_in_span(seg, a, b):
    out, pos = [], 0
    for wi, w in enumerate(seg.words):
        if pos < b and pos + len(w[0]) > a:
            out.append(wi)
        pos += len(w[0]) + 1
    return out


STRONG = {'mah', 'mahallesi', 'mh', 'cad', 'caddesi', 'cd', 'sok', 'sokak', 'sokagi', 'sk', 'bulvari', 'blv',
          'apartmani', 'apt', 'sitesi', 'postakodu', 'street', 'avenue', 'road', 'boulevard', 'lane', 'drive',
          'postcode', 'zip', 'zipcode'}
WEAK = {'no', 'daire', 'kat', 'st', 'ave', 'rd', 'suite', 'apt', 'floor', 'flat', 'unit'}


def addresses(seg):
    ks = [k for k in seg.keys]
    joined = ks + [a + b for a, b in zip(ks, ks[1:])]  # "posta kodu" -> "postakodu"
    strong = sum(k in STRONG for k in joined)
    weak = sum(re.sub(r'\d+$', '', k) in WEAK and k not in STRONG for k in ks)
    if strong or weak >= 2:
        return [('address', list(range(len(seg.words))), seg.text)]
    return []


DATE = re.compile(r'\b\d{1,2}\s?[./-]\s?\d{1,2}\s?[./-]\s?(?:19|20)\d{2}\b|\b(?:19|20)\d{2}-\d{2}-\d{2}\b'
                  r'|\b\d{1,2}\s+[A-Za-zÇĞİÖŞÜçğıöşü]{3,9}\.?\s+(?:19|20)\d{2}\b')


def birth_dates(seg, segs, birth_words):
    found = []
    for m in DATE.finditer(seg.text):
        before = key(seg.text[:m.start()])
        near = [s for s in segs if s is not seg and (
            (abs((s.box[1] + s.box[3] / 2) - (seg.box[1] + seg.box[3] / 2)) < 0.7 * seg.h and s.box[0] < seg.box[0])  # left
            or (0 < seg.box[1] - (s.box[1] + s.box[3]) < 3.5 * seg.h and abs(s.box[0] - seg.box[0]) < 6 * seg.h))]  # above
        texts = [before] + [key(s.text) for s in near]
        if any(b in t for t in texts for b in birth_words):
            found.append(('birth date', words_in_span(seg, m.start(), m.end()), m[0]))
    return found


# ---------------------------------------------------------------- layer 2: labels and names
def load_labels():
    data = json.loads((HERE / 'pii-labels.json').read_text(encoding='utf-8'))
    labels = []
    for kind, items in data['labels'].items():
        for lab in items:
            ws = [ocr_letters(k) for k in (key(x) for x in lab.split()) if k]
            labels.append((kind, ws, ''.join(ws)))
    labels.sort(key=lambda l: (-len(l[1]), -len(l[2])))
    return labels, [key(b) for b in data['birth']]


def ocr_letters(k):
    """OCR's usual letter slips undone for comparing captions: 'narne' -> 'name', '0f' -> 'of'."""
    return k.replace('rn', 'm').replace('0', 'o').replace('1', 'l')


def find_label(seg, labels):
    ks = [ocr_letters(k) for k in seg.keys]
    for kind, ws, joined in labels:
        n = len(ws)
        if len(ks) < n:
            continue
        got = ''.join(ks[:n])
        # fuzzy only for the whole label and its long words: a short word ("No", "of") must be exact,
        # so "Personal loan" is not "Personal No"
        fuzzy = len(joined) >= 6 and similar(got, joined) >= (0.8 if len(joined) >= 10 else 0.86) and all(
            a == b if min(len(a), len(b)) <= 3 else similar(a, b) >= 0.6 for a, b in zip(ws, ks[:n]))
        if got == joined or fuzzy:
            # a label of 3 letters or fewer ("Ad", "Tel") must end with ':' or stand alone, so a word
            # OCR split in two ("Ad res:") is not read as a label
            if len(joined) <= 3 and not (seg.words[n - 1][0].rstrip().endswith(':') or len(ks) == n
                                         or (len(ks) > n and seg.words[n][0].strip() == ':')):
                continue
            return kind, n
    return None


OPTIONAL = re.compile(r'\(?(optional|opsiyonel|istegebagli|zorunlu|required)\)?')


def ink(gray, x0, y0, x1, y1, h):
    """Box [x, y, w, h] of the first run of text-like pixels from the left of the area (a gap wider
    than 2h ends it, so an input box's clear button is left out), or None."""
    x0, y0, x1, y1 = max(0, int(x0)), max(0, int(y0)), min(gray.width, int(x1)), min(gray.height, int(y1))
    if x1 - x0 < 4 or y1 - y0 < 4:
        return None
    band = gray.crop((x0, y0, x1, y1))
    px, vals = band.load(), sorted(band.getdata())
    bg = vals[len(vals) // 2]
    cols = [[y for y in range(band.height) if abs(px[x, y] - bg) > 70] for x in range(band.width)]
    first = next((x for x, c in enumerate(cols) if c), None)
    if first is None:
        return None
    last, gap = first, 0
    for x in range(first, band.width):
        if cols[x]:
            last, gap = x, 0
        else:
            gap += 1
            if gap > 2 * h:
                break
    ys = [y for x in range(first, last + 1) for y in cols[x]]
    if len(ys) < 6:
        return None
    return [x0 + first, y0 + min(ys), last - first + 1, max(ys) - min(ys) + 1]


def label_values(segs, labels, W, gray=None):
    """The value of each label: the rest of its own segment, the next segment to the right on the
    same line, or the segment under it. A label ending in ':' looks right first ("Telefon: 0555..."),
    any other label looks under it first (a form field's caption above its input box).

    for each label:
        if it ends with ':':  try its own rest, then the right, then below
        else:                 try below, then its own rest,
                              then the right only when a label sits right above or under it
        take the first candidate that is not itself a label and holds 2+ letters or digits
        if none and the label has no colon and OCR read nothing under it:
            blur the first run of written pixels under it, up to the next text on its line
    """
    found = []
    for s in segs:
        s.label = find_label(s, labels)

    def value(t, idx=None):
        idx = list(range(len(t.words))) if idx is None else idx
        text = ''.join(t.keys[i] for i in idx)
        if t.label or len(text) < 2 or t.words[idx[-1]][0].rstrip().endswith(':'):
            return None  # another label, an icon read as one letter, or a caption
        return t, idx

    for s in segs:
        if not s.label:
            continue
        kind, n = s.label
        lab = union([w[1:] for w in s.words[:n]])
        colon = ':' in ''.join(w[0] for w in s.words[n - 1:n + 1])
        rest = [i for i in range(n, len(s.words)) if s.keys[i] and not OPTIONAL.fullmatch(s.keys[i])
                and not s.words[i][0].startswith('(')]
        inline = None
        if rest:
            s.label = None  # value() rejects a segment that is a label; this one is its own value
            inline = value(s, rest)
            s.label = (kind, n)
        yc = lab[1] + lab[3] / 2
        right = sorted((t for t in segs if t is not s and abs(t.box[1] + t.box[3] / 2 - yc) < 0.6 * s.h
                        and 0 <= t.box[0] - (lab[0] + lab[2]) <= max(0.3 * W, 20 * s.h)), key=lambda t: t.box[0])
        below = sorted((t for t in segs if t is not s and lab[1] + 0.8 * lab[3] <= t.box[1] <= lab[1] + lab[3] + 3.5 * s.h
                        and t.box[0] <= lab[0] + 6 * s.h and t.box[0] + t.box[2] >= lab[0] - 2 * s.h),
                       key=lambda t: (t.box[1], abs(t.box[0] - lab[0])))
        below_any = bool(below)
        right = value(right[0]) if right else None
        below = value(below[0]) if below else None
        # without a colon, a value to the right is taken only in a list of label-value rows (a label
        # right above or under this one); in a form, the text to the right is the next field's caption
        near = [t for t in segs if t is not s and abs(t.box[0] - lab[0]) <= 2 * s.h
                and (0 < lab[1] - (t.box[1] + t.box[3]) <= 3.5 * s.h or 0 < t.box[1] - (lab[1] + lab[3]) <= 3.5 * s.h)]
        rows = any(t.label for t in near)
        order = [inline, right, below] if colon else [below, inline] + ([right] if rows else [])
        hit = next((v for v in order if v), None)
        if hit:
            found.append((kind, hit[0], hit[1], None))
        elif not colon and not below_any and gray is not None:
            # a caption with nothing OCR could read under it: blur whatever is written there, up to
            # the next caption on the same line (OCR often skips a short value such as a three-letter surname)
            nxt = [t.box[0] for t in segs if t is not s and abs(t.box[1] - lab[1]) < s.h and t.box[0] > lab[0] + lab[2]]
            x1 = min(nxt + [lab[0] + 0.3 * W]) - s.h
            box = ink(gray, lab[0] - s.h, lab[1] + lab[3] + 0.6 * s.h, x1, lab[1] + lab[3] + 3.5 * s.h, s.h)
            if box:
                found.append((kind, None, None, box))
    return [(kind, idx, t.text if t else '', 'L2', t, box) for kind, t, idx, box in found]


def name_hits(seg, names, label_words):
    hits = []
    for wi, w in enumerate(seg.words):
        k = key(w[0])
        if len(k) < 3 or k in label_words:  # "First" can be one letter away from a given name, but it is a caption word
            continue
        cut = w[0].rstrip().endswith(('...', '…'))
        for n in names:
            if k == n or (len(n) >= 4 and len(k) >= 4 and similar(k, n) >= 0.8) or (cut and n.startswith(k)):
                hits.append(wi)
                break
    groups = []
    for wi in hits:
        if groups and groups[-1][-1] == wi - 1:
            groups[-1].append(wi)
        else:
            groups.append([wi])
    return [('name', g, ' '.join(seg.words[i][0] for i in g)) for g in groups]


# ---------------------------------------------------------------- one image
def ink_right(gray, b, h):
    """How far text continues to the right of box b with no gap wider than a column break: OCR
    sometimes drops the last word of a value ("+44 20 7946" of "+44 20 7946 0000")."""
    x0, y0, x1, y1 = int(b[0] + b[2]), int(b[1]), min(gray.width, int(b[0] + b[2] + gray.width * 0.4)), int(b[1] + b[3])
    if x1 <= x0 or y1 <= y0:
        return 0
    band = gray.crop((x0, y0, x1, y1))
    px = band.load()
    vals = sorted(band.getdata())
    bg = vals[len(vals) // 2]
    last = blank = 0
    for x in range(band.width):
        if any(abs(px[x, y] - bg) > 70 for y in range(band.height)):
            last, blank = x + 1, 0
        else:
            blank += 1
            if blank > 1.6 * h:
                break
    return last


def detect(lines_passes, size, labels, birth_words, names, gray=None):
    """Regions found by layers 1 and 2 over every OCR pass of one image."""
    W, H = size
    regions = []
    label_words = {w for _, ws, _ in labels for w in ws}

    def add(kind, layer, seg, idx, text):
        if not idx:
            return
        b = union([seg.words[i][1:] for i in idx])
        if layer == 'L2' and gray is not None and idx[-1] == len(seg.words) - 1:
            b[2] += ink_right(gray, b, seg.h)  # a label's value runs to the end of its text
        p = max(3, 0.35 * seg.h)
        b = [max(0, b[0] - p), max(0, b[1] - p), b[2] + 2 * p, b[3] + 2 * p]
        b = [round(b[0]), round(b[1]), round(min(W - b[0], b[2])), round(min(H - b[1], b[3]))]
        regions.append({'type': kind, 'layer': layer, 'box': b, 'text': text})

    for lines in lines_passes:
        segs = segments(lines)
        for s in segs:
            ib = ibans(s)
            taken = {i for _, idx, _ in ib for i in idx}  # an IBAN's digit groups are not also a phone
            nums = [n for n in numbers(s) if not taken & set(n[1])]
            for kind, idx, text in ib + nums + emails(s) + addresses(s) + birth_dates(s, segs, birth_words):
                add(kind, 'L1', s, idx, text)
        for kind, idx, text, layer, s, box in label_values(segs, labels, W, gray):
            if box:
                p = 3
                regions.append({'type': kind, 'layer': layer, 'text': text,
                                'box': [max(0, box[0] - p), max(0, box[1] - p), box[2] + 2 * p, box[3] + 2 * p]})
            else:
                add(kind, layer, s, idx, text)
        if names:
            for s in segs:
                for kind, idx, text in name_hits(s, names, label_words):
                    add(kind, 'L2', s, idx, text)
    return regions


FACE_MODEL = 'face_detection_yunet_2023mar.onnx'


def face_model():
    """The YuNet model setup downloads (MIT licence, OpenCV model zoo), or None."""
    base = os.environ.get('LOCALAPPDATA') or os.path.join(os.path.expanduser('~'), '.cache')
    p = Path(base) / 'tutorialize-fa' / FACE_MODEL
    return p if p.exists() else None


def faces(path):
    """Faces found by OpenCV's YuNet detector, or None when OpenCV or the model is missing."""
    try:
        import cv2
    except ImportError:
        return None
    model = face_model()
    if not model or not hasattr(cv2, 'FaceDetectorYN'):
        return None
    img = cv2.imread(str(path))
    if img is None:
        return []
    h0, w0 = img.shape[:2]
    k = 2 if max(h0, w0) <= 1400 else 1  # webcam tiles are small; doubling finds faces of 20 px
    big = cv2.resize(img, (w0 * k, h0 * k)) if k > 1 else img
    det = cv2.FaceDetectorYN.create(str(model), '', (big.shape[1], big.shape[0]), 0.7, 0.3, 5000)
    _, found = det.detect(big)
    out = []
    for f in (found if found is not None else []):
        x, y, w, h = (float(v) / k for v in f[:4])
        p = 0.3 * max(w, h)
        x0, y0 = max(0, x - p), max(0, y - p)
        out.append({'type': 'face', 'layer': 'face', 'box': [round(x0), round(y0), round(min(w0 - x0, w + 2 * p)),
                                                              round(min(h0 - y0, h + 2 * p))], 'text': ''})
    return out


ORDER = {'L1': 0, 'L2': 1, 'face': 2, 'L3': 3}


def merge(regions):
    """One region per place: a region mostly inside another joins it (boxes united, layers listed)."""
    out = []
    for r in sorted(regions, key=lambda r: ORDER[r['layer']]):
        for o in out:
            if overlap(o['box'], r['box']) >= 0.6:
                o['box'] = union([o['box'], r['box']])
                if r['layer'] not in o['layers']:
                    o['layers'].append(r['layer'])
                break
        else:
            out.append({**r, 'layers': [r['layer']]})
    return out


# ---------------------------------------------------------------- review sheet
COLOR = {'L1': (220, 30, 30), 'L2': (235, 130, 0), 'face': (200, 0, 200), 'L3': (20, 90, 230)}


def font(size):
    for f in ('arialbd.ttf', 'DejaVuSans-Bold.ttf', 'Arial Bold.ttf'):
        try:
            return ImageFont.truetype(f, size)
        except OSError:
            pass
    try:
        return ImageFont.load_default(size=size)
    except TypeError:
        return ImageFont.load_default()


def review_sheet(rows, out, mode):
    """rows: [(name, original path, result path, regions)]; only images with regions get a row."""
    rows = [r for r in rows if r[3]]
    colw, gap, f, fs = 800, 16, font(15), font(20)
    blocks = []
    for name, orig, res, regs in rows:
        a = Image.open(orig).convert('RGB')
        k = colw / a.width
        a = a.resize((colw, round(a.height * k)))
        b = Image.open(res).convert('RGB').resize(a.size)
        d = ImageDraw.Draw(a)
        for r in regs:
            x, y, w, h = [v * k for v in r['box']]
            c = (150, 150, 150) if r['kept'] else COLOR[r['layers'][0]]
            d.rectangle([x, y, x + w, y + h], outline=c, width=2)
            tag = f"{r['n']} {r['type']}" + (' (kept)' if r['kept'] else '')
            tw = d.textlength(tag, font=f)
            ty = y - 18 if y >= 18 else y + h + 1
            d.rectangle([x, ty, x + tw + 6, ty + 17], fill=c)
            d.text((x + 3, ty), tag, fill='white', font=f)
        parts = [f"{r['n']} {r['type']} [{'+'.join(r['layers'])}]" + (' kept' if r['kept'] else '') for r in regs]
        cap = ['']
        for part in parts:  # wrap the list to the sheet's width
            if cap[-1] and d.textlength(cap[-1] + '   ' + part, font=f) > 2 * colw:
                cap.append('')
            cap[-1] += ('   ' if cap[-1] else '') + part
        blocks.append((name, a, b, cap))
    # A JPEG cannot be taller than 65535 px, and a workday session blurred 314 screens into one sheet
    # far taller than that ("broken data stream when writing image file"). So the sheet is cut into
    # pages of at most SHEET_PAGE px: <out>, then <out stem>-2, -3 ... beside it.
    width, out = 2 * colw + 3 * gap, Path(out)
    tall = lambda blk: blk[1].height + 50 + 20 * len(blk[3])
    pages, page = [], []
    for blk in blocks:
        if page and 70 + sum(map(tall, page)) + tall(blk) + gap > SHEET_PAGE:
            pages.append(page)
            page = []
        page.append(blk)
    pages.append(page)
    for n, page in enumerate(pages, 1):
        height = 70 + sum(map(tall, page)) + gap
        im = Image.new('RGB', (width, max(height, 120)), 'white')
        d = ImageDraw.Draw(im)
        more = f'  -  page {n} of {len(pages)}' if len(pages) > 1 else ''
        d.text((gap, 14), f'PII review ({mode}){more}  -  left: found, right: as in img/   '
                          'red L1 pattern  orange L2 label/name  purple face  blue L3 visual  grey kept', fill='black', font=fs)
        y = 60
        for name, a, b, cap in page:
            d.text((gap, y), name, fill='black', font=fs)
            y += 28
            im.paste(a, (gap, y)); im.paste(b, (2 * gap + colw, y))
            y += a.height + 4
            for line in cap:
                d.text((gap, y), line, fill=(60, 60, 60), font=f)
                y += 20
            y += 18
        if not blocks:
            d.text((gap, 60), 'nothing found and nothing added', fill='black', font=fs)
        im.save(out if n == 1 else out.with_name(f'{out.stem}-{n}{out.suffix}'), quality=88)


# ---------------------------------------------------------------- stamp in lesson.json
def write_stamp(lesson, stamp):
    text = lesson.read_text(encoding='utf-8-sig')
    line = '  "pii": ' + json.dumps(stamp, ensure_ascii=False) + ','
    if re.search(r'^  "pii": .*,$', text, re.M):
        text = re.sub(r'^  "pii": .*,$', lambda m: line, text, count=1, flags=re.M)
    else:
        text = re.sub(r'^\{\s*\n', lambda m: '{\n' + line + '\n', text, count=1)
    if json.loads(text).get('pii') != stamp:  # unusual formatting: rewrite the whole file
        data = json.loads(lesson.read_text(encoding='utf-8-sig'))
        data['pii'] = stamp
        text = json.dumps(data, ensure_ascii=False, indent=2) + '\n'
    lesson.write_text(text, encoding='utf-8')


# ---------------------------------------------------------------- main
def opts(args, name):
    out, i = [], 0
    while i < len(args):
        if args[i] == name:
            i += 1
            while i < len(args) and not args[i].startswith('--'):
                out.append(args[i]); i += 1
        else:
            i += 1
    return out


def main(argv):
    if len(argv) < 2 or argv[0].startswith('--'):
        sys.exit(__doc__)
    lesson, work = Path(argv[0]).resolve(), Path(argv[1]).resolve() / 'pii'
    args = argv[2:]
    root = lesson.parent
    L = json.loads(lesson.read_text(encoding='utf-8-sig'))
    lang = (opts(args, '--lang') or [L.get('language', 'en')])[0]
    scales = [float(x) for x in (opts(args, '--scales') or ['2,3'])[0].split(',')]
    scales = [int(s) if s == int(s) else s for s in scales]
    off = '--off' in args
    (work / 'originals').mkdir(parents=True, exist_ok=True)

    edits_p = work / 'edits.json'
    edits = {'names': [], 'add': [], 'keep': []}
    if edits_p.exists() and '--reset-edits' not in args:
        edits.update(json.loads(edits_p.read_text(encoding='utf-8')))
    for n in opts(args, '--names'):
        edits['names'] += [x.strip() for x in n.split(',') if x.strip() and x.strip() not in edits['names']]
    for a in opts(args, '--add'):
        m = re.fullmatch(r'(.+?):(\d+),(\d+),(\d+),(\d+)(?::(.+))?', a)
        if not m:
            sys.exit(f'--add takes <img>:<x>,<y>,<w>,<h>[:<type>], not {a!r}')
        edits['add'].append({'image': Path(m[1]).name, 'box': [int(m[i]) for i in range(2, 6)], 'type': m[6] or 'visual'})
    last = json.loads((work / 'regions.json').read_text(encoding='utf-8')) if (work / 'regions.json').exists() else {}
    for k in opts(args, '--keep'):
        img, _, n = k.rpartition('#')
        r = next((r for r in last.get(img, []) if str(r['n']) == n), None)
        if not r:
            sys.exit(f'--keep {k}: no such region in the last run (ids look like 04-customer.jpg#3)')
        edits['keep'].append({'image': img, 'box': r['box'], 'type': r['type']})
    edits_p.write_text(json.dumps(edits, ensure_ascii=False, indent=1), encoding='utf-8')

    # the images the page shows; a file this pass did not write is a new original
    state_p = work / 'state.json'
    state = json.loads(state_p.read_text(encoding='utf-8')) if state_p.exists() else {}
    rels = list(dict.fromkeys(c['img'] for c in L['cards'] if c.get('img')))
    origs = {}
    for rel in rels:
        p = root / rel
        if not p.exists():
            sys.exit(f'{rel}: no such file')
        name = Path(rel).name
        o = work / 'originals' / name
        if not (state.get(rel, {}).get('out') == sha(p) and o.exists()):
            shutil.copyfile(p, o)
        origs[name] = o

    labels, birth_words = load_labels()
    names = sorted({key(t) for n in edits['names'] for t in n.split() if len(key(t)) >= 3})
    ocr = None if off else ocr_lines(origs, work, ocr_langs(lang) if os.name == 'nt' else [], scales)
    if not off and ocr is None:
        print('warning: no OCR on this system; layers 1 and 2 did not run. Layer 3 (looking at every image) is the only check.')
    found_faces = True
    report, regions_out, rows, stamp_imgs = [], {}, [], {}
    for rel in rels:
        name = Path(rel).name
        o, dst = origs[name], root / rel
        size = Image.open(o).size
        regs = []
        if not off:
            if ocr:
                regs += detect(ocr.get(name, []), size, labels, birth_words, names, Image.open(o).convert('L'))
            if '--no-faces' not in args:
                fs = faces(o)
                if fs is None:
                    found_faces = False
                else:
                    regs += fs
            for a in edits['add']:
                if a['image'] == name:
                    regs.append({'type': a['type'], 'layer': 'L3', 'box': a['box'], 'text': ''})
        regs = merge(regs)
        auto = sorted([r for r in regs if r['layer'] != 'L3'], key=lambda r: (r['box'][1], r['box'][0]))
        regs = auto + [r for r in regs if r['layer'] == 'L3']
        for i, r in enumerate(regs, 1):
            r['n'] = i
            r['kept'] = any(k['image'] == name and iou(k['box'], r['box']) >= 0.5 for k in edits['keep'])
        todo = [r['box'] for r in regs if not r['kept']]
        if todo:
            im = Image.open(o).convert('RGB')
            blur_boxes(im, todo)
            save_image(im, dst)
        elif o.resolve() != dst.resolve():
            shutil.copyfile(o, dst)
        state[rel] = {'orig': sha(o), 'out': sha(dst)}
        stamp_imgs[rel] = state[rel]['out']
        regions_out[name] = [{'n': r['n'], 'type': r['type'], 'layers': r['layers'], 'box': r['box'], 'kept': r['kept'],
                              'text': mask(r['text'])} for r in regs]
        rows.append((name, o, dst, regs))
        for r in regs:
            report.append(f"{name}#{r['n']}\t{r['type']}\t{'+'.join(r['layers'])}\t{','.join(map(str, r['box']))}\t"
                          f"{'kept' if r['kept'] else 'blurred'}\t{mask(r['text'])}")

    state_p.write_text(json.dumps(state, indent=1), encoding='utf-8')
    (work / 'regions.json').write_text(json.dumps(regions_out, ensure_ascii=False, indent=1), encoding='utf-8')
    sheet = Path((opts(args, '--sheet') or [work / 'pii-review.jpg'])[0])
    sheet.parent.mkdir(parents=True, exist_ok=True)
    mode = 'off' if off else 'on'
    review_sheet(rows, sheet, mode)
    stamp = {'mode': mode, 'ocr': bool(ocr), 'faces': found_faces and not off and '--no-faces' not in args,
             'at': datetime.now().isoformat(timespec='seconds'), 'images': stamp_imgs}
    write_stamp(lesson, stamp)
    head = 'id\ttype\tlayer\tbox x,y,w,h\tstate\ttext (masked)'
    (work / 'report.txt').write_text(head + '\n' + '\n'.join(report) + '\n', encoding='utf-8')
    print(head)
    print('\n'.join(report) if report else '(no regions)')
    blurred = sum(1 for r in report if '\tblurred\t' in r)
    print(f'pii {mode}: {len(rels)} images, {blurred} regions blurred, {len(report) - blurred} kept; '
          f'OCR {"on" if ocr else "off"}, faces {"on" if stamp["faces"] else "off"}')
    if off:
        print('WARNING: the PII pass is OFF for this run; img/ holds the unblurred originals.')
    print(f'review sheet: {sheet}')


if __name__ == '__main__':
    main(sys.argv[1:])
