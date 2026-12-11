import json
import os
import subprocess
import sys
from collections import namedtuple
from pathlib import Path

HERE = Path(__file__).resolve().parent
DECLARATION = HERE / "board.json"
NO_DRIFT = 0
FAILED = 1
DRIFT = 2
MODES = ("plan", "apply", "create")
WRITING_MODES = ("apply", "create")
CREATABLE_FIELD_TYPES = {"TEXT", "SINGLE_SELECT", "MULTI_SELECT", "NUMBER", "DATE"}
OPTION_LISTS = {
    "SINGLE_SELECT": ("options", "singleSelectOptions"),
    "MULTI_SELECT": ("multiSelectOptions", "multiSelectOptions"),
}
NOT_SETTABLE = "not settable: reported, never written"
NEVER_REMOVED = "undeclared: kept, never removed"

FIELD_NAME = (
    "... on ProjectV2Field { name } ... on ProjectV2IterationField { name } "
    "... on ProjectV2SingleSelectField { name } ... on ProjectV2MultiSelectField { name }"
)
FIELD = (
    "... on ProjectV2Field { id name dataType } "
    "... on ProjectV2IterationField { id name dataType } "
    "... on ProjectV2SingleSelectField { id name dataType options { id name color description } } "
    "... on ProjectV2MultiSelectField { id name dataType multiSelectOptions { id name color description } }"
)
OWNER = """query Owner($owner: String!, $title: String!) {
  organization(login: $owner) { id projectsV2(first: 100, query: $title) { nodes { number title } } }
}"""
BOARD = f"""query Board($owner: String!, $number: Int!) {{
  organization(login: $owner) {{
    projectV2(number: $number) {{
      id title public shortDescription readme closed
      fields(first: 100) {{ pageInfo {{ hasNextPage }} nodes {{ {FIELD} }} }}
      views(first: 100) {{
        pageInfo {{ hasNextPage }}
        nodes {{
          id name layout filter
          configuration {{ visibleFields(first: 100) {{ nodes {{ {FIELD_NAME} }} }} }}
          groupByFields(first: 20) {{ nodes {{ {FIELD_NAME} }} }}
          verticalGroupByFields(first: 20) {{ nodes {{ {FIELD_NAME} }} }}
          sortByFields(first: 20) {{ nodes {{ direction field {{ {FIELD_NAME} }} }} }}
        }}
      }}
      repositories(first: 100) {{ nodes {{ name owner {{ login }} }} }}
      workflows(first: 100) {{ nodes {{ name enabled }} }}
    }}
  }}
}}"""
ITEMS = """query Items($owner: String!, $number: Int!, $status: String!, $after: String) {
  organization(login: $owner) {
    projectV2(number: $number) {
      items(first: 100, after: $after, archivedStates: [ARCHIVED, NOT_ARCHIVED]) {
        pageInfo { hasNextPage endCursor }
        nodes {
          id
          content { ... on Issue { id number repository { name owner { login } } } }
          status: fieldValueByName(name: $status) { ... on ProjectV2ItemFieldSingleSelectValue { name } }
        }
      }
    }
  }
}"""
ISSUES = """query Issues($owner: String!, $repository: String!, $after: String) {
  repository(owner: $owner, name: $repository) {
    issues(states: OPEN, first: 100, after: $after) { pageInfo { hasNextPage endCursor } nodes { id number } }
  }
}"""
REPOSITORY = """query Repository($owner: String!, $repository: String!) {
  repository(owner: $owner, name: $repository) { id }
}"""
CREATE_PROJECT = """mutation CreateProject($input: CreateProjectV2Input!) {
  createProjectV2(input: $input) { projectV2 { number } }
}"""
UPDATE_PROJECT = """mutation UpdateProject($input: UpdateProjectV2Input!) {
  updateProjectV2(input: $input) { projectV2 { id } }
}"""
CREATE_FIELD = """mutation CreateField($input: CreateProjectV2FieldInput!) {
  createProjectV2Field(input: $input) { clientMutationId }
}"""
UPDATE_FIELD = """mutation UpdateField($input: UpdateProjectV2FieldInput!) {
  updateProjectV2Field(input: $input) { clientMutationId }
}"""
CREATE_VIEW = """mutation CreateView($input: CreateProjectV2ViewInput!) {
  createProjectV2View(input: $input) { projectV2View { id } }
}"""
UPDATE_VIEW = """mutation UpdateView($input: UpdateProjectV2ViewInput!) {
  updateProjectV2View(input: $input) { projectV2View { id } }
}"""
LINK_REPOSITORY = """mutation LinkRepository($input: LinkProjectV2ToRepositoryInput!) {
  linkProjectV2ToRepository(input: $input) { clientMutationId }
}"""
ADD_ITEM = """mutation AddItem($input: AddProjectV2ItemByIdInput!, $status: String!) {
  addProjectV2ItemById(input: $input) {
    item { id status: fieldValueByName(name: $status) { ... on ProjectV2ItemFieldSingleSelectValue { name } } }
  }
}"""
SET_STATUS = """mutation SetStatus($input: UpdateProjectV2ItemFieldValueInput!) {
  updateProjectV2ItemFieldValue(input: $input) { clientMutationId }
}"""

