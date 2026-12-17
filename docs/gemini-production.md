# Gemini artwork in the production pipeline

The [production planner](../scripts/production_plan.py) assigns the work. It does not start agents. The renderer, thumbnail command and Studio ingest execute the file operations below. Production management is the Executive Producer's responsibility. Content creation is divided across the story, creative, editing, narration and design roles in the [role table](production-team.md).

```mermaid
flowchart TD
 P[Executive Producer · production management] --> R[Footage Analyst · Investigative Journalist · Competitor Researcher]
 R --> H[Privacy Investigator · early holds]
 H --> D[Story Director · evidence and story]
 D --> C[Creative Director · storyboard decision]
 D --> T[Thumbnail Designer · concepts]
 D --> N[Narration Director · Retention Critic · privacy plan]
 T --> C
 N --> C
 C --> E[Documentary Editor or Shorts Specialist and Shorts Editor]
 E --> S[Sound Designer · Subtitle Editor · Privacy Investigator]
 S --> V[Executive Producer · render and create artwork draft]
 V --> Q[Technical QA Engineer]
 V --> K[Retention Critic · playback]
 Q --> F[Privacy Investigator · review brief and interaction frames]
 F --> G[Thumbnail Designer · Gemini web in saved case chat]
 G --> QC[Photographic review and retry]
 QC --> L[Rank 6–9 to 3 documentary options or 3–4 to 2 per Short]
 A -. Studio choices inform future rankings .-> L
 L --> A[Automatic Studio gallery binding to the exact video]
 A --> B[Executive Producer · Studio preview and coordinator review]
 K --> B
 B --> I[Stage 4.5 · independent privacy passes or eligible explicit human override]
 I --> J[Legal Risk Analyst]
 J --> W[Independent Investigator · fact review]
 W --> Y[Senior Editorial Reviewer]
 Y --> Z[Studio · human sign-off]
 Z --> X[Executive Producer · local delivery]
 X --> U[Playbook Curator]
 X -. Separate authorized performance review .-> M[Performance Analyst · YouTube Growth Analyst · Audience Researcher · Packaging Strategist]
 M --> U
```

## Local operation

1. Render an MP4 under `deliverables/<case folder>/Long-form/` or `Shorts/`. Rendering creates a sibling `<video stem>.thumbnails.json` draft with the video hash. For an existing export the thumbnail command creates the same draft. Nothing is sent at this step.
2. The production team chooses a few elapsed edit times showing people and their interaction. Run `python scripts/thumbnails.py "path/to/edited.mp4" --extract 12.5 18 32` for local review. The times are examples. Check the exact exported frames, preserve masks, remove private overlays and sensitive details, and honor holds. If an image changes, update its SHA-256. Fill each local `source` with camera and source elapsed time. Use `shows` for a short non-identifying description of that frame. Distinguish separate moments.
3. Fill `brief` with verified case context and `concepts` with 6–9 documentary or 3–4 Short entries. Each needs a distinct scene and 2–5 word headline, 3–5 one-based indices into the reference list, and descriptive tags. For example, use `{"headline":"AT THE DOOR","scene":"Side view of the verified doorway exchange","refs":[1,2,3],"tags":["interaction","wide"]}` only when supported. Choose tags from `action, interaction, movement, setting, direct, curiosity, expression, reaction, dialogue, location, detail, wide, closeup`. The assigned reviewer sets `approved_for_gemini` true only after checking the exact brief, concepts and frames for permitted external use. This is separate from human release approval. Keep originals, reports, transcripts, local paths and identifiers private.
4. Normal `studio_server.py ingest` processes a ready plan automatically, including on unchanged ingest. The planner also calls `python scripts/thumbnails.py "path/to/edited.mp4"` after review. Both use the same implementation. A pending draft stays local. Run from the private workspace with Python 3.12+, Pillow, FFmpeg for extraction, Chrome DevTools CLI in auto-connect mode, and the approved signed-in Chrome profile. The browser saves the new generated image response locally.
5. The first concept opens a fresh saved chat. The private case link is reused across formats. Only the reviewed brief, frame descriptions, directions and neutral image copies go to Gemini. Similar clothing and builds are permitted. Check for close likenesses, invented actions, headline accuracy and phone legibility. A separate Gemini text review checks each image with its references. Any flagged issue or score below 75 triggers another attempt, up to three attempts per concept. Missing finalists keep the new batch pending. The running command can wait through three known quota resets of up to 26 hours each. After a restart or an unknown reset, rerun the same command to reuse saved work. Legacy lists of plain prompts require fresh concept review.
6. Rank passing candidates by review score plus up to three points from local tags and current explicit Studio choices. Changing or clearing a pick changes the signal for future plans. These choices do not measure audience performance. Finished batches appear under the video's `Gemini` directory and in the exact Studio gallery on refresh. A batch generated before Studio ingest waits for a matching video path and hash. Preserve the source-frame mobile picker. The gallery is a private review queue. It does not replace a selected companion, clear a hold, grant approval or publish. Review updated artwork under Stage 4.5 and all later gates.

The former [creator and skills](../archive/thumbnail-creator-pre-gemini/README.md) are archived. No automatic switch to the old creator occurs.
