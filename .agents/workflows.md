# Workflows

How work moves through this repository. These rules apply to everyone working here, people and agents alike.

## The Projects board

Work is tracked on the organisation Projects board [local-llm-eval](https://github.com/orgs/Holon-Agentic-Coder/projects/1).
Every open issue of this repository has a card on it.

| Event                  | Card moves to            | Who moves it                                                    |
| :--------------------- | :----------------------- | :-------------------------------------------------------------- |
| A new issue is opened  | **Backlog**              | The project's "Auto-add to project" workflow                    |
| Work on a story starts | **In progress**, at once | Whoever starts the work, by hand or with `gh project item-edit` |
| The issue is closed    | **Done**                 | The project's "Item closed" workflow; nobody moves it by hand   |

Starting work means the first commit, branch, investigation or pull request for the story, not the moment it merges.
A card left in **Backlog** or **Ready** while the story is being worked misreports the board, so the move to
**In progress** comes first. Decided by Thomas Han, maintainer, 2026-12-01.

Moving a card needs a token with the `project` scope, for example after `gh auth refresh -s project`.
