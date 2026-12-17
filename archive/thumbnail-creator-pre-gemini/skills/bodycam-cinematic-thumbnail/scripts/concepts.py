"""Prepare pinned inputs for the native image tool and package an explicit selection."""
import argparse
import hashlib
import json
import re
from pathlib import Path

SKILL = Path(__file__).resolve().parents[1]
STYLE = SKILL / "references" / "gemini-style"
ROOT = SKILL.parents[2]


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def save(path, data):
    with path.open("x", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
        f.write("\n")


def reference_pack():
    records = read(STYLE / "manifest.json")
    if [r["file"] for r in records] != [f"{n:02}.jpeg" for n in range(1, 5)]:
        raise ValueError("Expected four style files in original order")
    paths = [STYLE / r["file"] for r in records]
    for path, item in zip(paths, records):
        if path.is_symlink() or hashlib.sha256(path.read_bytes()).hexdigest() != item["sha256"]:
            raise ValueError(f"Restore original {item['original']} to {path} before generating")
    return paths, records


def require_text(item, fields):
    for key in fields:
        if not isinstance(item.get(key), str) or not item[key].strip():
            raise ValueError(f"Missing text for {key}")


def destination(case_id):
    cases = [p for p in (ROOT / "deliverables").iterdir()
             if p.is_dir() and p.name.startswith(case_id + " - ")]
    if len(cases) != 1:
        raise ValueError(f"Expected one existing deliverables folder for case {case_id!r}")
    parent = cases[0] / "Long-form" / "Cinematic-illustrations"
    if not parent.resolve().is_relative_to((ROOT / "deliverables").resolve()):
        raise ValueError("Output must stay under deliverables")
    number = 1
    while (parent / f"V{number:02}").exists():
        number += 1
    return parent / f"V{number:02}"


def compose(brief):
    paths, records = reference_pack()
    require_text(brief, ["case_id", "title", "duration", "evidence_base"])
    if not re.fullmatch(r"[0-9]+(?::[0-5][0-9]){1,2}", brief["duration"]):
        raise ValueError("Use m:ss or h:mm:ss for the preview badge")
    for key in ("competitors", "angles"):
        if not isinstance(brief.get(key), list) or not brief[key] or not all(
                isinstance(x, str) and x.strip() for x in brief[key]):
            raise ValueError(f"Include {key} as a list of notes, recording any gaps")
    if not isinstance(brief.get("items"), list) or not brief["items"]:
        raise ValueError("Choose one or more concepts")
    template = (SKILL / "references" / "direction.txt").read_text(encoding="utf-8")
    jobs = []
    for n, item in enumerate(brief["items"], 1):
        require_text(item, ["scene", "evidence"])
        ref = item["ref"]
        if type(ref) is not int or not 1 <= ref <= len(paths):
            raise ValueError("ref must be the primary composition number 1–4")
        lines = item["headline"]
        rule = "Render a text-free scene without any headline."
        if lines != []:
            if not isinstance(lines, list) or len(lines) != 2 or not all(
                    isinstance(line, str) and line.strip() and "\n" not in line for line in lines):
                raise ValueError("Supply two exact headline lines or [] for a text-free option")
            rule = (f"Only these two lines of text. Line one in pure white: {json.dumps(lines[0], ensure_ascii=False)}. "
                    f"Line two in sunflower yellow: {json.dumps(lines[1], ensure_ascii=False)}. "
                    "Omit the delimiting quotation marks. Copy the references' tightly stacked ultra-bold "
                    "condensed italic uppercase type, rounded black outside stroke and short dark shadow. "
                    "Raise baseline 3 degrees toward the right. Anchor at x 4%, y 59%–94%, right edge "
                    "near 49% width, scaling lines independently. Keep letters clear of hands and faces.")
        prompt = template.format(ref=ref, role=records[ref-1]["role"],
                                 scene=item["scene"], type_rule=rule).strip()
        if any(j["prompt"] == prompt for j in jobs):
            raise ValueError("Duplicated creative brief")
        jobs.append({"id": f"{n:02}", "prompt": prompt,
                     "referenced_image_paths": [str(p) for p in paths]})
    return jobs


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    sub = cli.add_subparsers(dest="op", required=True)
    sub.add_parser("refs")
    start = sub.add_parser("prepare")
    start.add_argument("brief", type=Path)
    start.add_argument("run", type=Path)
    end = sub.add_parser("finish")
    end.add_argument("run", type=Path)
    end.add_argument("decisions", type=Path)
    args = cli.parse_args()
    if args.op == "refs":
        print(json.dumps([str(p) for p in reference_pack()[0]]))
        return
    run = args.run.resolve()
    if args.op == "prepare":
        brief = read(args.brief)
        jobs = compose(brief)
        dest = destination(brief["case_id"])
        run.mkdir(parents=True, exist_ok=False)
        save(run / "brief.json", brief)
        save(run / "jobs.json", jobs)
        save(run / "review-template.json", {"pick": "", "items": [
            {"id": j["id"], "file": "", "review": "", "correction": ""} for j in jobs]})
        print(f"Ready for {len(jobs)} native image calls. Input: {run / 'jobs.json'}")
        print(f"Next private destination: {dest}")
        return
    from package_run import finish
    brief = read(run / "brief.json")
    jobs = read(run / "jobs.json")
    if jobs != compose(brief):
        raise ValueError("Brief, reference paths or prompt changed. Prepare a new run.")
    dest = destination(brief["case_id"])
    finish(run, brief, jobs, reference_pack()[0], read(args.decisions), dest)
    print(dest / "index.html")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise SystemExit(f"Cannot complete thumbnail run: {exc}") from exc
