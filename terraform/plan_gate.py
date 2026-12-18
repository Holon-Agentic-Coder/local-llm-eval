import json
import os
import sys

LABEL_SET_WRITES = {"create", "update"}
RULESET_REWRITES = {"update", "delete"}
NO_CHANGE = ["no-op"]
PASSED = 0
REJECTED = 1
PASSED_WITH_DRIFT = 2


class UnreadablePlan(Exception):
    pass


def label_names(attributes):
    return {item["name"] for item in (attributes or {}).get("label", [])}


def resource_changes(path):
    try:
        with open(path) as handle:
            plan = json.load(handle)
    except (OSError, json.JSONDecodeError) as error:
        raise UnreadablePlan(f"{path} is not a readable tofu show -json document: {error}") from error
    changes = plan.get("resource_changes") if isinstance(plan, dict) else None
    if not isinstance(changes, list):
        raise UnreadablePlan(f"{path} has no resource_changes list")
    return changes


def read_live_labels(path):
    if not path:
        return None
    try:
        with open(path) as handle:
            return {line.strip() for line in handle if line.strip()}
    except OSError as error:
        raise UnreadablePlan(f"live label list {path} is unreadable: {error}") from error


def repository_denials(address, actions, before, after):
    denials = []
    replaces = "delete" in actions and "create" in actions
    if "delete" in actions and not replaces:
        denials.append(f"{address}: destroying the repository is never permitted from a workflow")
    if replaces:
        denials.append(f"{address}: replacing the repository discards every setting, label, issue and ruleset")
    if before and after and before.get("name") != after.get("name"):
        denials.append(
            f"{address}: renaming {before.get('name')} to {after.get('name')} rewrites every historical link"
        )
    return denials


def label_set_denials(address, details, live_labels, allowed):
    actions = details.get("actions", [])
    before = details.get("before") or {}
    after = details.get("after") or {}
    if "delete" in actions:
        return [f"{address}: deleting the label set detaches labels from open issues"]
    if not LABEL_SET_WRITES & set(actions):
        return []
    if live_labels is None:
        return [f"{address}: a label set write needs the live label list to show what it would delete"]
    removed = sorted((live_labels | label_names(before)) - label_names(after) - allowed)
    if removed:
        return [f"{address}: undeclared labels would be deleted: {', '.join(removed)}"]
    return []


def denials_for(change, live_labels, allowed):
    kind = change.get("type", "")
    address = change.get("address", kind)
    details = change.get("change", {})
    actions = details.get("actions", [])
    before = details.get("before") or {}
    after = details.get("after") or {}

    if kind == "github_repository":
        return repository_denials(address, actions, before, after)
    if kind == "github_repository_ruleset" and "delete" in actions:
        return [f"{address}: deleting a ruleset removes branch protection"]
    if kind == "github_repository_ruleset" and RULESET_REWRITES & set(actions):
        return [f"{address}: the provider cannot declare code_quality, so rewriting the ruleset would delete it"]
    if kind == "github_issue_labels":
        return label_set_denials(address, details, live_labels, allowed)
    return []


def drifted(changes):
    return [
        f"{change.get('address', change.get('type', ''))}: {', '.join(actions)}"
        for change in changes
        if (actions := change.get("change", {}).get("actions", [])) != NO_CHANGE
    ]


def main():
    if len(sys.argv) not in (2, 3):
        print("usage: plan_gate.py PLAN_JSON [LIVE_LABELS]", file=sys.stderr)
        return REJECTED
    allowed = {name.strip() for name in os.environ.get("ALLOW_LABEL_DELETIONS", "").split(",") if name.strip()}
    try:
        changes = resource_changes(sys.argv[1])
        live_labels = read_live_labels(sys.argv[2] if len(sys.argv) == 3 else None)
    except UnreadablePlan as error:
        print(f"Plan gate cannot read its input: {error}", file=sys.stderr)
        return REJECTED

    denials = [denial for change in changes for denial in denials_for(change, live_labels, allowed)]

    if denials:
        print("Plan gate rejected this plan:", file=sys.stderr)
        for denial in denials:
            print(f"  - {denial}", file=sys.stderr)
        print(
            "Refusing to continue. Set ALLOW_LABEL_DELETIONS for intentional label removal, "
            "or run the destructive change by hand.",
            file=sys.stderr,
        )
        return REJECTED

    print(
        "Plan gate passed: no repository destruction, replacement, rename, ruleset update or deletion, "
        "or undeclared label deletion."
    )
    drift = drifted(changes)
    if not drift:
        print("No drift: every resource change is a no-op.")
        return PASSED
    print("Drift:")
    for line in drift:
        print(f"  - {line}")
    return PASSED_WITH_DRIFT


if __name__ == "__main__":
    sys.exit(main())
