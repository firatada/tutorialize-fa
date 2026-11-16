# tutorialize-fa

A public Claude Code plugin with one skill, `skills/tutorialize-fa`, that turns a recording into a bilingual (EN/TR) illustrated tutorial page.

Read [memory.md](../memory.md) before any change AND before answering any question about how something works or should work; the code is only the implementation of what it and `SKILL.md` describe.

Test:
- `python skills/tutorialize-fa/scripts/lesson-build.py skills/tutorialize-fa/examples/lesson.json skills/tutorialize-fa/examples/transcript.txt <temp>/example.html` prints `coverage: 6/6` and exits 0.
- `claude plugin validate .` passes.
- `setup.ps1 -Check` / `setup.sh --check` report every dependency without changing anything.

This repo is public: never commit recordings, frames, OCR output or anything personal.
