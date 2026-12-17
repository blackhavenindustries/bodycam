# Bodycam Studio workflow baseline

This snapshot contains the current local production scripts, reusable Codex skills, graphic templates, dependency lock, and existing workflow diagram.

- [Current workflow diagram](.archify/workflow-bodycam-current-20261203-120000/bodycam-workflow.html). Download and open the HTML locally.
- [Workflow diagram definition](.archify/workflow-bodycam-current-20261203-120000/candidate.json)
- [Reusable skills](.agents/skills)
- [Production scripts](scripts)
- [Graphics templates](templates)
- [Python dependency lock](tools/requirements-lock.txt)

The scripts expect local footage, transcripts, editable timelines, Python, models, and FFmpeg. Prepare these inputs in the local project before running the scripts. Production and review take place locally.

- [Updated production workflow and reviewer handoff](docs/production-workflow.md)

## Starting a new production

Keep names, quotations, source timecodes, redaction targets, legal references, and selected cover frames in the local production plan. Choose the number of Shorts from the verified story beats. Reuse the editing rules and cover palette across productions. Replace graphic placeholders and verify each factual caption against the current source before rendering.

See [production plan formats and commands](docs/generic-script-plans.md) for timeline revisions and thumbnail generation.

See the [role diagram and Gemini thumbnail pipeline](docs/gemini-production.md).