Change = namedtuple("Change", "subject detail write")


class ApiFailure(Exception):
    pass


class Unreconcilable(Exception):
    pass


def operation(query):
    return query.split("(", 1)[0].split()[1]


def gh_graphql(query, variables):
    result = subprocess.run(
        ["gh", "api", "graphql", "--input", "-"],
        input=json.dumps({"query": query, "variables": variables}),
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        raise ApiFailure(f"{operation(query)} failed: {(result.stderr or result.stdout).strip()}")
    response = json.loads(result.stdout)
    if response.get("errors"):
        raise ApiFailure(f"{operation(query)} failed: {json.dumps(response['errors'])}")
    return response["data"]


def dig(data, *path):
    for key in path:
        data = data.get(key) if isinstance(data, dict) else None
        if data is None:
            raise ApiFailure(
                f"{'.'.join(path)} is missing from the response: it does not exist or the token cannot read it"
            )
    return data


def paged(api, query, variables, *path):
    nodes, after = [], None
    while True:
        connection = dig(api(query, {**variables, "after": after}), *path)
        nodes.extend(connection["nodes"])
        if not connection["pageInfo"]["hasNextPage"]:
            return nodes
        after = connection["pageInfo"]["endCursor"]


def whole(connection, name):
    if connection["pageInfo"]["hasNextPage"]:
        raise Unreconcilable(f"more than 100 {name}: the reconciler reads one page and would miss the rest")
    return connection["nodes"]


def by_name(nodes, kind):
    named = {}
    for node in nodes:
        if node["name"] in named:
            raise Unreconcilable(f"two {kind}s are named {node['name']!r}: the declaration keys on names")
        named[node["name"]] = node
    return named


def names(connection):
    return [node["name"] for node in connection["nodes"]]


def text(value):
    return value or ""


def shown(value):
    return json.dumps(value)


def locate(api, owner, title):
    organization = dig(api(OWNER, {"owner": owner, "title": title}), "organization")
    numbers = [project["number"] for project in organization["projectsV2"]["nodes"] if project["title"] == title]
    if len(numbers) > 1:
        raise Unreconcilable(f"{owner} has {len(numbers)} projects titled {title!r}: the declaration keys on the title")
    return organization["id"], numbers[0] if numbers else None


def read(api, owner, number, declaration):
    project = dig(api(BOARD, {"owner": owner, "number": number}), "organization", "projectV2")
    items = declaration["items"]
    project["items"] = paged(
        api,
        ITEMS,
        {"owner": owner, "number": number, "status": items["status_field"]},
        "organization",
        "projectV2",
        "items",
    )
    repository_owner = declaration["owner"]
    project["issues"] = paged(
        api, ISSUES, {"owner": repository_owner, "repository": items["repository"]}, "repository", "issues"
    )
    project["repository_owner"] = repository_owner
    project["board_owner"] = owner
    return project


def project_changes(declaration, live):
    declared = declaration["project"]
    current = {
        "public": live["public"],
        "shortDescription": text(live["shortDescription"]),
        "readme": text(live["readme"]),
        "closed": live["closed"],
    }
    wanted = {
        "public": declared["public"],
        "shortDescription": declared["short_description"],
        "readme": declared["readme"],
        "closed": declared["closed"],
    }
    differing = {key: value for key, value in wanted.items() if current[key] != value}
    if not differing:
        return []
    detail = ", ".join(f"{key} {shown(current[key])} -> {shown(value)}" for key, value in differing.items())

    def write(api):
        api(UPDATE_PROJECT, {"input": {"projectId": live["id"], **differing}})

    return [Change(f"project {live['title']}", detail, write)]


def option_input(option, live_option=None):
    entry = {"name": option["name"], "color": option["color"], "description": text(option["description"])}
    return {"id": live_option["id"], **entry} if live_option else entry


def option_differences(current, wanted):
    current_options = {option["name"]: option for option in current}
    differences = []
    for option in wanted:
        live_option = current_options.get(option["name"])
        if live_option is None:
            differences.append(f"option {shown(option['name'])} missing -> add")
            continue
        differences.extend(
            f"option {shown(option['name'])} {key} {shown(live_option[key])} -> {shown(option[key])}"
            for key in ("color", "description")
            if live_option[key] != option[key]
        )
    current_order = [option["name"] for option in current]
    wanted_order = [option["name"] for option in wanted if option["name"] in current_options]
    if current_order != wanted_order:
        differences.append(f"order {shown(current_order)} -> {shown(wanted_order)}")
    return differences


def option_changes(field, live_field):
    live_key, input_key = OPTION_LISTS[field["type"]]
    live_options = by_name(live_field[live_key], f"{field['name']} option")
    declared_names = [option["name"] for option in field["options"]]
    undeclared = [name for name in live_options if name not in declared_names]
    wanted = [option_input(option, live_options.get(option["name"])) for option in field["options"]]
    wanted += [option_input(live_options[name], live_options[name]) for name in undeclared]
    current = [option_input(option, option) for option in live_field[live_key]]
    changes = [Change(f"field {field['name']}", f"option {shown(name)} {NEVER_REMOVED}", None) for name in undeclared]
    if wanted == current:
        return changes
    detail = ", ".join(option_differences(current, wanted))

    def write(api):
        api(UPDATE_FIELD, {"input": {"fieldId": live_field["id"], input_key: wanted}})

    return [Change(f"field {field['name']}", detail + ", every live option keeps its id", write), *changes]


def create_field_change(project_id, field):
    detail = f"missing -> create {field['type']}"
    if field["type"] not in CREATABLE_FIELD_TYPES:
        return Change(f"field {field['name']}", f"{detail} ({NOT_SETTABLE}: GitHub provides this field)", None)
    created = {"projectId": project_id, "name": field["name"], "dataType": field["type"]}
    if field["type"] in OPTION_LISTS:
        created[OPTION_LISTS[field["type"]][1]] = [option_input(option) for option in field["options"]]

    def write(api):
        api(CREATE_FIELD, {"input": created})

    return Change(f"field {field['name']}", detail, write)


def field_changes(declaration, live):
    live_fields = by_name(whole(live["fields"], "fields"), "field")
    changes = []
    for field in declaration["fields"]:
        live_field = live_fields.get(field["name"])
        if live_field is None:
            changes.append(create_field_change(live["id"], field))
        elif live_field["dataType"] != field["type"]:
            detail = (
                f"type {live_field['dataType']} -> {field['type']} ({NOT_SETTABLE}: a type change recreates the "
                "field and loses every stored value; migrate by hand)"
            )
            changes.append(Change(f"field {field['name']}", detail, None))
        elif field["type"] in OPTION_LISTS:
            changes.extend(option_changes(field, live_field))
    declared_names = {field["name"] for field in declaration["fields"]}
    changes.extend(Change(f"field {name}", NEVER_REMOVED, None) for name in live_fields if name not in declared_names)
    return changes


def view_shape(view):
    return {
        "group_by": names(view["groupByFields"]),
        "vertical_group_by": names(view["verticalGroupByFields"]),
        "sort_by": [
            {"field": entry["field"]["name"], "direction": entry["direction"]}
            for entry in view["sortByFields"]["nodes"]
        ],
    }


def field_ids(live, wanted_names):
    live_fields = by_name(whole(live["fields"], "fields"), "field")
    unknown = [name for name in wanted_names if name not in live_fields]
    if unknown:
        raise Unreconcilable(f"visible fields {shown(unknown)} do not exist on the board")
    return [live_fields[name]["id"] for name in wanted_names]


def create_view_change(live, view):
    def write(api):
        created = {"projectId": live["id"], "name": view["name"], "layout": view["layout"]}
        if view["visible_fields"]:
            created["configuration"] = {"visibleFieldIds": field_ids(live, view["visible_fields"])}
        view_id = api(CREATE_VIEW, {"input": created})["createProjectV2View"]["projectV2View"]["id"]
        if view["filter"]:
            api(UPDATE_VIEW, {"input": {"viewId": view_id, "filter": view["filter"]}})

    return Change(f"view {view['name']}", f"missing -> create {view['layout']}", write)


def update_view_changes(live, view, live_view):
    current = {
        "layout": live_view["layout"],
        "filter": text(live_view["filter"]),
        "visible_fields": names(live_view["configuration"]["visibleFields"]),
    }
    differing = [key for key in current if current[key] != view[key]]
    changes = []
    if differing:
        detail = ", ".join(f"{key} {shown(current[key])} -> {shown(view[key])}" for key in differing)

        def write(api):
            updated = {"viewId": live_view["id"]}
            if "layout" in differing:
                updated["layout"] = view["layout"]
            if "filter" in differing:
                updated["filter"] = view["filter"]
            if "visible_fields" in differing:
                updated["configuration"] = {"visibleFieldIds": field_ids(live, view["visible_fields"])}
            api(UPDATE_VIEW, {"input": updated})

        changes.append(Change(f"view {view['name']}", detail, write))
    shape = view_shape(live_view)
    changes.extend(
        Change(f"view {view['name']}", f"{key} {shown(shape[key])} -> {shown(view[key])} ({NOT_SETTABLE})", None)
        for key in shape
        if shape[key] != view[key]
    )
    return changes


def view_changes(declaration, live):
    live_views = by_name(whole(live["views"], "views"), "view")
    changes = []
    for view in declaration["views"]:
        live_view = live_views.get(view["name"])
        if live_view is None:
            changes.append(create_view_change(live, view))
        else:
            changes.extend(update_view_changes(live, view, live_view))
    declared_names = {view["name"] for view in declaration["views"]}
    changes.extend(Change(f"view {name}", NEVER_REMOVED, None) for name in live_views if name not in declared_names)
    return changes


def same_login(login, other):
    return login.casefold() == other.casefold()


def repository_changes(declaration, live):
    owner = live["repository_owner"]
    linked = {node["name"] for node in live["repositories"]["nodes"] if same_login(node["owner"]["login"], owner)}
    linked_elsewhere = [
        f"{node['owner']['login']}/{node['name']}"
        for node in live["repositories"]["nodes"]
        if not same_login(node["owner"]["login"], owner)
    ]
    changes = []
    for repository in declaration["repositories"]:
        if repository in linked:
            continue
        if not same_login(live["board_owner"], owner):
            detail = (
                f"not linked -> link ({NOT_SETTABLE}: GitHub links a project only to a repository of the same "
                f"owner, and this board belongs to {live['board_owner']})"
            )
            changes.append(Change(f"repository {owner}/{repository}", detail, None))
            continue

        def write(api, repository=repository):
            found = dig(api(REPOSITORY, {"owner": live["repository_owner"], "repository": repository}), "repository")
            api(LINK_REPOSITORY, {"input": {"projectId": live["id"], "repositoryId": found["id"]}})

        changes.append(Change(f"repository {live['repository_owner']}/{repository}", "not linked -> link", write))
    undeclared = sorted(f"{live['repository_owner']}/{name}" for name in linked - set(declaration["repositories"]))
    changes.extend(Change(f"repository {name}", NEVER_REMOVED, None) for name in undeclared + linked_elsewhere)
    return changes


def workflow_changes(declaration, live):
    live_workflows = {node["name"]: node["enabled"] for node in live["workflows"]["nodes"]}
    changes = []
    for name, enabled in declaration["workflows"].items():
        state = live_workflows.get(name)
        if state != enabled:
            detail = (
                f"enabled {shown(state)} -> {shown(enabled)} ({NOT_SETTABLE}: set it in the project's Workflows page)"
            )
            changes.append(Change(f"workflow {name}", detail, None))
    changes.extend(
        Change(f"workflow {name}", f"enabled {shown(enabled)}, {NEVER_REMOVED}", None)
        for name, enabled in live_workflows.items()
        if name not in declaration["workflows"]
    )
    return changes


def status_option_id(live, policy):
    status = by_name(whole(live["fields"], "fields"), "field").get(policy["status_field"]) or {}
    option = by_name(status.get("options", []), f"{policy['status_field']} option").get(policy["default_status"])
    if option is None:
        raise Unreconcilable(f"{policy['status_field']} has no option {policy['default_status']!r}")
    return status["id"], option["id"]


def set_default_status(api, live, policy, item_id):
    field_id, option_id = status_option_id(live, policy)
    value = {"singleSelectOptionId": option_id}
    api(SET_STATUS, {"input": {"projectId": live["id"], "itemId": item_id, "fieldId": field_id, "value": value}})


def owned_by(item, repository, owner):
    linked = (item.get("content") or {}).get("repository")
    return bool(linked) and linked["name"] == repository and same_login(linked["owner"]["login"], owner)


def item_changes(declaration, live):
    policy = declaration["items"]
    owned = {
        item["content"]["id"]: item
        for item in live["items"]
        if owned_by(item, policy["repository"], live["repository_owner"])
    }
    status = policy["status_field"]
    default = policy["default_status"]
    changes = []
    for issue in sorted(live["issues"], key=lambda issue: issue["number"]):
        item = owned.get(issue["id"])
        if item is None:

            def write(api, issue=issue):
                added = api(ADD_ITEM, {"input": {"projectId": live["id"], "contentId": issue["id"]}, "status": status})
                item = added["addProjectV2ItemById"]["item"]
                if not (item.get("status") or {}).get("name"):
                    set_default_status(api, live, policy, item["id"])

            detail = f"no item -> add, {status} {shown(default)} when empty"
            changes.append(Change(f"issue #{issue['number']}", detail, write))
        elif not (item.get("status") or {}).get("name"):

            def fill_status(api, item=item):
                set_default_status(api, live, policy, item["id"])

            changes.append(Change(f"issue #{issue['number']}", f"{status} empty -> {shown(default)}", fill_status))
    return changes


STAGES = (project_changes, field_changes, view_changes, repository_changes, workflow_changes, item_changes)


def report(heading, changes):
    print(heading)
    for change in changes:
        print(f"  - {change.subject}: {change.detail}")


def reconcile(declaration, mode, owner, api=gh_graphql):
    title = declaration["project"]["title"]
    owner_id, number = locate(api, owner, title)
    if number is None and mode != "create":
        print(
            f"board {owner}/{title}: missing -> create, or the token cannot list {owner}'s projects; "
            "only the create mode makes a project, apply never does"
        )
        return DRIFT if mode == "plan" else FAILED
    if number is None:
        created = api(CREATE_PROJECT, {"input": {"ownerId": owner_id, "title": title}})
        number = created["createProjectV2"]["projectV2"]["number"]
        print(f"board {owner}/{title}: created as project {number}")
    heading = f"board {owner}/{title} (project {number})"
    live = read(api, owner, number, declaration)
    found = []
    for stage in STAGES:
        changes = stage(declaration, live)
        found.extend(changes)
        writes = [change for change in changes if change.write]
        if mode in WRITING_MODES and writes:
            for change in writes:
                change.write(api)
            live = read(api, owner, number, declaration)
    if not found:
        print(f"{heading}: no drift")
        return NO_DRIFT
    written = sum(1 for change in found if change.write)
    report(f"{heading}: drift, {written} to write, {len(found) - written} {NOT_SETTABLE}", found)
    if mode == "plan":
        return DRIFT
    print(f"{heading}: applied {written} writes")
    if len(found) > written:
        print(f"{heading}: {len(found) - written} {NOT_SETTABLE} remain, so plan exits {DRIFT} until fixed by hand")
    return NO_DRIFT


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else "plan"
    if len(sys.argv) > 2 or mode not in MODES:
        print("usage: [BOARD_OWNER=org] reconcile.py [plan|apply|create]", file=sys.stderr)
        return FAILED
    try:
        declaration = json.loads(DECLARATION.read_text())
        owner = os.environ.get("BOARD_OWNER") or declaration["owner"]
        return reconcile(declaration, mode, owner)
    except (OSError, json.JSONDecodeError, KeyError, ApiFailure, Unreconcilable) as error:
        print(f"Board reconciler failed: {error}", file=sys.stderr)
        return FAILED


if __name__ == "__main__":
    sys.exit(main())
