"""Synthetic test for scripts/pii.py: fake personal data drawn with Pillow, checked against what the pass blurs.

  python tests/pii-synthetic.py [<work-dir>]

Every value here is invented: the ID number (12345678950), IBAN and card (4242...) are checksum-valid
test values, the phone
numbers are in reserved or obviously fake ranges, the e-mail domains are example.com/.org.
Positives must be blurred (true positive), negatives must not be (a hit is a false positive), and any
blurred region that touches neither is counted as a false positive too. Needs Windows OCR (layers 1
and 2 run on it); exit 0 only when every positive is caught and nothing else is blurred.
"""
import json, shutil, subprocess, sys, tempfile
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
PII = ROOT / 'skills' / 'tutorialize-fa' / 'scripts' / 'pii.py'


def iban(country, bban):
    n = int(''.join(str(int(c, 36)) for c in bban + country + '00'))
    return f'{country}{98 - n % 97:02d}{bban}'


def spaced(s, k=4):
    return ' '.join(s[i:i + k] for i in range(0, len(s), k))


TR_IBAN = spaced(iban('TR', '99999' + '0' + '0000000000000001'))
DE_IBAN = 'DE89 3704 0044 0532 0130 00'  # the IBAN standard's own example

# (label drawn before the value or None, value, expected type or None for a negative)
FORM = [  # label on the same line, label above the value, mixed sizes
    ('Ad Soyad:', 'Ayşe Örnek', 'name', 'right', 24),
    ('TC Kimlik No:', '12345678950', 'id number', 'right', 24),
    ('Telefon:', '0555 555 55 55', 'phone', 'right', 24),
    ('E-posta:', 'ayse.ornek@example.com', 'email', 'right', 24),
    ('Adres:', 'Örnek Mah. Deneme Cad. No: 1 Daire 2', 'address', 'right', 24),
    ('Doğum Tarihi:', '01.01.1990', 'birth date', 'right', 24),
    ('Name', 'John Example', 'name', 'below', 18),
    ('Date of birth', '02/03/1985', 'birth date', 'below', 18),
    ('Mobile phone', '+44 20 7946 0000', 'phone', 'below', 18),
]
FREE = [  # no labels: layer 1 patterns alone, then negatives; [brackets] mark the part that is checked
    (None, f'Transfer to [{TR_IBAN}] today', 'iban', None, 22),
    (None, f'Old account [{DE_IBAN}]', 'iban', None, 22),
    (None, 'Card [4242 4242 4242 4242] exp 12/30', 'payment card', None, 22),
    (None, 'Write to [test.user@example.org] for help', 'email', None, 22),
    (None, 'Ship to [221B Example Street, Flat 3]', 'address', None, 22),
    (None, 'Reference [12345678950] was checked', 'id number', None, 16),
    (None, 'Kayıt [12345678901] açıldı', None, None, 22),
    (None, 'Order [98765432100] shipped', None, None, 22),
    (None, 'Invoice No: [2024001234]', None, None, 22),
    (None, 'Toplam: [1.250.000,00] TL', None, None, 22),
    (None, 'Meeting date [15.11.2026] at 10:30', None, None, 22),
    (None, 'Version [5.12.2], page 3 of 12', None, None, 22),
]


def font(size):
    for f in ('arial.ttf', 'DejaVuSans.ttf', 'Arial.ttf'):
        try:
            return ImageFont.truetype(f, size)
        except OSError:
            pass
    return ImageFont.load_default(size=size)


def draw(path, items):
    im = Image.new('RGB', (1280, 720), 'white')
    d = ImageDraw.Draw(im)
    truth, y = [], 30
    for label, value, kind, where, size in items:
        f = font(size)
        x = 40
        if label:
            d.text((x, y), label, fill=(90, 90, 90), font=f)
            if where == 'right':
                x = 40 + 260
            else:
                y += int(size * 1.6)
                x = 48
        pre, _, rest = value.partition('[')
        part, _, post = rest.partition(']') if rest else (pre, '', '')
        if not rest:
            pre = ''
        text = pre + part + post
        d.text((x, y), text, fill='black', font=f)
        bb = d.textbbox((x + d.textlength(pre, font=f), y), part, font=f)
        truth.append({'value': text, 'type': kind, 'box': [bb[0], bb[1], bb[2] - bb[0], bb[3] - bb[1]]})
        y += int(size * 2.6)
    im.save(path, quality=95)
    return truth


def overlap(a, b):  # share of a inside b
    w = min(a[0] + a[2], b[0] + b[2]) - max(a[0], b[0])
    h = min(a[1] + a[3], b[1] + b[3]) - max(a[1], b[1])
    return 0 if w <= 0 or h <= 0 else w * h / (a[2] * a[3])


def main():
    tmp = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(tempfile.mkdtemp(prefix='pii-test-'))
    lesson_dir, work = tmp / 'lesson', tmp / 'work'
    shutil.rmtree(lesson_dir, ignore_errors=True); shutil.rmtree(work, ignore_errors=True)
    (lesson_dir / 'img').mkdir(parents=True)
    truth = {'form.jpg': draw(lesson_dir / 'img' / 'form.jpg', FORM),
             'free.jpg': draw(lesson_dir / 'img' / 'free.jpg', FREE)}
    lesson = {'title': {'en': 'PII test', 'tr': 'PII testi'}, 'sub': '', 'language': 'tr', 'glossary': [],
              'cards': [{'kicker': 'Step', 'title': n, 'body': [], 'img': f'img/{n}', 'covers': []} for n in truth]}
    (lesson_dir / 'lesson.json').write_text(json.dumps(lesson, ensure_ascii=False, indent=2), encoding='utf-8')
    rc = subprocess.call([sys.executable, str(PII), str(lesson_dir / 'lesson.json'), str(work)])
    if rc:
        sys.exit(f'pii.py exited {rc}')
    regions = json.loads((work / 'pii' / 'regions.json').read_text(encoding='utf-8'))
    tp = fn = fp = tn = 0
    for name, items in truth.items():
        regs = [r for r in regions[name] if not r['kept']]
        used = set()
        for t in items:
            hit = [i for i, r in enumerate(regs) if overlap(t['box'], r['box']) > 0.5]
            used.update(i for i, r in enumerate(regs) if overlap(r['box'], t['box']) > 0 or overlap(t['box'], r['box']) > 0)
            if t['type']:
                ok = bool(hit)
                tp += ok; fn += not ok
                got = ', '.join(sorted({regs[i]['type'] for i in hit})) or '-'
                print(f"{'TP' if ok else 'FN'}  {name:9} {t['type']:13} found as: {got:24} {t['value']}")
            else:
                fp += bool(hit); tn += not hit
                print(f"{'FP' if hit else 'TN'}  {name:9} {'negative':13} {'':34} {t['value']}")
        for i, r in enumerate(regs):
            if i not in used:
                fp += 1
                print(f"FP  {name:9} stray region #{r['n']} {r['type']} {r['box']}")
    print(f'true positives {tp}, missed {fn}, false positives {fp}, true negatives {tn}')
    print(f'work folder: {tmp}')
    sys.exit(1 if fn or fp else 0)


if __name__ == '__main__':
    main()
