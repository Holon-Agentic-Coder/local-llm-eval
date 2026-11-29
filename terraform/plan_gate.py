import json
import os
import sys


def label_names(attributes):
    return {item["name"] for item in (attributes or {}).get("label", [])}


def resource_changes(path):
    with open(path) as handle:
        for line in handle:
            line = line.strip()
            if not line.startswith("{"):
                continue
            try:
                record = json.loads(line)
            except json.JSONDecodeError:
                continue
            if record.get("type") == "resource_change":
                yield record["change"]


def main():
    plan_path = sys.argv[1]
    allowed = {
        name.strip()
        for name in os.environ.get("ALLOW_LABEL_DELETIONS", "").split(",")
        if name.strip()
    }
    denials = []

    for change in resource_changes(plan_path):
        kind = change.get("type", "")
        address = change.get("address", kind)
        actions = change.get("actions", [])
        before = change.get("before") or {}
        after = change.get("after")

        if kind == "github_repository":
            replaces = "replace" in actions or ("delete" in actions and "create" in actions)
            if "delete" in actions and not replaces:
                denials.append(
                    f"{address}: destroying the repository is never permitted from a workflow"
                )
            if replaces:
                denials.append(
                    f"{address}: replacing the repository discards every setting, label, issue and ruleset"
                )
            if after and before.get("name") != after.get("name"):
                denials.append(
                    f"{address}: renaming {before.get('name')} to {after.get('name')} rewrites every historical link"
                )

        if kind == "github_repository_ruleset" and "delete" in actions:
            denials.append(f"{address}: deleting a ruleset removes branch protection")

        if kind == "github_issue_labels":
            if "delete" in actions:
                denials.append(f"{address}: deleting the label set detaches labels from open issues")
            if after:
                removed = sorted(label_names(before) - label_names(after) - allowed)
                if removed:
                    denials.append(
                        f"{address}: undeclared labels would be deleted: {', '.join(removed)}"
                    )

    if denials:
        print("Plan gate rejected this plan:", file=sys.stderr)
        for denial in denials:
            print(f"  - {denial}", file=sys.stderr)
        print(
            "Refusing to continue. Set ALLOW_LABEL_DELETIONS for intentional label removal, "
            "or run the destructive change by hand.",
            file=sys.stderr,
        )
        return 1

    print("Plan gate passed: no repository destruction, replacement, rename, ruleset deletion "
          "or undeclared label deletion.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
