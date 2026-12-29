# Roamigo

Roamigo helps groups organize a shared plan at their own pace.

- [Shared itinerary specification](docs/releases/001-shared-itinerary/spec.md) covers user behavior and acceptance criteria.
- [Implementation plan](docs/releases/001-shared-itinerary/plan.md) maps those criteria to FastAPI delivery steps and tests.
- [Daybook design principles](docs/design/principles.md) define visual styles, interaction patterns and accessibility requirements.

## Engineering workflow

The `roamigo` Codex Cloud environment installs the personal engineering workflow from a pinned revision of [copilot-workflow](https://github.com/arojsubedi/copilot-workflow). The installer prepares project-local instructions and skills. To update the workflow, review the upstream changes, update the revision in the Cloud environment's Install script, rerun setup, and publish the environment.

Start a fresh Codex task in the published environment after setup. Use `$project-spec` to begin discovery and `$verify` when establishing checks or verifying behavior. Use `$socratic-tutor` by explicit request for tutoring.
