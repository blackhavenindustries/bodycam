# Explicit production plans

These commands require case-specific plans. They do not supply incident facts, source timestamps, narration or privacy decisions. Run from an isolated case project root with the selected incident footage at `source/original.webm`. Open both formats on moving bodycam footage. Append the 12-second disclaimer as the documentary’s only slide. Shorts omit it. Source offsets, muted spans and text need source review.

Build the base timeline with `python scripts/build-timeline.py plan.json --output-dir editorial`. Example `plan.json`:

```json
{"chapters":[{"title":"Opening","shots":[
  {"start":10,"duration":30,"mute":[[5,7]],"label":"Camera A"},
  {"start":60,"duration":4,"label":"Camera A","title":"20 seconds later","audio":"editorial/narration/01.wav"},
  {"card_image":"templates/disclaimer.png","duration":12}
]}]}
```

Mute intervals are shot-relative seconds. Match the narrated footage duration to the voiceover so the original audio resumes as soon as the voiceover ends. Pick a span clear of meaningful exchanges. It writes `documentary.json`, `cutlist.csv` and `chapters.txt` in the output directory. All output paths are explicit or contained in the requested output directory; retain and review the plan with the case.

Build a footage-led revision with `python scripts/build-v2.py editorial/documentary.json editorial/cutlist.csv revision.json --output-dir editorial`. Example:

```json
{"skip":[],"mute_margin":0.35,"narrated":{"1":{"start":60,"label":"Camera A","duration":3.64,"audio_rate":1.1}}}
```

`narrated` keys are zero-based original shot indices; each object overrides shot fields and must resolve to a source `start` and narration `audio`. Set the duration to the measured voiceover length at the chosen rate. The builder adds a margin when duration is omitted. Original audio is replaced by narration for those shots. This revision tool cuts other source shots around mute intervals plus the chosen margin. Use it only where those cuts preserve the exchange and context. When the picture or surrounding exchange needs to remain intact, use the timeline’s narrow privacy mute and verify its boundaries. After retiming, inspect edit and source boundaries, verify caption, chapter, overlay and voiceover timing, and run the protected-audio check. Review redactions in the affected exports.

Use `python scripts/thumbnails.py thumbnails.json` or `python scripts/thumbnail-samples.py thumbnails.json --output-dir deliverables/thumbnails/samples` with an explicit JSON array:

```json
[{"time":42.5,"title":"FIRST LINE\nSECOND LINE","tag":"CAMERA A","filename":"concept.jpg"}]
```

Times are source elapsed seconds, not camera-clock or edit times. Inspect all stills for privacy and context.
