# Shorts cover style

Scout source-led frames that make each story beat immediately understandable. Use the [thumbnail skill](../.agents/skills/bodycam-thumbnail/SKILL.md) to prepare two distinct 9:16 Gemini cover options by default per viable Short. Use the saved Gemini conversation for this case only. If the Short is the first artwork request for the case, start a fresh saved chat with the verified case brief and reviewed frames showing the participants and their interaction. Add relevant frames for each distinct story beat when permitted. Keep the source-frame companion and mobile picker instructions below. Carry visual variety across a series where the actual camera footage supports it. Preserve real lighting, people, actions and privacy treatments in source-frame covers. Keep headline and part-label colors consistent.

| Color direction | Composition cue |
|---|---|
| Cool silver and blue-black | Include the setting or object that establishes the scene. |
| Electric blue and cyan | Keep the subject’s expression readable beneath the headline. |
| Cyan foreground against deep blue-violet | Keep a meaningful gesture and the relevant participant visible. |
| Red light against dark burgundy and a pale accent | Favor a clear profile or action in context. |
| Violet light with a green foreground | Show enough of the body and setting to make the action legible. |
| Magenta and deep plum | Preserve a wider scene when needed to support the attributed headline. |

## Build and verify

1. Scout the final MP4 at normal speed. Step through nearby frames around a gesture or reaction and pick a representative moment that reads at phone size. Preserve the actual camera moment and existing privacy treatments.
2. Export a 1080 × 1920 JPEG. Use bold condensed uppercase type such as Impact. Use white `#FFFFFF` with warm cream `#FFDC99` emphasis, an amber `#E0AE58` part label with `#101215` lettering, and a near-black `#070A0F` fade where needed. Place the headline in open space. Keep faces, hands, feet and objects that explain the action visible. Preserve necessary attribution.
3. Check the full 9:16 image and a centered 3:4 preview at phone size. For a 1080 × 1920 cover the centered preview spans y=240–1680. Reposition the frame or headline if the crop clips a key gesture, face or text. Review covers together for color continuity and episode order.
4. Save the elapsed timestamp and zero-based frame index from each final MP4 alongside its cover in `frames.csv`, with columns `part,time,frame,headline,filename`. Use the same moment in mobile frame pickers. The designed JPEG can include repositioned text and framing that the picker does not reproduce. Recheck timestamps after any recut or hook-length change.
