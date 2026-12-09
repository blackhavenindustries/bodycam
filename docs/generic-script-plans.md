# Explicit production plans

These commands require case-specific plans. They do not supply incident facts, source timestamps, narration or privacy decisions. Run from an isolated case project root with the selected incident footage at `source/original.webm`. For a long-form documentary, include the standard opening notice as the first shot. Open a Short on its strongest suitable moving bodycam moment. Source offsets, muted spans and text need source review.

Build the base timeline with `python scripts/build-timeline.py plan.json --output-dir editorial`. Example `plan.json`:

```json
{"chapters":[{"title":"Opening","shots":[
  {"card_image":"templates/disclaimer.png","duration":12},
  {"start":10,"duration":30,"mute":[[5,7]],"label":"Camera A"},
  {"label":"Context","title":"Reported event","body":"Attributed claim","audio":"editorial/narration/01.wav"}
]}]}
```

Mute intervals are shot-relative seconds. If duration is omitted for a narrated card, the builder uses the WAV duration plus a margin. It writes `documentary.json`, `cutlist.csv` and `chapters.txt` in the output directory. All output paths are explicit or contained in the requested output directory; retain and review the plan with the case.

Build a footage-led revision with `python scripts/build-v2.py editorial/documentary.json editorial/cutlist.csv revision.json --output-dir editorial`. Example:

```json
{"skip":[],"mute_margin":0.35,"narrated":{"2":{"start":60,"label":"Camera A","title":"Reported event","audio_rate":1.1}}}
```

`narrated` keys are zero-based original shot indices; each object overrides shot fields and must resolve to a source `start` and narration `audio`. Unless explicitly given, its duration is calculated from the WAV and audio rate. Original audio is replaced by narration for those shots. Other source shots with mute intervals are cut around those intervals plus the chosen margin. Inspect edit and source boundaries and run the protected-audio check; these tools do not approve redactions.

Use `python scripts/thumbnails.py thumbnails.json` or `python scripts/thumbnail-samples.py thumbnails.json --output-dir deliverables/thumbnails/samples` with an explicit JSON array:

```json
[{"time":42.5,"title":"FIRST LINE\nSECOND LINE","tag":"CAMERA A","filename":"concept.jpg"}]
```

Times are source elapsed seconds, not camera-clock or edit times. Inspect all stills for privacy and context. The renderer's optional `law` layout requires `layout_data: {"items": [["heading", "detail"], ["heading", "detail"]]}`; `results` requires `layout_data: {"values": [[0.1, "#859cb5"], [0.3, "#ffd083"]], "maximum": 0.5}`. These are generic graphical data fields, not verified legal text or results.
