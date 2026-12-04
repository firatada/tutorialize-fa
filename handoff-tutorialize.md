# Handoff: a "Create lesson" feature for Voice to Text (from tutorialize-fa)

Written 2026-11-16 by the session that built tutorialize-fa (folder `C:\Users\firat\mindmap`). That session never touched this project's code. This file is the whole brief.

## Goal
Voice to Text is to be treated as a **commercial product**; the user decided this on 2026-11-16. The feature is a **Create lesson** action on a recording. It turns a meeting, screen recording or tutorial video into a bilingual (EN/TR), left-to-right, illustrated lesson page in which nothing said is dropped. The engine already exists as the tutorialize-fa skill. The job is to bring it into this product: design first, then build.

Read first, as this project's CLAUDE.md says: `C:\Users\firat\mindmap\voice-to-text.md`. It covers the two tiers, "the cost is the media", and "nothing leaves the machine". Every decision below has to fit that page.

## What tutorialize-fa is
- **Repo:** `https://github.com/firatada/tutorialize-fa`. It is **private since 2026-11-16**; before that it was public under MIT for about a day (0.1.0 only), and no forks or stars existed.
- **Where it lives locally:** the clone is `C:\Users\firat\apps\tutorialize-fa`, at version 0.4.0, commit d1509cf. `~/.claude/skills/tutorialize-fa` is a junction to its `skills\tutorialize-fa`. Its `memory.md` and `SKILL.md` are the operational truth.
- **Pipeline:**
  1. Get the transcript.
  2. Extract frames at 1 per second.
  3. Run Windows OCR on the frames (`ocr-dir.ps1`, with `-Words` for word boxes).
  4. Group the frames into distinct screens (`screens.py --kind meeting|video|screen`).
  5. A model (Claude) chooses the steps, picks a key frame for each, and writes the cards in EN+TR into `lesson.json`, each with the transcript ranges it `covers`.
  6. Blur personal data (`pii.py`).
  7. Build the page (`lesson-build.py`).
- **The deterministic part:**
  - The build is deterministic and has two gates.
  - **Coverage gate:** every transcript line must fall inside some card's `covers`, or the build exits 1.
  - **PII gate:** every image's hash must match the stamp `pii.py` wrote, or the build exits 2.
  - `prepare.py` runs transcription in parallel with frames → OCR → screens.
- **The PII pass (0.4.0)** is on by default:
  - Layer 1: patterns with checksums (TC kimlik, IBAN, Luhn card, phone, email, address markers).
  - Layer 2: labels, where the value next to "Kimlik No", "Ad Soyad" and the like is blurred.
  - YuNet face detection.
  - Layer 3: a mandatory visual check by the model.
  - It also writes a before/after review sheet.

## Evidence from the first real test (2026-11-16)
- **Source:** a 98-minute client meeting, private, using this app's recording file. Its output stays local and must never be copied anywhere.
- **Result:** 22 steps plus 5 extra cards, coverage 2520/2520, 182 personal-data regions blurred.
- **Timings without transcription, about 35 minutes in total:**

  | Step | Time |
  |---|---|
  | Frames | 101 s |
  | OCR | 845 s |
  | Screens | 82 s |
  | Model planning and key-frame choice | about 6.5 min |
  | Model writing EN+TR | 493 s |
  | Build | 1 s |

- **Transcription:** WhisperX (large-v3-turbo, CPU int8) took 6590 s. This app already makes the transcript, with speakers, at about 45 min per hour on Best quality, so the feature should **reuse this app's transcript** and never transcribe twice.
- **Finding:** frames of a real application form showed the user's own ID number, phone, email and address. The PII pass exists because of this.

## What this app already gives the feature
- The transcript and its revisions (`segments.text`).
- Speaker names, used to label opinions by speaker ("X's view").
- Hidden lines, which should be left out of the lesson or at least out of coverage; this needs deciding.
- `has_video`, the file in `data/recordings/video`, and the job queue with resume.
- The players. The biggest gain is that `@mm:ss` in a lesson can jump to **this recording's** moment in our own player; today it only links to YouTube.

## Decisions the user still has to make (propose; do not decide alone)
1. **Which model writes the lesson.** This is the one part that needs an LLM, and it collides with "nothing leaves the machine".

   | Option | Pros | Cons |
   |---|---|---|
   | a) Claude API with explicit consent, transcript text only | high quality | text leaves the machine; the consent text must sit by the button |
   | b) local model | nothing leaves | likely too weak to keep the coverage gate on a 2500-line meeting; measure before promising |
   | c) the user's own Claude Code skill | works today | personal use only, not a product path |

   The earlier session recommended (a) for the product, with (b) as the future option for the local tier.

2. **Images and the model.** In the skill, the model looks at key frames, both to choose them and for PII layer 3. In a product that means images go to the API. Run layers 1–2 and face detection locally first, so the model only ever sees blurred frames, or send it OCR text only and drop layer 3. This needs a decision.
3. **Which tier the feature sits in.** Per minute of audio in the hosted tier? Free in the local tier with the user's own key? It has to fit the two-tier pricing posture on the mindmap page.
4. **Cross-platform OCR.** Windows OCR exists only on Windows. A hosted worker (Linux) needs Tesseract, PaddleOCR or a vision model; the browser tier needs Tesseract.js, or no OCR at all.
5. **Licence.** The engine was MIT-public for a day. Decide whether the product copy is proprietary from here on; the private repo has no licence change yet.
6. **Where the code lives.** Either vendor the deterministic scripts into this app, or keep tutorialize-fa as a dependency. The skill and the product will drift if both are edited.

## Ideas discussed, in the earlier session's priority order
1. A **Create lesson** button using option (a), with the lesson stored per recording.
2. `@time` links that play this recording in our player.
3. A meeting template: decisions, open points, action items.
4. Editing the lesson in place: fix a card, regenerate one step, merge two steps. It should follow `C:\Users\firat\mindmap\inline-editing.md`.

Later:
- self-check questions per step;
- one course from several recordings;
- a single-file share export (with PII required);
- search across lessons;
- an HTML review page for PII instead of today's 10,000-pixel review strip.

## Acceptance for a first version (to agree with the user first)
- **Create lesson** on a finished recording produces a lesson that opens from the card.
- Coverage is reported, using this app's transcript, hidden lines handled as decided.
- No frame leaves the machine unblurred; whatever is sent to a model is named in the UI before sending.
- The estimate shown before starting is honest (OCR is the long local step).
- Verified in the browser on a non-private test recording, never on the client meeting.

## Next step for this session
1. Read `C:\Users\firat\mindmap\voice-to-text.md`, this project's `memory.md`, and tutorialize-fa's `SKILL.md` and `memory.md`.
2. Bring decisions 1–6 to the user as one short proposal with a recommendation for each.
3. Once agreed, record the decisions in `voice-to-text.md` through the propose-first gate.
4. Then build.

Delete this file once its content lives in those docs.
