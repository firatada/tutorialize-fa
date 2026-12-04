"""Run the slow, independent preparation jobs at the same time and log how long each took.

  python prepare.py <video> <work-dir> --lang <tag> [--kind video|screen|meeting] [--no-ocr]
                    [--transcribe <command and arguments ...>]

Two lanes run in parallel, so the wall time is about the longer lane instead of the sum:
  frames lane:     ffmpeg 1 fps frames -> Windows OCR (ocr-dir.ps1) -> screens.py
                   (OCR reads the frames, so these three run in order; OCR is skipped off Windows
                   or with --no-ocr)
  transcribe lane: everything after --transcribe, run as given (no shell), e.g. a WhisperX command;
                   omit it when the source has captions or the transcript is made another way.
Outputs in <work-dir>: frames/f_NNNN.jpg, ocr.jsonl, screens.md, dropped.txt, source.txt (where the
recording is, so a picture can be cut from it rather than from a frame), <lane>.log, timing.txt.
Paths travel as arguments, never inside a generated .ps1, so non-ASCII paths are safe on Windows.
Exit code 1 if any lane failed; its log says why.
"""
import os, subprocess, sys, threading, time
from pathlib import Path

args = sys.argv[1:]
cmd = []
if '--transcribe' in args:
    i = args.index('--transcribe')
    args, cmd = args[:i], args[i + 1:]
opt = lambda name, d=None: args[args.index(name) + 1] if name in args else d
video, work = Path(args[0]).resolve(), Path(args[1]).resolve()
lang, kind = opt('--lang'), opt('--kind', 'video')
here = Path(__file__).resolve().parent
ocr = os.name == 'nt' and '--no-ocr' not in args
if ocr and not lang:
    sys.exit('--lang <tag> is required for OCR (the recording\'s language), or pass --no-ocr')
(work / 'frames').mkdir(parents=True, exist_ok=True)
# The frames are a scan, not the picture: whoever ships one cuts it from the recording again, at
# the quality the recording has. So the recording says where it is, beside the frames it produced.
(work / 'source.txt').write_text(str(video), encoding='utf-8')

results, lock, t0 = {}, threading.Lock(), time.time()


def note(line):
    with lock:
        print(line, flush=True)
        with open(work / 'timing.txt', 'a', encoding='utf-8') as f:
            f.write(line + '\n')


def run(lane, steps):
    with open(work / f'{lane}.log', 'w', encoding='utf-8') as log:
        for name, argv in steps:
            t = time.time()
            rc = subprocess.call(argv, stdout=log, stderr=subprocess.STDOUT)
            note(f'{name}: {time.time() - t:.0f}s exit={rc}')
            if rc:
                results[lane] = rc
                return
    results[lane] = 0


frames = [('frames', ['ffmpeg', '-loglevel', 'error', '-y', '-i', str(video), '-vf', 'fps=1',
                      str(work / 'frames' / 'f_%04d.jpg')])]
if ocr:
    frames += [('ocr', ['powershell', '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', str(here / 'ocr-dir.ps1'),
                        '-Dir', str(work / 'frames'), '-Out', str(work / 'ocr.jsonl'), '-Lang', lang]),
               ('screens', [sys.executable, str(here / 'screens.py'), str(work / 'ocr.jsonl'), str(work / 'screens.md'),
                            '--kind', kind, '--dropped', str(work / 'dropped.txt')])]
lanes = {'frames': frames}
if cmd:
    lanes['transcribe'] = [('transcribe', cmd)]

threads = [threading.Thread(target=run, args=(k, v)) for k, v in lanes.items()]
for t in threads:
    t.start()
for t in threads:
    t.join()
note(f'wall: {time.time() - t0:.0f}s ({", ".join(f"{k} exit={v}" for k, v in results.items())})')
sys.exit(1 if any(results.values()) else 0)
