# Shorts cover style

Use this six-cover set as the approved color and composition reference for Donut Dispatch Shorts. The six looks come from the camera lighting in the selected frames. Carry their visual variety across a series by scouting for comparable frames where the footage supports them. Keep the shared headline and part-label colors consistent.

The local production workspace keeps the approved contact sheet at `docs/assets/shorts-six-cover-reference.jpg`. Use the six references below when working from the reusable Git snapshot.

| Reference | Approved color look | Moment that makes the cover readable |
|---|---|---|
| 1 · Whose Jeep? | Cool silver and blue-black | Window and occupants establish the vehicle. |
| 2 · The officer’s question | Electric blue and cyan | The face stays visible below the headline. |
| 3 · Get a ride | Cyan foreground against deep blue-violet | The officer’s pointing hand and the passenger are visible together. |
| 4 · Same Jeep. New driver. | Red light against dark burgundy and a white door | The seated driver’s profile distinguishes the later stop. |
| 5 · The exercise | Violet light with a green roadside foreground | The standing subject and feet make the action recognizable. |
| 6 · The later arrest | Magenta and deep plum | The officer and wider scene support the report-attributed headline. |

## Build and verify

1. Scout the **final voiced MP4** at normal speed. Around a gesture or reaction, step through adjacent frames and pick the one that reads at phone size. Preserve the actual camera moment and existing privacy treatments.
2. Export a 1080 × 1920 JPEG. Use bold condensed uppercase type such as Impact. The reference uses white `#FFFFFF` with warm cream `#FFDC99` emphasis, an amber `#E0AE58` part label with `#101215` lettering, and a near-black `#070A0F` fade where needed. Place the headline in open space. Keep hands, faces, feet and objects that explain the action visible. Preserve necessary attribution.
3. Check the full 9:16 image and a centered 3:4 preview at phone size. For a 1080 × 1920 cover the centered preview spans y=240–1680. Reposition the frame or headline if the crop clips the key gesture, face, or text. Check the six covers together for color continuity and episode order.
4. Save the exact elapsed timestamp **and zero-based frame index** from the final MP4 alongside each cover in `frames.csv` with columns `part,time,frame,headline,filename`. Use the same moment in mobile frame pickers. The designed JPEG can include repositioned text and framing that the picker does not reproduce. Recheck timestamps after any recut or hook-length change.

For a finished series, deliver the local cover gallery together with the downloadable JPEGs and their frame-picker times.
