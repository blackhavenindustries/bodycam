# Bodycam Studio

Work locally and render only. Never upload incident material. Use only `source/original.webm` for incident footage.

## Standalone discovery

When the user says “Run bodycam discovery” or asks for a new batch of high-view cases and records requests, follow [Bodycam discovery](.agents/skills/bodycam-discovery/SKILL.md). This on-demand workflow ends with records tracking. Keep it separate from production, scheduling and publishing. Reuse the latest batch when the user approves its requests.

## Bodycam production routing

For long-form and Shorts production, follow [adaptive routing](docs/adaptive-routing.md). These project-specific assignments override general routing for the listed stages only. Use the matching project profile or its explicit model ID and effort in a fresh context. Preserve independent reviews and human sign-offs.
