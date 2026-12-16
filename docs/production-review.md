# Private production review

Use one shared incident record for the documentary and every viable Short. Keep each cut revision and its audit in the private case area. The examples show fictitious records and can be adapted after inspecting the authorized source.

## Start a case

From the repository root, initialize a shared record and a cut pack. Use the exact cut ID and revision from the local Studio catalog when preparing an import.

~~~powershell
$review = 'analysis/private-review/CASE-ID'
python scripts/production_review.py init-incident "$review/incident.json" --incident-id CASE-ID
python scripts/production_review.py init "$review/short-01/r1" --incident "$review/incident.json" --cut-id short-01 --revision r1 --kind short
python scripts/production_review.py assess "$review/short-01/r1"
~~~

Fill the shared record using the [incident example](../templates/review/production-incident.example.json). Give each observation a stable evidence ID and a precise recording or document locator. Give each incident moment a stable ID, the basis for its chronology, and canonical and camera-local source ranges in seconds. Camera entries on one moment describe coverage of the same incident time. Use the early privacy inventory for picture and sound before creative approval. Record a negative finding where inspection found no candidate.

Fill the revision’s `review.json` using the [cut example](../templates/review/production-cut.example.json). The initializer writes the incident path relative to the cut pack when possible. Create the documentary pack with its own cut ID and `--kind documentary`, referencing the same incident record.

- **Timeline** maps the complete editorial runtime from zero. Each footage segment links to an incident moment, evidence, an authorized source range and a camera-local range. Mark the first use of each moment in that cut as primary and later uses as alternate or repeat. A documentary may use its existing 12-second disclaimer at the end. Record the exact edit placement for issues that should appear during Studio playback.
- **Claims** link the exact wording and evidence to the segment or packaging surface. Court dispositions require a supported claim with primary court-record evidence. Use `[unclear]` for uncertain dialogue.
- **Privacy** records each shared candidate’s treatment or verified exclusion in every edit segment that uses the moment. Use `candidate_id` for the shared candidate. Review every cover and gallery file and put its SHA-256 in `artwork_sha256`. Record the exact video hash in `sha256` on each checked row.
- **Retention** records an identified baseline and its timestamp range, the timestamp range of the revised excerpt, the before and after treatment, the likely viewer effect and the context tradeoff. The revised range must fall within the linked segment. Record the exact revised video hash. Treat expected viewer effects as editorial judgments.
- **Independent review** goes to a fresh reviewer who did not edit the cut. Give them the exact render, primary evidence and adjoining source material. Ask them to challenge missing context, excluded material, unsupported inference, competing explanations, and privacy or harm. Record their method, finding, evidence, exact video hash and disposition for each check. Use `resolved` with a resolution when a finding has been checked again. Record unresolved findings with their requested correction and affected timestamp where known. The coordinator brings those findings into the private notes and Studio review.
- **Issues** records actionable findings with a topical label, correction, reviewer role and evidence IDs. A segment reference supplies the playback range. Use an explicit edit range for a narrower cue.

## Audit and import

~~~powershell
python scripts/production_review.py audit "$review/short-01/r1" --video "$review/short-01/r1/short.mp4" --artwork "$review/short-01/r1/cover.png" --duration 25.44 --output "$review/short-01/r1/audit.json"
python scripts/studio_queue.py import "$review/short-01/r1/audit.json"
~~~

Repeat `--artwork` for the actual cover and every gallery file. Use the catalog playback duration in seconds. `issues` contains the timed Studio cues. Check `untimed_issues` in the private audit for findings that lack an importable range. This includes case-level holds and cues that exceed the supplied duration. The audit records the evidence snapshot, video and artwork identities. The importer verifies the cut and marks the queue for human attention. Studio also lists untimed findings as whole-cut cards. Consult the private audit for their original ranges. An empty queue alone never clears the cut.

## Recheck a change

Save the audit and preserve the previous render, cut pack, companions and incident evidence version. When shared evidence changes, create a new incident file for the new version and use it for affected revised cuts. Older packs should keep their reference to the reviewed evidence version.

~~~powershell
python scripts/production_review.py recheck "$review/short-01/r1" "$review/short-01/r2" --previous-video "$review/short-01/r1/short.mp4" --video "$review/short-01/r2/short.mp4" --previous-artwork "$review/short-01/r1/cover.png" --artwork "$review/short-01/r2/cover.png" --previous-captions "$review/short-01/r1/short.srt" --captions "$review/short-01/r2/short.srt"
~~~

Include all previous and current caption companions and artwork files when checking them. Use `--previous-sound` and `--sound` when separate sound files exist. A changed video also calls for sound verification. Use `--restored` with a fresh revision ID when restoring a prior edit. Record decisions and rerun checks for the current files.

Continue through Studio playback with sound, Stage 4.5 or its eligible current-cut override, then independent legal-risk, fact and editorial review and the required human approvals. [Adaptive production routing](adaptive-routing.md) and the [Stage 4.5 guide](frame-privacy-review.md) define those gates.
