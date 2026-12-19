# CoRL 2026 recording and transcript tools

Build a private, searchable local archive from published recordings and existing captions. The repository contains code, public source identifiers, coverage notes, provisional chapter labels and one Chinese editorial selection. Recordings, captions, transcripts, frames, logs, web snapshots and rendered pages stay outside the checkout.

## Coverage checked 19 December 2026

The [main program](https://www.corl.org/program) links [Day 1](https://youtu.be/F_4AAOQsWlA), [Day 2](https://youtu.be/uPXoJm-L3YY), [Day 3 morning](https://youtu.be/bYUBR0OcK_c) and [Day 3 afternoon](https://youtu.be/vzyHMAlvglU). The local run saved all four, plus separate uploads of [Wolfram Burgard](https://youtu.be/sihErH6l3VM) and [Shape Your Body](https://youtu.be/WTHMxK5ooPA). These overlap M034 and M080 respectively.

The [official workshop roster](https://www.corl.org/program/workshops) has 16 morning and 16 afternoon entries. Local identifiers in [workshops.json](workshops.json) are stable internal labels, so the missing number 17 does not indicate an omitted session. [Coverage notes](coverage.json) and [source IDs](streams.json) document the search. Complete describes a posted recording. It cannot establish that every minute of the event was recorded.

|Workshop status|Count|Evidence and limitations|
|---|---:|---|
|Complete|1|[BiDexTool](https://youtu.be/HNI-dcrl54I) from opening through awards. Seven caption intervals warrant review.|
|Partial|9|[Physics and world models](https://youtu.be/NmQMyXGsObc), [five world-model uploads](https://www.youtube.com/@DoRobotsNeedWorldModels/videos), [edited BEHAVIOR-related highlights](https://youtu.be/ekDnLiQ74mw), [Pretrain to Adapt](https://youtu.be/bpeIJLE3rsw), [surgical panel audio](https://kiranbuilds.substack.com/p/path-to-surgical-autonomy-tutorial), [RoboLetics oral](https://youtu.be/QJYpzKsrG0I), [two WEBP talks](https://beneath-the-policy.github.io/), [eight loco-manipulation talks](https://contact-rich-loco-manipulation.github.io/) and [two overlapping Agentic Robotics uploads](https://agentic-robotics-workshop.github.io/).|
|Recording unavailable locally|1|[Grounded 4D](https://arlo0o.github.io/Grounded-Driving-World-Models_Workshop/) links a [Tencent player](https://meeting.tencent.com/crm/2O7akLqkbc). Saving required sign-in. Public 逐字稿 text was preserved separately.|
|Not found|21|Limited organizer-page and selected recording searches. Private, later, dynamically linked or unlisted uploads may exist. [Beyond Binary](https://robofinemani2026.github.io/) lists 8:30 AM and virtual Zoom while CoRL lists afternoon in Hilton Room 410. Unresolved.|

The archive contains 28 MP4s and one panel-only MP3. The [tutorial organizers](https://corl2026-surgical-autonomy.github.io/) identify the podcast as their closing panel. Its 523 VTT segments match the timestamped JSON within 1 ms. The MP3 passed a full audio decode. Tencent has 528 speaker turns in English and Chinese from 00:40 through a final start at 03:59:15 in a 04:00:09 player. Turn times do not specify end times.

There are 90 saved VTT files, including 8 organizer copies and alternate languages. Overlapping tracks are counted separately. One extra automatic en-US track for Chelsea Finn returned empty. Published en-US and automatic en-orig succeeded. The [WEBP stream listing](https://youtu.be/htuUrt5wrpw) remained upcoming. [Georgia Chalvatzaki](https://youtu.be/YuIOn_R-m1Y) loses audio around 21:08 and [Yunzhu Li](https://youtu.be/yi_mbynwrXY) has about 5:57 of initial silence. Pretrain to Adapt has long gaps with audio signal. Check the gap report before quoting. No local ASR, translation or missing-word reconstruction was performed.

## Setup and use

Tested on macOS with Python 3.12.9, Beautiful Soup 4.14.3 (beautifulsoup4), NumPy 2.4.4 and OpenCV 4.13.0 (cv2), plus installed yt-dlp, Deno, curl and FFmpeg/ffprobe 9.0.2. Python 3.11+ is needed for hashlib.file_digest. Node is used for an optional offline search regression test. No package manager, API key, model or installation step runs in this workflow. Use only sources you may access and retain.

Run from the archive parent containing the checkout. Keep this environment for each command.

```sh
cd "$HOME/Documents/Skydive/CoRL 2026"
mkdir -p Logs
export TMPDIR="$PWD/Logs" XDG_CACHE_HOME="$PWD/Logs/cache" DENO_DIR="$PWD/Logs/deno"
export PYTHONDONTWRITEBYTECODE=1
python3 -B -c 'import bs4, numpy, cv2'
command -v curl yt-dlp deno ffmpeg ffprobe
```

### Collect existing sources

```sh
python3 -B CoRL-2026/fetch.py --output . day1 day2 day3a day3b
python3 -B CoRL-2026/fetch.py --output .
python3 -B CoRL-2026/captions.py --output .
python3 -B CoRL-2026/extras.py .
```

Omitting keys requests the known YouTube list. Downloads skip existing final files. yt-dlp may resume partial downloads. Known failures can return nonzero after the batch. Inspect Logs and Metadata, then continue the independent steps. Use individual keys to retry. Never infer completion from a filename. Caption collection keeps published and original automatic VTT tracks, excluding live chat, duplicate language aliases where an original is offered and on-demand translations. The extra source collector reads public Substack episode metadata and organizer VTTs. Temporary media URLs expire. The public episode page is the durable reference.

For a manual YouTube fallback keep the original panel text under Captions with the filename `Day 3 - Hilton - Morning - YouTube transcript (raw).txt`. The panel parser handles this export layout, including accessibility timestamps. For Tencent use the existing raw export in Captions. Optional `python3 -B CoRL-2026/import_panel.py .` prints a randomized one-use local form URL. Paste already accessible turns as speaker, timestamp and text on three lines separated from the next turn by a blank line. The form binds to loopback, expires on inactivity and refuses to overwrite the original. It does not download video.

### Verify and build the local archive

```sh
python3 -B CoRL-2026/verify.py .
python3 -B CoRL-2026/program.py .
python3 -B CoRL-2026/previews.py .
python3 -B CoRL-2026/inventory.py .
python3 -B CoRL-2026/index.py .
```

The full build targets this curated snapshot. It expects the listed metadata, accessible media, captions and the manual Tencent import. For a smaller collection run `normalize.py .` or `verify.py .` independently. Program pages are fetched once into Logs and reused. Review site changes before rebuilding. Keep raw inputs immutable. Derived reports and per-segment text regenerate in place.

- Open **Index.html** in a browser to search titles, speaker leads, tags and cue text. Use the recording selector for overlapping versions. Play locally uses media fragments where supported. The source link cues YouTube. Other players use their own controls. Talks contains named, timestamped slices and Transcripts contains complete normalized tracks. The local HTML files contain source content and should remain private.
- Browser privacy controls can block a local link with ERR_ACCESS_DENIED. No permission change is needed. Open the file in Finder Quick Look, expand a cue list in Index.html or expand the embedded Grounded 4D transcript in Inventory.html. The latter uses the same normalized text including speaker labels. A denied file link and a remote video sign-in requirement are separate issues.
- **Inventory.html**, **Inventory.csv** and **Recordings.csv** connect the official roster to recording URLs, local paths and status. **Talk index.csv** records original lead ranges, adjusted boundaries, first and last cues, title terms in the opening minute, review flags and preview paths.
- **Media audit.json** stores SHA-256, size, stream details and duration. Verification requires audio and video duration within five seconds of platform metadata and decodes samples at the beginning, middle and end. This is a spot check. Successful results are cached by size and modification time. **Surgical audit.json**, **Tencent audit.json** and **Panel comparison.json** cover other inputs. All 596 Hilton panel starts match the source VTT to the second. The 11,064 panel words match after ignoring 16 speaker chevrons.
- **Caption audit.json** and **Caption coverage.csv** preserve parse counts, timing bounds and source type. Rolling automatic captions lose only matching consecutive displayed lines. Repeated ordinary cues stay intact. Out-of-order cues are counted before sorting. **Gaps.csv** flags intervals of at least 30 seconds without fresh cues including the start and end, limiting display credit to ten seconds. English audio peaks exclude two seconds on either edge. Silence, music, demos and missing speech require separate review. A cue can extend slightly past a rounded platform duration.

### Timing and topic interpretation

[Renato Salas’s AI-assisted compilation](https://www.renatosalas.com/work-corl2026.html) supplied provisional titles, speaker leads and windows. The 115 main intervals include chairs, sponsors, a performance and awards. The run matched 92 distinct [official papers](https://www.corl.org/program/accepted-papers) within sessions by normalized title similarity of at least 0.78, plus [keynotes](https://www.corl.org/program/keynotes), [early career](https://www.corl.org/program/early-career-keynotes), [sponsors](https://www.corl.org/program/diamond-sponsor-talks) and [panel](https://www.corl.org/program/special-panel) information. Matching a paper does not verify a presenter. The [unmatched S6 paper](https://openreview.net/forum?id=CSYA6oHdlE) may explain the [unnamed absence at 35:39](https://youtu.be/bYUBR0OcK_c?t=2139). No transcript was assigned on this inference.

Each segment uses cue starts in a half-open interval. Full tracks preserve introductions, interstitial material and cues outside these ranges. M002 starts at [51:36](https://youtu.be/F_4AAOQsWlA?t=3096) after the chair’s lineup, retaining the original 50:30 lead in the CSV. Manual corrections live in index.py. Speaker labels and boundaries remain estimates. [segments.json](segments.json) contains workshop chapter leads by source clock. Selected individual talks use the upload title. The 187 segments include breaks, overlapping versions and six podcast chapters. Keyword rules score title and transcript evidence for up to four topic labels. Review the text before relying on a label.

### Dissect one talk by meaning

**M080** is the worked pilot. Open **M080 · semantic sections** at the top of Index.html or expand its outline in the Day 2 entry. The local reader is `Sections/M080/Sections.html`. Only this Day 2 segment has an editorial outline in this snapshot. Search tags elsewhere are keyword matches and event labels. A separate upload remains on its own clock.

The pilot covers all 77 source cues in eight sections, from the hardware design question through the use of gradients for diagnosis. It shows 12 supporting excerpts and 10 review notes. For example, compare the [Day 2 cue at 06:53:14.478](https://www.youtube.com/watch?v=uPXoJm-L3YY&t=24794s) with the [separate upload at 00:00:54.400](https://www.youtube.com/watch?v=WTHMxK5ooPA&t=54s) before resolving the training acronym. The [comparison slide at 06:54:19.767](https://www.youtube.com/watch?v=uPXoJm-L3YY&t=24859s) qualifies the spoken return claim. The raw words remain intact.

#### Prepare a local worksheet

From the archive directory, pick one ID in Talk index.csv. The following example starts a **new** outline for M002. For an existing outline such as M080, go straight to editing or checking. Preparation creates a fresh directory and refuses to replace existing work.

```sh
python3 -B CoRL-2026/sections.py . prepare M002
```

The command compares the recording manifest, original track, normalized transcript and indexed talk slice, then writes numbered `Sections/M002/Cues.txt` and an empty `plan.json` template. The numbers are local to this segment. The clock remains relative to the original recording. For a standalone UTF-8 file with one `[HH:MM:SS.mmm] text` cue per line, use a fresh ID and an archive-relative path, for example `python3 -B CoRL-2026/sections.py . prepare notes01 --input "Transcripts/my notes.txt"`. Standalone files need no CSV or video. Their final end is unknown and they stay separate from the conference index.

#### Editorial pass

1. Read every cue, including the opening, handoffs, demonstrations and closing. Check adjacent source material when the indexed boundaries look suspect. Identify the question the speaker is answering, the proposed mechanism, the evidence for it and the scope of each claim. Follow the speaker’s actual argument. A panel may instead need sections by question and disagreement.
2. Edit only `plan.json`. Leave `source` intact. Set `attribution` to the authoring method and actual review status. Add a section where the purpose or argument changes. A keyword, new slide or elapsed interval alone is insufficient. Choose a specific heading and a short interpretation, including who claims what and under which conditions. Mark setup, pauses and missing content honestly.
3. Select the smallest consecutive cue ranges that support each interpretation. If two parts of an argument are separated, use two ranges. Never supply reconstructed quotes. For mixed cues keep the entire cue on one side and flag the transition. Record conflicting names, numbers, claims and uncertain scope at the relevant cue. Separate source disagreements from editorial inference.
4. Listen or inspect the linked frames before resolving a flag. A human or a locally available model can propose a draft. Human review is still needed for technical accuracy, implied causality, comparisons, ASR errors, attribution, exact spoken transitions and unsupported conclusions. No model runs in these commands. Do not send the local material to an external service.

One **illustrative** section object for a synthetic worksheet looks like this. Replace it with your own evidence and interpretation.

```json
{
  "first": 1,
  "role": "Question",
  "heading": "What changes between the two trials?",
  "interpretation": "The presenter asks whether the change in setup affects the comparison.",
  "evidence": [[1, 3], [5, 6]],
  "flags": [{"cue": 5, "note": "Check the condition name against the audio."}]
}
```

Use one-based, inclusive cue pairs in order. Use `[]` for no manual flags. An optional `other` field in a flag takes an indexed talk ID and local cue number, for example `["DAY2-SHAPE-01", 24]`. An optional `frame` takes the JPEG basename of an existing review sample in this section of the same recording. Review frames in an outline are evidence for specific notes. Article selections remain separate.

#### Validate, render and link

```sh
python3 -B CoRL-2026/sections.py . build M002
python3 -B CoRL-2026/sections.py . check M002
python3 -B CoRL-2026/index.py .
```

- The first section starts at cue 1. Each following start implicitly closes the previous section. Tied timestamps stay together. The final indexed bound is the existing talk cutoff. Consecutive starts at least 30 seconds apart trigger a review note. Silence and omitted speech require interpretation.
- The renderer derives times and excerpts from the source and joins cue lines with single spaces. It rejects missing evidence, unsorted or out-of-range references, and changed source metadata or hashes. `Sections.json` retains the full cue list, source line numbers, timestamps, hashes, evidence and notes. `Sections.html` embeds the cues and cited review frames. YouTube links use the preceding whole second. Local media fragments use milliseconds. Player support varies.
- `check` recomputes both exports in memory and detects edits or stale output. Run `python3 -B CoRL-2026/sections.py . check M080` for the existing pilot. If the input changes, preserve the previous directory and reassess every reference against a fresh worksheet. Never paste a new hash over an old plan just to bypass the warning.
- Rebuild the index after each accepted edit. Indexed outlines add direct links, searchable headings, interpretations and CSV fields `section_file` and `section_count`. The checks verify provenance and structure. They cannot establish that a paraphrase is entailed by a quote, that a result is true or that an operator actually performed a review.

All worksheets, editorial plans, excerpts and exports stay under the local archive’s `Sections/`. A code-only checkout does not include the private pilot inputs or outputs. The local pilot tests also seek to each section start and cutoff, compare cited frames against decoded video and check time links without contacting YouTube.

### Select stable figures and render a local article

```sh
# First pass only, after previews and verification
python3 -B CoRL-2026/figures.py . day2 M080 24744 24926 --left .32
# Inspect Figures/M080/contact.jpg, review.json and full-size candidates
python3 -B CoRL-2026/figures.py . day2 M080 24744 24926 --left .32 --select CoRL-2026/M080.json
python3 -B CoRL-2026/index.py .
```

The first pass refuses to replace an approved set. For another segment use its source key, a fresh code, seconds on the recording clock and a crop chosen for the layout. This example uses the English en-orig track and removes the left 32% of the frame. The numbered Previews are only boundary checks. Two holding-screen references come from M002 and M004. Three samples 0.75 seconds apart test stability. Low contrast, blur, known logos, motion, rapid changes and similarity to earlier retained frames trigger flags. Static speakers can pass and animated figures can fail. Inspect candidates and nearby cues manually. Missing visuals and caption gaps remain explicit.

In the real [M080](https://youtu.be/uPXoJm-L3YY?t=24744) sample, 236 windows yielded 16 candidates and four editorial selections. Copy the structure of [M080.json](M080.json) for another approved selection. The export includes source and time links, selected image hashes and English caption context. Chinese summary and figure descriptions are editorial. Article.md uses sibling JPEGs. **Article.html** embeds them for offline browsers and Finder Quick Look.

### Method and sources

The prior Agent-driven Sim2Real provenance notes informed the separation of original observations, checksums and derived material. The [WeChat example](https://mp.weixin.qq.com/s/cc6OYHSUtCI7qPZI46cBgA) was inaccessible here. The supplied description identifies a citation, figure, Chinese summary and gallery links. Secondary [Agientry adaptation](https://agientry.com/zh/articles/egocentric-video-to-robot-action-supervision) and [ROBOIND republication](https://www.roboind.com/news/show-htm-i-910229403-d47187a865efb0d03b710c36/) provide additional examples of Chinese editorial text, figures and attribution. These observations do not establish Human Five’s production tools.

[Whisper](https://github.com/openai/whisper) supports multilingual transcription, but would require software and model weights and could misrecognize names. Any future ASR belongs in a separate generated layer. [PySceneDetect detectors](https://www.scenedetect.com/docs/latest/api/detectors.html) could propose cuts from image differences or adaptive thresholds. Cuts can be camera switches and slides may advance without a large cut. Neither dependency was installed or used. The implemented workflow uses existing timed tracks and reviewed OpenCV samples.

### Tests

```sh
(cd CoRL-2026 && python3 -B -m unittest -v)
(cd CoRL-2026 && CORL_ARCHIVE="$PWD/.." python3 -B -m unittest -v)
```

The first run covers deterministic parsing and selection without media. The second also checks the full local snapshot, hashes, boundaries, every local link, embedded JPEGs and offline search. No test fetches a recording. The archive and generated files must stay outside Git.
