# Instructions for GitHub Copilot in this repository

Follow `CLAUDE.md` at the repository root: it holds the rules for every change here.

Commits and pull requests:

- Every commit message names its board issue as `#N`, for example `001 T7: RLS tests (#13)`. On a `feature/*` branch that issue is a Task, User Story or Sub-task; otherwise any board issue with a type (for example the feature or the epic). The CI check in the `changes` job of `ci.yml` blocks a pull request with a commit that names none. Empty commits and real merge commits are exempt.
- Use the issue you were assigned as `#N`. If there is none, ask in the pull request instead of guessing.
- The pull request description follows `.github/pull_request_template.md` and says `Closes #N` for its task or story.
- No `Co-authored-by:` lines or tool attribution in commit messages or pull request descriptions.

Content:

- No em dash (U+2014) in any file. Plain English.
- Spec first: change only what the approved `tasks.md` row for the task covers, and log any difference in its Implementation log.
