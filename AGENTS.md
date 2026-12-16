# Repository Guidelines

## Project Structure

This checkout contains two design documents for porting EB-ALFRED. [The Omniverse implementation plan](EB-ALFRED-Omniverse-Implementation-Plan.md) describes the Isaac Sim approach. [The OmniGibson implementation guide](EB-ALFRED-on-OmniGibson-Implementation.md) describes an approach independent of BEHAVIOR-1K.

Put implementation files under the benchmark directory proposed by the relevant document, such as `benchmarks/eb_alfred_omnigibson/`. Follow that plan’s module boundaries for environment APIs, task state, data adapters, and evaluation. Keep custom OmniGibson USD scenes and objects under the proposed `assets/scenes/` and `assets/objects/` paths and record their provenance.

## Development and Style

The current checkout has no configured build, test runner, linter, or formatter. Run `git diff --check` before committing in a checkout with Git metadata. Review Markdown links, code fences, and examples after edits. For new Python modules, follow the plans’ examples with four-space indentation, `snake_case` for filenames and functions, and `PascalCase` for types such as `TaskSpec`. Preserve the documented API and schema field names when editing examples.

## Testing Changes

For implementation changes, exercise a representative task with equivalent initial conditions and the same logical action sequence in the reference and target environments. Compare task state, failure responses, termination reasons, success rate (SR), and goal-condition completion (GC). Record the simulator version, task ID, seed, and any observed compatibility differences. The current checkout defines no automated test naming or coverage requirements.

## Commits and Pull Requests

Git history was unavailable when this guide was written. Use a short, `action-oriented` subject such as “Document OmniGibson task mapping.” In the pull request, identify the affected simulator approach, summarize the change and verification, and link any related issue. Include screenshots when scene or observation changes are best reviewed visually.
