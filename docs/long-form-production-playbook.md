# Long-form production playbook

Start with the [editing playbook](editing-playbook.md#start-here) for current decisions on alternate views, accelerated sound, visible captions, privacy and Studio review. Earlier cut notes are historical.

Use [Bodycam adaptive routing](adaptive-routing.md) for long-form and Shorts production, including reviewer independence and revision checks.

This is a reusable retrospective and working guide for a footage-led documentary. Work locally, render only and never upload. Use only `source/original.webm` for incident footage. Keep case facts, personal information and private review records in the case files. The authoritative workflow and review templates are in [production-workflow.md](production-workflow.md).

## Start with the evidence and the audience promise

- Record the original's provenance, hash, technical properties, rights and restrictions. Public availability is not permission to reuse. Listen to likely anchor scenes before deciding the footage can support the story; a level scan cannot establish intelligibility.
- At triage and again at footage intake, compare relevant public uploads with similar videos on their own channels at comparable ages. Record URLs, upload and observation dates, views, views per day, runtime, title, thumbnail, story beats and earlier coverage; group duplicates by incident. Treat these as interest signals, not forecasts. Record the query, region, date and observations for YouTube Search and Google Trends, and document a pursue/hold/pass decision and a differentiated angle. Use authorized account data only when available, and do not upload or change account data.
- Build a scene inventory with source time and a claim ledger with precise sources. Separate observation, allegation, charge and verified disposition; leave unknown facts unknown. Link narration, graphics, captions, title, description and thumbnail claims to evidence. Choose the opening and packaging promise only when the footage and evidence support them.

## Shape the edit

Choose the strongest understandable original exchange for the opening hook before narration. A sudden change in vocal energy can locate candidates. Listen to the surrounding exchange to verify who spoke, what prompted it and whether the excerpt fairly represents it. Place any needed case-specific advance warning over suitable moving footage before the sensitive material. Choose an opening that gives viewers time to read it. Return to the chronology after the hook. Give exchanges room to play. Bridge or clarify with concise narration over relevant moving footage. Mute original audio only during the voiceover treatment and choose a span clear of meaningful exchanges. Label consequential time gaps with concise factual overlays. Mark an opening excerpt and any repetition clearly. Log source ranges, editorial positions, omitted context and footage overlap. Measure unique footage and edited runtime separately. Aim for at least 12 minutes when substantive material supports it. Record why a shorter cut fits the case and avoid padding.

For branding, `templates/logo-watermark.png` is available as a candidate; verify the approved logo and treatment for the current edit before reuse. Do not assume it is identical to a watermark used in an earlier production. Build an editable cut list and keep original audio synchronized. Preserve meaningful exchanges with synchronized original audio while the transcript is pending. Queue any unresolved words or speaker attribution. Review transitions for abrupt sound changes, dropped context and accidental discontinuities. Compare narration voices or pacing on identical copy and audition the result; an automatic alignment score does not establish a correct pronunciation or quotation. Use graphics for verified context, not unsupported conclusions.

## Privacy, audio and captions

Review the entire picture and soundtrack for private details, bystanders, documents, plates, identifiers, medical information and sensitive radio or speech. Record visual and audio treatments separately, with a stable ID, reason, source interval, each affected edit interval, treatment and status. Review masks in motion and at their boundaries; automated detection provides candidates, not clearance. Before each render or re-render run `scripts/check-protected-audio.py` against the approved mute table and every affected timeline. Listen to the encoded result and both edges of each mute, including repeated footage, and check captions independently for leakage. An unresolved concern remains open.

Treat automatic transcripts as drafts. Listen against the source, preserve uncertainty as unclear where words cannot be verified, and do not invent speaker attribution. Map source and narration captions to the final edit including notice, trims, repetitions and speed changes. Check cue order, bounds, sync, readability, speaker context and agreement between sidecar and burned text. Use `[Unclear]` for speech that cannot be verified and `[Audio redacted]` when labeling intentional privacy redactions. Keep protected speech out of caption text. Timing validation alone does not prove transcription accuracy.

## Reusable prompt and chime

The reusable asset [like-and-subscribe.mov](../templates/cues/like-and-subscribe.mov) contains the transparent animation **and its synced alert audio**. The documented 720p design is 244 × 53 pixels, inset 30 pixels from the top and left, fading in over 0.3 seconds and out from 2.5 to 2.9 seconds. Its alert already carries the established mix level; do not add a second chime. Pick editorial placements appropriate to the current story, avoiding important dialogue and sensitive moments; example timestamps are not a mandated schedule. Listen to the final mix for intelligibility, clipping and unwanted overlap.

`scripts/add-subscribe-cue.py` places the asset at one or more `--at` times, scales it proportionally to the picture, delays each embedded audio cue to the same start and mixes the first audio stream at unity with normalization disabled. It creates a new output, retains additional audio streams, subtitles and metadata where supported, and re-encodes the primary video and audio. Example with placeholder edit times:

```powershell
python scripts/add-subscribe-cue.py input.mp4 output-with-cues.mp4 --at 03:00 10:00
```

The alert is a filtered recording of two short electronic pips followed by a low buzz. Its device of origin is unknown. Use the embedded cue as an editorial notification. The positions are editorial choices, not performance-tested recommendations. Check the entire affected output and any overlapping captions, and remeasure final loudness and true peak after mixing.

## Packaging and testing

Develop five distinct evidence-aligned titles and three distinct title/thumbnail pairs. Write a description and a small set of relevant, accurate hashtags; avoid claims or implied outcomes unsupported by the ledger. Research search language and competitors, but distinguish observed search interest from a proven title strategy. Review each title and thumbnail as a combined promise that the opening fulfills. Record claims, source frame offsets, crop, graphic origin and privacy decisions.

Follow [cinematic thumbnail production](production-workflow.md#cinematic-thumbnail-production) for Gemini web generation, local source-frame options and private review. Scout multiple native-size source frames to ground the concept. Start a fresh regular saved Gemini web chat for each new case and resume it for later artwork using the privately saved link. When case restrictions permit, attach a few privacy-reviewed frames from the selected edit showing the participants and their actual interaction alongside verified, non-identifying case details. Use a dominant subject, simplified background, restrained color and a short factual headline. Verify the wording and visual claims against the claim ledger and the source. Shortlist three distinct thumbnails for A/B testing. Export each at 1280 × 720 with a 320 × 180 preview. Keep the editable source or generation prompt with the private provenance, and inspect every variant at both sizes for legibility, truthful context and privacy.

Test openings, mixes and packaging locally with consistent source material and comparison criteria. Record what was rendered, observed and still unverified; local viewing is not an audience test. Full decode, sampled playback, automatic cue checks and detector trials do not establish continuous privacy review, caption accuracy or independent sign-off. Keep case-specific trial records and machine-specific render timings in the private case workspace. Do not turn those results into a promised production time or performance forecast. Actual audience tests and analytics require separate authorization and access.

## Decisions to repeat on every long-form cut

| What went wrong in revisions | Reusable correction and check |
|---|---|
| A crop hid the physical reaction, or a slide interrupted an exchange. | Compare the full frame and other synchronized cameras. Keep faces, hands and the relevant object visible together. Place concise factual context over relevant moving footage and leave enough time to read it. Test accelerated playback for intelligibility and disclose its use. |
| A blur followed the dashboard or passenger long after the private detail disappeared. | Inspect native-resolution frames. Identify the specific readable screen, plate or document. Track just that surface and end the mask as it leaves view. Try another camera if masking hides the reaction. Preserve agency-applied redactions. |
| A full blackout covered usable action. | Review the original for every sensitive region. Restore picture with a narrower tracked mask or safe crop only if coverage holds at every frame, including reframed versions. Retain privacy protection when safe restoration cannot be verified. |
| A mute swallowed a sentence or made a cut sound broken. | Listen to the canonical source before and after the suspected identifier. Mute only the identifiable words requiring protection. Restore the rest when supported. For editorial profanity edits, redact only the chosen word in audio and captions. Review both with headphones. |
| Captions competed with the subject. | Default to small, readable bottom captions. Move the complete cue to the top when the lower frame carries the action. Check against the watermark and subscribe overlay on a phone. |
| A narrow change moved an unrelated cut. | Freeze the approved baseline, list authorized time ranges, then compare picture, waveform and captions outside them. At joins, play through the full exchange to catch a changed pause, freeze, jump or missing reply. |
| A sharp-looking desktop thumbnail lost its expression or gesture on a phone. | Use the clearest genuine frame from the relevant moment. Match contrast and light, reserve one vivid accent, and place a 2–4 word headline in open space away from face, body, gesture and timestamp. Compare all three at phone size. |

## Release decisions

- Compare the highest-viewed verified same-footage upload with similar-age channel uploads. Capture exact title, description opening, hashtags, thumbnail and any visibly pinned comment. Record unavailable information as unknown. Public views alone cannot diagnose CTR or retention.
- Give the image and title different pieces of the same story. Keep a short, relevant hashtag set in the description. Keep public descriptions concise. Lead with the story, credit the agency, attribute reported claims and retain relevant outcome uncertainty. Keep case, report and request numbers and routine notes about playback speed, narration and thumbnail processing in private production records. Handle any required disclosures separately. For long-form videos, follow the summary with chapters and relevant hashtags. For Shorts, use a brief standalone story beat and relevant hashtags. Keep pinned comments separate.
- Where eligible, desktop Studio supports three specific title-and-thumbnail pairs. List the preferred fallback first. Use a fixed title if the question is which thumbnail performs best in isolation. The paired test evaluates the whole combination by watch time. [YouTube testing guide](https://support.google.com/youtube/answer/16391400?hl=en)
- Select public release time from the channel’s audience activity and time zone. When that history is sparse, Sunday around 10 a.m. in the intended audience’s time zone is one long-form test slot from aggregate research. Record the hypothesis and compare later releases at similar ages. Forum anecdotes, timing and hashtag choices do not establish causation. [Timing study](https://buffer.com/resources/best-time-to-post-on-youtube/) · [YouTube performance FAQ](https://support.google.com/youtube/answer/141805)
- Hand off one approved master, English captions, chaptered description, hashtags, three labeled title/image pairs with phone preview, and pinned-comment copy together.

## Revision and delivery gate

For every revision, track what changed and which picture, soundtrack, source mapping, captions, thumbnails, claims and approvals it affects. Reopen those reviews, rerender as needed and verify the exact revised files; a small overlay or audio change can require a full re-encode. Check full decode, streams, duration, sync, final loudness and true peak, captions and chapter times, then continuously watch and listen for privacy and context. Check redaction boundaries and every affected variant, including thumbnail stills.

Prepare a revision-specific local manifest with `scripts/prepare-review.py` and fingerprints for evidence, logs, exports, captions and packaging. A manifest proves presence and identity, not approval. Obtain separate legal-risk and fact reviews using the templates, reconcile findings in the private consolidated report, and record owners and unresolved decisions. Deliver locally only when required gates pass; identify any hold plainly. Update `MASTER_CHECKLIST.md` only after verification. Never upload as part of this workflow.

