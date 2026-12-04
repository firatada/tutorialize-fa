"""Pick, crop and blur key frames. Needs Pillow (setup installs it).

  python keyframes.py sheet <frames-dir> <out.jpg> <from>-<to> [--n 12] [--screens screens.md]
  python keyframes.py sheet <frames-dir> <out.jpg> --lesson lesson.json --step N [--n 12] [--screens screens.md]
  python keyframes.py sheet <frames-dir> <out.jpg> --at <t>,<t>,...
  python keyframes.py crop <in.jpg> <out.jpg> <x>,<y>,<w>,<h>
  python keyframes.py recut <lesson.json> <work-dir>
  python keyframes.py blur <in.jpg> <out.jpg> <x>,<y>,<w>,<h> [<x>,<y>,<w>,<h> ...]

Frames are ffmpeg's 1 fps output, f_N.jpg showing second N-1. Times are mm:ss or hh:mm:ss.
The frames are a scan: they are there so OCR and a person can find the moment, and ffmpeg writes
them at its own JPEG quality, which smears small text. A picture that ships is cut from the
recording instead - the same frame, decoded again - which prepare.py noted in <work-dir>/source.txt.
sheet: a contact sheet of candidate frames, each labelled with its time and file name. Candidates
  are the screen changes from screens.md inside the range when given, else evenly spaced frames;
  --step N takes the ranges of step N (counted among steps only) from lesson.json.
crop: cuts a box given in the input image's pixels and prints the "img_crop" value for lesson.json.
recut: cuts every picture of a lesson again, from the recording, into the boxes its "img_crop"
  already records. For a lesson whose pictures were cut from a frame. Run pii.py straight after:
  what it writes is unblurred, and the build takes only what pii.py wrote.
blur: pixelates and blurs each box (pixels of the input image) and prints one line per box, for the
  report. The input and output may be the same file. pii.py blurs the same way; use it for the
  lesson's images, since the build accepts only images that pii.py wrote.
"""
import json, re, shutil, subprocess, sys, tempfile
from pathlib import Path
from PIL import Image, ImageDraw, ImageFilter, ImageFont

SCAN = re.compile(r'f_(\d+)\.jpg', re.I)


def source_video(path):
    """Where the recording is, as prepare.py noted it beside the frames it cut."""
    for d in Path(path).resolve().parents:
        note = d / 'source.txt'
        if note.exists():
            v = Path(note.read_text(encoding='utf-8').strip())
            return v if v.exists() else None
    return None


def frame_image(path):
    """The moment at the quality the recording has, and whether it came from there.

    The scan frame says *which* moment; the recording says what it looked like. ffmpeg's 1 fps
    output is a small JPEG of a whole 1920x1080 screen, so the text in it is already smeared before
    anything is cropped. Decoding that one frame again costs under a second and loses nothing.
    The frame wanted is the one the fps filter was showing at second t: the last frame at or before
    it, which is why a window is decoded and its last frame taken."""
    m = SCAN.fullmatch(Path(path).name)
    video = source_video(path) if m else None
    if not video:
        return Image.open(path).convert('RGB'), False
    t = int(m[1]) - 1  # f_N is the fps filter's output at second N-1
    a = max(0, t - 1)
    tmp = Path(tempfile.mkdtemp(prefix='keyframe-'))
    try:
        subprocess.run(['ffmpeg', '-v', 'error', '-ss', str(a), '-copyts', '-t', str(t - a + 0.2),
                        '-i', str(video),
                        '-vf', f'select=between(t\\,{a}\\,{t})', '-fps_mode', 'passthrough',
                        '-f', 'image2', str(tmp / '%04d.png')], check=True)
        shots = sorted(tmp.glob('*.png'))
        if not shots:
            return Image.open(path).convert('RGB'), False
        return Image.open(shots[-1]).convert('RGB'), True
    except Exception as e:
        print(f'NOTE: {video.name} could not be read ({e}); the scan frame is used instead.')
        return Image.open(path).convert('RGB'), False
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def save(im, out):
    """A screenshot is small coloured text, which 4:2:0 smears at any quality number, so the
    colour is kept at full resolution. A .png name is written as PNG instead."""
    if str(out).lower().endswith('.png'):
        im.save(out)
    else:
        im.save(out, quality=95, subsampling=0)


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
    im, clean = frame_image(src)
    x2, y2 = min(x + w, im.width), min(y + h, im.height)
    save(im.crop((x, y, x2, y2)), out)
    print(json.dumps({'img_crop': {'frame': Path(src).name, 'box': [x, y, x2 - x, y2 - y]}}))
    if not clean:
        print('NOTE: cut from the scan frame, so the picture carries that frame\'s compression; '
              'the recording itself was not reachable from here.')


def recut(args):
    if len(args) < 2:
        sys.exit('recut takes <lesson.json> <work-dir>')
    lesson, work = Path(args[0]).resolve(), Path(args[1]).resolve()
    L = json.loads(lesson.read_text(encoding='utf-8-sig'))
    done, left = 0, []
    for c in L.get('cards', []):
        rel, cr = c.get('img'), c.get('img_crop')
        if not rel or not cr:
            if rel:
                left.append(f'{rel} (no img_crop: nothing says where it was cut from)')
            continue
        im, clean = frame_image(work / 'frames' / cr['frame'])
        if not clean:
            left.append(f'{rel} (the recording was not reachable)')
            continue
        x, y, w, h = cr['box']
        save(im.crop((x, y, min(x + w, im.width), min(y + h, im.height))), lesson.parent / rel)
        print(f'{rel} <- {cr["frame"]} {x},{y},{w},{h}')
        done += 1
    for l in left:
        print(f'left as it was: {l}')
    if done:
        print(f'{done} picture(s) cut again from the recording. They are UNBLURRED: run pii.py now. '
              f'The build refuses them until it has.')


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
    save(im, out)

if __name__ == '__main__':
    if len(sys.argv) < 4 or sys.argv[1] not in ('sheet', 'crop', 'recut', 'blur'):
        sys.exit(__doc__)
    {'sheet': sheet, 'crop': crop, 'recut': recut, 'blur': blur}[sys.argv[1]](sys.argv[2:])
