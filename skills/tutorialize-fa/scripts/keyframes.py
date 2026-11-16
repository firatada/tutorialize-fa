"""Pick, crop and blur key frames. Needs Pillow (setup installs it).

  python keyframes.py sheet <frames-dir> <out.jpg> <from>-<to> [--n 12] [--screens screens.md]
  python keyframes.py sheet <frames-dir> <out.jpg> --lesson lesson.json --step N [--n 12] [--screens screens.md]
  python keyframes.py sheet <frames-dir> <out.jpg> --at <t>,<t>,...
  python keyframes.py crop <in.jpg> <out.jpg> <x>,<y>,<w>,<h>
  python keyframes.py blur <in.jpg> <out.jpg> <x>,<y>,<w>,<h> [<x>,<y>,<w>,<h> ...]

Frames are ffmpeg's 1 fps output, f_N.jpg showing second N-1. Times are mm:ss or hh:mm:ss.
sheet: a contact sheet of candidate frames, each labelled with its time and file name. Candidates
  are the screen changes from screens.md inside the range when given, else evenly spaced frames;
  --step N takes the ranges of step N (counted among steps only) from lesson.json.
crop: cuts a box given in the input image's pixels and prints the "img_crop" value for lesson.json.
blur: pixelates and blurs each box (pixels of the input image) and prints one line per box, for the
  report. The input and output may be the same file. pii.py blurs the same way; use it for the
  lesson's images, since the build accepts only images that pii.py wrote.
"""
import json, re, sys
from pathlib import Path
from PIL import Image, ImageDraw, ImageFilter, ImageFont


def sec(t):
    p = [int(x) for x in t.split(':')]
    return p[0] * 60 + p[1] if len(p) == 2 else p[0] * 3600 + p[1] * 60 + p[2]


def hms(s):
    return f'{s // 3600:02d}:{s % 3600 // 60:02d}:{s % 60:02d}'


def box(s):
    v = [int(x) for x in s.split(',')]
    if len(v) != 4 or v[2] <= 0 or v[3] <= 0:
        sys.exit(f'a box is x,y,w,h in pixels, not {s!r}')
    return v


def opt(args, name, default=None):
    return args[args.index(name) + 1] if name in args else default


def frame_no(p):
    return int(re.search(r'(\d+)', p.stem)[1]) - 1  # f_0001.jpg is second 0


def spread(items, n):
    if len(items) <= n:
        return items
    return [items[round(i * (len(items) - 1) / (n - 1))] for i in range(n)] if n > 1 else items[:1]


def sheet(args):
    frames_dir, out = Path(args[0]), args[1]
    frames = {frame_no(p): p for p in frames_dir.glob('f_*.jpg')}
    if not frames:
        sys.exit(f'no f_*.jpg frames in {frames_dir}')
    n = int(opt(args, '--n', 12))
    if '--at' in args:
        secs = [sec(t) for t in opt(args, '--at').split(',')]
    else:
        if '--lesson' in args:
            L = json.load(open(opt(args, '--lesson'), encoding='utf-8'))
            steps = [c for c in L['cards'] if not c.get('extra')]
            ranges = [tuple(map(sec, r.split('-'))) for r in steps[int(opt(args, '--step')) - 1]['covers']]
        else:
            ranges = [tuple(map(sec, args[2].split('-')))]
        inside = lambda s: any(a <= s <= b for a, b in ranges)
        if '--screens' in args:  # the last frame of each screen that ends inside the range
            text = open(opt(args, '--screens'), encoding='utf-8').read()
            cand = sorted({frame_no(Path(f)) for f in re.findall(r'\] (f_\d+\.jpg):', text)})
            cand = [s for s in cand if inside(s) and s in frames]
        else:
            cand = [s for s in sorted(frames) if inside(s)]
        secs = spread(cand, n)
    secs = [s for s in secs if s in frames]
    if not secs:
        sys.exit('no frames in that range')
    W, H, cols, bar = 480, 270, 3, 28
    rows = (len(secs) + cols - 1) // cols
    im = Image.new('RGB', (W * cols, (H + bar) * rows), 'white')
    d = ImageDraw.Draw(im)
    try:
        font = ImageFont.load_default(size=18)
    except TypeError:  # Pillow before 10.1
        font = ImageFont.load_default()
    for i, s in enumerate(secs):
        f = Image.open(frames[s]).convert('RGB')
        size = f.size
        f.thumbnail((W - 4, H))
        x, y = (i % cols) * W, (i // cols) * (H + bar)
        im.paste(f, (x + 2, y + bar))
        d.text((x + 6, y + 4), f'{hms(s)}  {frames[s].name}', fill='black', font=font)
        print(f'{hms(s)}  {frames[s].name}  {size[0]}x{size[1]}')
    im.save(out, quality=85)
    print(f'sheet: {out} ({len(secs)} frames)')


def crop(args):
    src, out, (x, y, w, h) = args[0], args[1], box(args[2])
    im = Image.open(src)
    im.load()
    x2, y2 = min(x + w, im.width), min(y + h, im.height)
    im.crop((x, y, x2, y2)).save(out, quality=90)
    print(json.dumps({'img_crop': {'frame': Path(src).name, 'box': [x, y, x2 - x, y2 - y]}}))


def blur_boxes(im, boxes):
    """Pixelate, then blur, each box of a PIL image in place. The block is half the box's shorter
    side (at least 8 px), so a line of text becomes one or two rows of blocks and cannot be read."""
    for x, y, w, h in boxes:
        x, y = max(0, int(x)), max(0, int(y))
        x2, y2 = min(im.width, int(x + w)), min(im.height, int(y + h))
        if x2 <= x or y2 <= y:
            continue
        r = im.crop((x, y, x2, y2))
        k = max(8, min(r.size) // 2)
        small = r.resize((max(1, -(-r.width // k)), max(1, -(-r.height // k))), Image.BOX)
        im.paste(small.resize(r.size, Image.NEAREST).filter(ImageFilter.GaussianBlur(k / 2)), (x, y))
    return im


def blur(args):
    src, out, boxes = args[0], args[1], [box(b) for b in args[2:]]
    if not boxes:
        sys.exit('give at least one box x,y,w,h')
    im = blur_boxes(Image.open(src).convert('RGB'), boxes)
    for x, y, w, h in boxes:
        print(f'blurred {Path(out).name} {x},{y},{w},{h}')
    im.save(out, quality=90)

if __name__ == '__main__':
    if len(sys.argv) < 4 or sys.argv[1] not in ('sheet', 'crop', 'blur'):
        sys.exit(__doc__)
    {'sheet': sheet, 'crop': crop, 'blur': blur}[sys.argv[1]](sys.argv[2:])
