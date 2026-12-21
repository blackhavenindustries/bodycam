"""Emit private production assignments. This planner never dispatches or approves work."""
import argparse
import json
from pathlib import Path
import re
import tomllib

ROOT = Path(__file__).resolve().parents[1]


def roster():
    roles = {}
    for line in (ROOT / "docs/production-team.md").read_text(encoding="utf-8-sig").split("## Role assignments", 1)[1].split("## Operating rules", 1)[0].splitlines():
        if not line.startswith("| ") or " | " not in line:
            continue
        key, name, suffix, brief = [v.strip() for v in line.strip("|").split("|")]
        if key in ("Key", "---"):
            continue
        if key in roles or not re.fullmatch(r"[a-z_]+", key + suffix):
            raise ValueError("Invalid persona table")
        profile = "bodycam_" + suffix
        with (ROOT / ".codex/agents" / (profile + ".toml")).open("rb") as f:
            model = tomllib.load(f)
        roles[key] = dict(persona=name, profile=profile, model=model["model"],
                          effort=model["model_reasoning_effort"], brief=brief)
    return roles


def plan(case, cuts, performance=False, *, inventory=None, ignore_editorial=False):
    roles = roster()
    tasks = {}
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]*", case):
        raise ValueError("Supply a stable case ID")
    if bool(cuts) == performance:
        raise ValueError("Choose one or more cuts or a separate performance review")

    def add(key, role, needs=(), *, scope="", fresh=False, instruction=""):
        task_id = scope + key
        if task_id in tasks or any(n not in tasks for n in needs):
            raise ValueError("Duplicate assignment or invalid dependency")
        owner = roles[role] if role else {"persona": "Human reviewer"}
        tasks[task_id] = dict(id=task_id, **owner, requires=list(needs),
                              independent_context=fresh, instruction=instruction)
        return task_id

    selection = None
    if inventory is not None:
        if performance:
            raise ValueError("Inventory applies only to production intake")
        if __package__:
            from .production_inventory import build_inventory
        else:
            from production_inventory import build_inventory
        selection = build_inventory(inventory, case, ignore_editorial)
        if len(selection["cases"]) != 1:
            raise ValueError("Expected one exact Priority match. Reconcile the Case ID first.")
    if performance:
        for hours in [24, 72, 168, 672]:
            prefix = f"{hours}h/"
            start = add("metrics", "performance", scope=prefix,
                        instruction="Use actual publication plus this elapsed window. Record missing data.")
            findings = [add(role, role, [start], scope=prefix)
                        for role in ("growth", "audience", "packaging")]
            add("lessons", "curator", findings, scope=prefix,
                instruction="Propose a classification with confidence limits. Never change policy automatically.")
    else:
        add("intake", "producer", instruction="Read docs/editing-playbook.md. For inventory work check live Priority, Footage, holds and Studio revisions. Verify rights and source scope. Read Workflow Improvement Tracker #1, route back to the named worker or record a new assignment with its reason. Apply docs/production-changes.md and record commercial use, terms, correspondence and holds.")
        if selection:
            row = selection["cases"][0]
            reasons = []
            if len(row["footage"]) != 1 or not row["Priority"] or row["Priority"] < 1:
                reasons.append("Reconcile rank and exact Footage match")
            if not row["Status"] or re.search(r"\bhold\b", str(row["Status"]), re.I):
                reasons.append("Resolve inventory status before production")
            if any(c.startswith("long-form:") for c in cuts) and "shorts only" in str(row["Format eligibility"]).lower():
                reasons.append("Documentary conflicts with Shorts-only assessment")
            if reasons:
                return dict(case=case, mode="production", status="intake only", reasons=reasons,
                            inventory=selection, tasks=list(tasks.values()))
        for role in ("footage", "journalist", "competitor"):
            add(role, role, ["intake"])
        add("early-privacy", "privacy", ["footage"])
        add("evidence", "producer", ["footage", "journalist", "competitor", "early-privacy"],
            instruction="Reconcile incident.json and log the evidence decision. Keep coverage separate from source evidence.")
        add("story", "story", ["evidence"], instruction="After independent source review, test optional editorial leads against originals. Keep unsupported ideas out of the cut.")
        done = []
        seen = set()
        for cut in cuts:
            if not re.fullmatch(r"(long-form|short-[0-9]+):[A-Za-z0-9_-]+", cut):
                raise ValueError("Expected long-form:REV or short-NN:REV")
            name, rev = cut.split(":")
            if name in seen:
                raise ValueError("Supply one active revision per cut")
            seen.add(name)
            scope = f"{case}-{name}/{rev}/"

            def step(key, role, *deps, fresh=False, instruction=""):
                return add(key, role, [scope + dep if dep != "story" else dep for dep in deps],
                           scope=scope, fresh=fresh, instruction=instruction)

            step("storyboard", "story" if name == "long-form" else "shorts", "story")
            step("retention-before", "retention", "storyboard", fresh=True,
                 instruction="Log storyboard ranges, viewer effect, proposed change and context tradeoff.")
            step("treatment", "privacy", "storyboard", instruction="Map all proposed reuses and masks.")
            step("narration", "narration", "storyboard",
                 instruction="Log each claim and source before recording. Preserve natural delivery." + (
                     " Measure at least three seconds of spoken opening over moving footage." if name.startswith("short-") else ""))
            step("creative", "creative", "retention-before", "treatment", "narration",
                 instruction="Record the creative decision before final rendering. Pending dialogue can proceed privately.")
            step("edit", "documentary" if name == "long-form" else "editor", "creative",
                 instruction="Implement the approved cut and narration in its own revision folder.")
            for role in ("sound", "subtitles", "privacy"):
                step(role, role, "edit", instruction="Inspect selected treatments and log corrections before export.")
            step("render", "producer", "sound", "subtitles", "privacy",
                 instruction="Render locally. Preserve original media and bind exact private video copies.")
            step("qa", "technical", "render", fresh=True,
                 instruction="Run python scripts/audio-audit.py VIDEO --noise-db -50 --duration 0.8. Classify all intervals. Inspect the revision comparison and replay previous fixes.")
            step("retention-after", "retention", "render", fresh=True,
                 instruction="Watch the export first, then compare to the planned beats and record revised times.")
            step("studio-preview", "producer", "qa", "retention-after", fresh=True,
                 instruction=(
                     "Follow docs/editing-playbook.md#coordinator-review. Watch the exact private draft "
                     "in full with sound before reading other reviewers' notes. Compare opening and "
                     "interior silence against the verified source audio. Check burned-in captions and "
                     "verify speaker labels against the source. Check pacing, playback speed, broken "
                     "continuity, missing narration bridges, excessive masking and unexplained "
                     "earlier-event labels. Log timed evidence and any playback gaps. Register the "
                     "exact private draft in Studio, import timed and whole-cut findings and keep "
                     "untimed holds in the audit. Collect playback decisions independently of release. Require a non-editor. Replay previous fixes, reconcile the claim register and log quality and readiness. Record first-watch findings in tracker #3 before notes, listening in #21 and defer #2 and #4 until style validation. After registration run the local audits in docs/workflow-tracker.md once per case."
                 ))
            step("style-validation", "producer", "studio-preview", fresh=True,
                 instruction=(
                     "Production Coordinator: use the same named non-editor who recorded #3 and #21. If reassigned, repeat both cold playback checks before consulting notes. Follow "
                     "docs/reviewer-validation.md. Run python scripts/build_review_book.py CASE_ID "
                     "and complete the coordinator worksheet against the exact registered revision. "
                     "Run python scripts/validate_style.py CUT_ID REPORT.csv. Errors block human "
                     "handoff. Return defects for rework, register the revised cut, repeat affected "
                     "checks and validate the new revision. Complete tracker #2 and #4 after validation. Preserve previous findings and decisions."
                 ))
            step("edit-approval", None, "style-validation",
                 instruction="Watch the exact edit with sound and use Approve cut in Studio. Return changes before starting artwork. Each revision requires its own decision.")
            step("covers", "thumbnails", "edit-approval",
                 instruction="Plan a verified brief and 6–9 documentary or 3–4 Short photographic scenes, each with a distinct 2–5 word headline, preference tags and 3–5 reviewed interaction frames.")
            step("artwork-refs", "privacy", "qa", "covers",
                 instruction="Inspect participant and interaction stills from the selected edit, holds and the exact brief. Record permitted references with hashes in the thumbnail sidecar.")
            step("gemini", "thumbnails", "artwork-refs",
                 instruction="Run scripts/thumbnails.py on the private video. Check three long-form or two Short finalists for distinct fictional faces. Keep the mobile picker separate. Log pending batches.")
            step("gallery", "producer", "gemini",
                 instruction="Verify generated choices, full-size preview, selection and download in Studio. Keep previous source frames separate. Record incomplete batches and rebind the exact artwork for review. Refresh the audience report after gallery changes and review #58, #59 and #62.")
            step("privacy-1", "privacy", "studio-preview", "gallery", fresh=True,
                 instruction="Default Stage 4.5 route only. Inspect every frame, audio and bound artwork.")
            step("privacy-2", "privacy", "privacy-1", fresh=True,
                 instruction="Only after a clean first pass. Assign a different reviewer. A failure resets the pair.")
            step("override", None, "studio-preview", "gallery",
                 instruction="Optional alternative only. Confirm full playback with sound and explicitly override this eligible cut and bound artwork.")
            gate = step("4.5", "producer", instruction="Verify one eligible route with the exact privacy manifest.")
            tasks[gate]["requires_any"] = [scope + "privacy-2", scope + "override"]
            step("5-legal", "legal", "4.5", fresh=True)
            step("6-facts", "investigator", "5-legal", fresh=True,
                 instruction="Fresh primary account first. Test omissions, sequence and contrary evidence. Then compare complete external stories.")
            step("7-editorial", "editorial", "6-facts", fresh=True,
                 instruction="Require documented comparisons and resolved material holds. Check retention tradeoffs.")
            step("studio", "producer", "7-editorial",
                 instruction="Audit the pack, import all findings, retain untimed holds and reread new human feedback.")
            step("signoff", None, "studio", instruction="Review the exact revision in Studio. Return changes to the affected steps.")
            step("deliver", "producer", "signoff", instruction="Verify required gates. Local delivery only.")
            done.append(step("lessons", "curator", "deliver",
                             instruction="Return proposed lessons to the single coordinator. Also capture lessons during corrections."))
        add("handoff", "producer", done, instruction="Reconcile submissions once. Preserve case history and update verified guidance locally. Append lessons, recurrence and remaining owners for each cycle.")
    return {**({"inventory": selection} if selection else {}), "case": case, "mode": "performance" if performance else "production",
            "status": "plan only", "tasks": list(tasks.values())}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", required=True)
    parser.add_argument("--cut", action="append", default=[])
    parser.add_argument("--performance", action="store_true")
    parser.add_argument("--inventory", type=Path, help="Private Google Sheets tab snapshot")
    parser.add_argument("--ignore-editorial", action="store_true")
    args = parser.parse_args()
    try:
        snapshot = json.loads(args.inventory.read_text(encoding="utf-8-sig")) if args.inventory else None
        print(json.dumps(plan(args.case, args.cut, args.performance, inventory=snapshot,
                              ignore_editorial=args.ignore_editorial), indent=2))
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
