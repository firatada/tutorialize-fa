# Logo brief: tutorialize-fa

A self-contained brief for drawing the logo and the system tray icon of **tutorialize-fa**.

## The product
- A desktop tool for Windows. It records a meeting (the voices) and the user's desktop (the screen), then turns that recording into a step-by-step tutorial: a readable lesson with pictures of the screen at each step.
- Everything runs on the user's own computer; nothing is uploaded.
- Who uses it: consultants and teams who show how a piece of software is used and want that turned into training material without writing it by hand.
- What the logo must say, in one line: **a screen recording becomes a lesson.**

## The name
- Written exactly `tutorialize`, all lowercase.
- `fa` is the author's signature (initials). It is always small and quiet, never competing with the word, and it sits right after the word, on the word's baseline (as in `tutorialize fa`, with `fa` much smaller). Not floating alone in a corner.

## Look and feel
- Flat, crisp shapes, 1 px clean edges, at most a slight colour-matched glow. No 3D, no photo realism, no gloss.
- Colours (hex):
  - Tile gradient: `#1b4df5` (top left) to `#33c6f4` (bottom right)
  - Marks on the tile: white `#ffffff`
  - One accent: gold `#f5b82e`
  - Text on a light background: navy `#0a1a40`; light background `#f4f6fb`
  - Dark background `#0b1020`; on it the word is white and `fa` is `#33c6f4`
  - Recording red `#e11d48`; paused amber `#f5a623`
- Typeface: **Plus Jakarta Sans** (Google Fonts, free): weight 700 for `tutorialize`, 600 for `fa`.

## What to make

| File | Size | What |
|---|---|---|
| `logo.png` | 1024×1024 | App icon: a rounded-square tile with the mark, and `tutorialize` + small `fa` under it. Transparent outside the tile. |
| `mark.png` | 1024×1024 | The same tile with the mark only, no text. Used wherever the icon is small (browser tab, taskbar). |
| `wordmark.png` | about 1600×400 | Horizontal lockup for a page header: the small tile on the left, `tutorialize` in navy beside it, small `fa` after it. Transparent background. |
| `wordmark-dark.png` | same | The same for a dark background: word white, `fa` `#33c6f4`. |
| `tray-idle.png` | 256×256 | The system tray icon: the mark simplified to be read at **16×16 and 32×32** pixels on both a light and a dark Windows taskbar. A filled tile, bold shapes, no thin lines, at most three white elements. No text. |
| `tray-recording.png` | 256×256 | `tray-idle` plus a red recording dot in the bottom-right corner. |
| `tray-paused.png` | 256×256 | `tray-idle` plus an amber pause badge in the bottom-right corner. |
| `logo.svg`, `mark.svg` | vector | If the tool can produce vectors, the same as above as SVG. |

The three tray icons are identical except for the badge. Each badge must read at 16×16: a circle about 45 % of the icon's width, a thin dark navy ring around it, and for pause two thick white bars with a clear gap.

## Checks before it is done
1. Shrink `tray-idle`, `tray-recording` and `tray-paused` to 16×16 and 32×32 and put them on `#f3f3f3` and `#202020`. The mark is still recognisable, and the red dot and the pause bars are told apart at 16×16.
2. Shrink `logo.png` to 128×128: `tutorialize` is still readable.
3. The word is spelled exactly `tutorialize`; letters are not warped (generated lettering often is; set the text in the typeface instead).

## Avoid
- A microphone with a long horizontal arm: it read as a judge's gavel (first attempt).
- Anything that reads as a hammer, gavel, flag or a plain video player.
- Letters drawn by an image model; digits or words inside the mark.
- Thin outlines or small details that vanish at 16 px.

## Earlier attempts (attach these as references)
- `preview.png` (first attempt): a microphone turning into transcript lines. Rejected: it looks like a gavel, and the pause badge is unreadable at 16 px.
- `v2/preview.png` (second attempt): a window with a gold play triangle and two lesson lines. Clear story and clean at small sizes, but generic: it reads like any video player icon. The pause badge is still a small amber square at 16 px.
- `v3/preview.png` (third attempt): v2 with the name set in Plus Jakarta Sans. The wordmark works; on the tile `fa` floats alone in the bottom-right corner, detached from the word.
- What to keep from these: the colours, the typeface, the wordmark's layout. What to improve: a more distinctive mark that still shows "screen recording becomes a lesson".
