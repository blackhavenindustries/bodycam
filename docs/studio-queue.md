# Import production review findings into Studio

## Editing and verifying fixes

Use **Edit** on a current review card to amend the comment without seeking. Save or cancel inline. Studio keeps the original feedback and the amendment history separately from review decisions.

After registering a revision, the coordinator checks each prior comment against the actual new export. Read the amended wording in Studio history. Record a verified fix with `python scripts/studio_resolve_ai.py CUT_ID REVISION SHA256 note:ID "What changed and where it was verified"` from the workspace that owns the catalog. Use the current finding ID for an imported issue. Recheck the **Resolved by AI** filter. Leave partial fixes, unresolved evidence questions and unverified playback open. Never carry a resolution to different media without checking it again. A human can reopen an item. The green pill has no effect on cut approval or privacy clearance.

Use the issue JSON produced by `scripts/production_review.py`. The queue is local and binds each import to a catalog cut ID, revision and SHA-256. Work from the directory that owns the Studio catalog so its relative media paths resolve.

```powershell
python scripts/studio_queue.py import path/to/queue.json
python scripts/studio_queue.py report CUT-ID --output path/to/new-report.html
```

Both commands default to `analysis/human-review/catalog.json` and place the private SQLite queue beside it. Use `--catalog` for a different catalog and `--queue` for a custom database. Studio reads `analysis/human-review/agent-queue.sqlite` and refreshes imports on page reload. The standalone HTML report shows the imported snapshot and plays the catalog video from disk. Use Studio to record decisions.

The default Studio list includes Needs human attention and Blocked findings. Select a timestamped finding to seek two seconds before its edit time, bounded by the start of the video. The selected finding shows its evidence, reviewing persona and proposed correction, with source and edit times labeled separately. The status filters also expose Verified, Processing, Human override and Superseded. Prior imports are available in the collapsed history.

Studio records issue decisions in its local append-only feedback log. Resolve, Approve and Skip display Human override for that finding. Needs fix and Reopen return it to Needs human attention, and Escalate marks it Blocked. Decision records carry the exact cut identity and a fingerprint of the finding. Revised findings and different cuts require their own decisions. Studio cut approval, Stage 4.5, and later approvals use their existing workflows.

The import includes audit findings without a valid edit range as whole-cut cards. When an audit reports an out-of-range edit, the original elapsed seconds appear in the finding text for reconciliation.

On rollback, inspect the newest matching batch for the restored revision and video identity. Keep superseded batches for history. Review any deferred or overridden concerns in Needs attention. A full-cut check covers the whole video when precise ranges are unavailable. Recheck affected approvals separately.
