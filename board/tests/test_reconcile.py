import copy
import importlib.util
import json
import os
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
FIXTURES = HERE / "fixtures"
SCRIPT = HERE.parent / "reconcile.py"
SPEC = importlib.util.spec_from_file_location("reconcile", SCRIPT)
assert SPEC and SPEC.loader
reconcile = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(reconcile)
DECLARATION = json.loads(reconcile.DECLARATION.read_text())
OWNER = DECLARATION["owner"]
RECORDED = {"Owner": "owner.json", "Board": "live_board.json", "Items": "items.json", "Issues": "issues.json"}
MUTATION_RESPONSES = {
    "CreateProject": {"createProjectV2": {"projectV2": {"number": 1}}},
    "CreateView": {"createProjectV2View": {"projectV2View": {"id": "PVTV_recorded"}}},
    "AddItem": {"addProjectV2ItemById": {"item": {"id": "PVTI_added", "status": None}}},
    "Repository": {"repository": {"id": "R_recorded"}},
}
NEW_ISSUE = {"id": "I_recorded_new", "number": 99}


def recorded():
    return {name: json.loads((FIXTURES / fixture).read_text()) for name, fixture in RECORDED.items()}


class RecordedApi:
    def __init__(self, live=None, responses=None):
        self.live = live or recorded()
        self.responses = {**MUTATION_RESPONSES, **(responses or {})}
        self.calls = []

    def __call__(self, query, variables):
        name = reconcile.operation(query)
        self.calls.append((name, variables))
        if name in self.live:
            return copy.deepcopy(self.live[name])
        return copy.deepcopy(self.responses.get(name, {}))

    def writes(self):
        return [(name, variables) for name, variables in self.calls if name not in self.live and name != "Repository"]

    def named(self, operation):
        return [variables for name, variables in self.writes() if name == operation]


def project(live):
    return live["Board"]["organization"]["projectV2"]


def field(live, name):
    return next(node for node in project(live)["fields"]["nodes"] if node["name"] == name)


def view(live, name):
    return next(node for node in project(live)["views"]["nodes"] if node["name"] == name)


def items(live):
    return live["Items"]["organization"]["projectV2"]["items"]["nodes"]


def issue_items(live):
    return [item for item in items(live) if item.get("content")]


def run(live, mode, declaration=None, responses=None):
    api = RecordedApi(live, responses)
    return reconcile.reconcile(declaration or DECLARATION, mode, OWNER, api), api


def with_new_issue():
    live = recorded()
    live["Issues"]["repository"]["issues"]["nodes"].append(NEW_ISSUE)
    return live


def with_status(live, number, status):
    item = next(item for item in issue_items(live) if item["content"]["number"] == number)
    item["status"] = status
    return item


def test_the_declaration_reads_back_from_the_live_board_without_drift(capsys):
    result, api = run(recorded(), "plan")
    assert result == reconcile.NO_DRIFT
    assert api.writes() == []
    assert ": no drift" in capsys.readouterr().out


def test_apply_on_an_unchanged_board_writes_nothing_and_says_so(capsys):
    result, api = run(recorded(), "apply")
    assert result == reconcile.NO_DRIFT
    assert api.writes() == []
    assert ": no drift" in capsys.readouterr().out


def test_open_issue_without_an_item_is_drift_in_plan_mode_without_writing(capsys):
    result, api = run(with_new_issue(), "plan")
    assert result == reconcile.DRIFT
    assert api.writes() == []
    assert 'issue #99: no item -> add, Status "Backlog" when empty' in capsys.readouterr().out


def test_apply_adds_the_missing_item_and_writes_the_default_status():
    live = with_new_issue()
    result, api = run(live, "apply")
    status = field(live, "Status")
    backlog = next(option["id"] for option in status["options"] if option["name"] == "Backlog")
    assert result == reconcile.NO_DRIFT
    assert api.named("AddItem") == [
        {"input": {"projectId": project(live)["id"], "contentId": NEW_ISSUE["id"]}, "status": "Status"}
    ]
    assert api.named("SetStatus") == [
        {
            "input": {
                "projectId": project(live)["id"],
                "itemId": "PVTI_added",
                "fieldId": status["id"],
                "value": {"singleSelectOptionId": backlog},
            }
        }
    ]


def test_an_added_item_already_given_a_status_by_the_project_workflow_keeps_it():
    added = {"addProjectV2ItemById": {"item": {"id": "PVTI_added", "status": {"name": "Ready"}}}}
    result, api = run(with_new_issue(), "apply", responses={"AddItem": added})
    assert result == reconcile.NO_DRIFT
    assert len(api.named("AddItem")) == 1
    assert api.named("SetStatus") == []


def test_status_chosen_by_a_person_is_never_overwritten():
    live = recorded()
    for item in issue_items(live):
        item["status"] = {"name": "In review"}
    result, api = run(live, "apply")
    assert result == reconcile.NO_DRIFT
    assert api.writes() == []


def test_only_an_empty_status_is_written():
    live = recorded()
    emptied = with_status(live, 3, None)
    result, api = run(live, "apply")
    assert result == reconcile.NO_DRIFT
    assert [write["input"]["itemId"] for write in api.named("SetStatus")] == [emptied["id"]]


def test_an_archived_item_counts_as_the_issue_being_present():
    assert "archivedStates: [ARCHIVED, NOT_ARCHIVED]" in reconcile.ITEMS
    assert "isArchived" not in reconcile.ITEMS


def test_closed_issues_and_other_repositories_are_left_alone():
    live = recorded()
    for item in issue_items(live):
        item["status"] = None
    open_numbers = {issue["number"] for issue in live["Issues"]["repository"]["issues"]["nodes"]}
    result, _api = run(live, "plan")
    assert result == reconcile.DRIFT
    live_items = {item["id"]: item["content"]["number"] for item in issue_items(live)}
    _, applied = run(live, "apply")
    written = {live_items[write["input"]["itemId"]] for write in applied.named("SetStatus")}
    assert written == open_numbers


def test_a_field_whose_type_changed_is_reported_and_never_recreated(capsys):
    live = recorded()
    field(live, "Priority")["dataType"] = "NUMBER"
    result, api = run(live, "apply")
    assert result == reconcile.NO_DRIFT
    assert api.writes() == []
    assert "field Priority: type NUMBER -> TEXT (not settable" in capsys.readouterr().out


def test_the_reconciler_has_no_destructive_mutation():
    source = SCRIPT.read_text()
    destructive = re.findall(r"\b(delete\w*|unlink\w*|clear\w*|archive\w*ProjectV2\w*|copyProjectV2)\s*\(", source)
    assert destructive == []


def test_a_missing_custom_field_is_created_with_its_options():
    live = recorded()
    nodes = project(live)["fields"]["nodes"]
    nodes.remove(field(live, "Size"))
    result, api = run(live, "apply")
    size = next(entry for entry in DECLARATION["fields"] if entry["name"] == "Size")
    assert result == reconcile.NO_DRIFT
    assert api.named("CreateField") == [
        {
            "input": {
                "projectId": project(live)["id"],
                "name": "Size",
                "dataType": "SINGLE_SELECT",
                "singleSelectOptions": size["options"],
            }
        }
    ]


def test_a_missing_built_in_field_is_reported_not_created(capsys):
    live = recorded()
    project(live)["fields"]["nodes"].remove(field(live, "Milestone"))
    result, api = run(live, "apply")
    assert result == reconcile.NO_DRIFT
    assert api.writes() == []
    assert "field Milestone: missing -> create MILESTONE (not settable" in capsys.readouterr().out


def test_a_missing_option_is_added_and_every_live_option_keeps_its_id():
    live = recorded()
    status = field(live, "Status")
    review = next(option for option in status["options"] if option["name"] == "In review")
    status["options"].remove(review)
    status["options"].append({"id": "undeclared", "name": "Blocked", "color": "RED", "description": ""})
    result, api = run(live, "apply")
    sent = api.named("UpdateField")[0]["input"]["singleSelectOptions"]
    assert result == reconcile.NO_DRIFT
    assert [option["name"] for option in sent] == ["Backlog", "Ready", "In progress", "In review", "Done", "Blocked"]
    assert {option["id"] for option in status["options"]} <= {option.get("id") for option in sent}
    assert "id" not in sent[3]


def test_an_option_colour_change_is_an_update_in_place(capsys):
    live = recorded()
    declared = field(recorded(), "Size")["options"][0]
    field(live, "Size")["options"][0]["color"] = "GRAY"
    _result, api = run(live, "apply")
    output = capsys.readouterr().out
    assert f'option "{declared["name"]}" color "GRAY" -> "{declared["color"]}"' in output
    assert "options [" not in output
    sent = api.named("UpdateField")[0]["input"]
    assert sent["fieldId"] == field(live, "Size")["id"]
    assert sent["singleSelectOptions"][0] == {**field(recorded(), "Size")["options"][0]}


def test_an_option_description_change_names_the_option_and_both_descriptions(capsys):
    live = recorded()
    ready = next(option for option in field(live, "Status")["options"] if option["name"] == "Ready")
    declared = ready["description"]
    ready["description"] = "changed by hand"
    result, _api = run(live, "plan")
    output = capsys.readouterr().out
    assert result == reconcile.DRIFT
    assert f'field Status: option "Ready" description "changed by hand" -> {json.dumps(declared)}, every live' in output
    assert "order" not in output


def test_a_missing_option_and_a_reordering_are_each_named(capsys):
    live = recorded()
    options = field(live, "Status")["options"]
    options.remove(next(option for option in options if option["name"] == "In review"))
    options.reverse()
    run(live, "plan")
    output = capsys.readouterr().out
    assert 'option "In review" missing -> add' in output
    assert 'order ["Done", "In progress", "Ready", "Backlog"] -> ["Backlog", "Ready", "In progress", "Done"]' in output


def test_apply_exits_no_drift_when_only_unsettable_drift_remains_while_plan_exits_drift(capsys):
    live = recorded()
    view(live, "Team items")["groupByFields"]["nodes"] = []
    planned, _ = run(live, "plan")
    capsys.readouterr()
    applied, api = run(live, "apply")
    output = capsys.readouterr().out
    assert (planned, applied) == (reconcile.DRIFT, reconcile.NO_DRIFT)
    assert api.writes() == []
    assert "applied 0 writes" in output
    assert "1 not settable: reported, never written remain, so plan exits 2 until fixed by hand" in output


def test_undeclared_fields_views_and_options_are_reported_and_kept(capsys):
    live = recorded()
    project(live)["fields"]["nodes"].append({"id": "PVTF_extra", "name": "Team", "dataType": "TEXT"})
    project(live)["views"]["nodes"].append({**view(live, "Roadmap"), "id": "PVTV_extra", "name": "View 1"})
    field(live, "Size")["options"].append({"id": "extra", "name": "XXL", "color": "RED", "description": ""})
    result, _api = run(live, "plan")
    output = capsys.readouterr().out
    assert result == reconcile.DRIFT
    assert "field Team: undeclared: kept, never removed" in output
    assert "view View 1: undeclared: kept, never removed" in output
    assert 'field Size: option "XXL" undeclared: kept, never removed' in output
    _, applied = run(live, "apply")
    assert applied.writes() == []


def test_view_filter_layout_and_visible_fields_are_updated_in_place():
    live = recorded()
    backlog = view(live, "My items")
    backlog["filter"] = None
    backlog["configuration"]["visibleFields"]["nodes"].pop()
    result, api = run(live, "apply")
    declared = next(entry for entry in DECLARATION["views"] if entry["name"] == "My items")
    ids = {node["name"]: node["id"] for node in project(live)["fields"]["nodes"]}
    assert result == reconcile.NO_DRIFT
    assert api.named("UpdateView") == [
        {
            "input": {
                "viewId": backlog["id"],
                "filter": declared["filter"],
                "configuration": {"visibleFieldIds": [ids[name] for name in declared["visible_fields"]]},
            }
        }
    ]
    assert api.named("CreateView") == []


def test_a_missing_view_is_created_then_filtered():
    live = recorded()
    project(live)["views"]["nodes"].remove(view(live, "My items"))
    result, api = run(live, "apply")
    assert result == reconcile.NO_DRIFT
    assert [entry["input"]["name"] for entry in api.named("CreateView")] == ["My items"]
    assert api.named("UpdateView") == [{"input": {"viewId": "PVTV_recorded", "filter": "assignee:@me"}}]


def test_grouping_differences_are_reported_and_not_written(capsys):
    live = recorded()
    view(live, "Team items")["groupByFields"]["nodes"] = []
    result, _api = run(live, "plan")
    assert result == reconcile.DRIFT
    assert 'view Team items: group_by [] -> ["Status"] (not settable' in capsys.readouterr().out
    _, applied = run(live, "apply")
    assert applied.writes() == []


def test_a_disabled_required_workflow_is_drift_that_is_never_written(capsys):
    live = recorded()
    auto_add = next(node for node in project(live)["workflows"]["nodes"] if node["name"] == "Auto-add to project")
    auto_add["enabled"] = False
    result, _api = run(live, "plan")
    assert result == reconcile.DRIFT
    assert "workflow Auto-add to project: enabled false -> true (not settable" in capsys.readouterr().out
    _, applied = run(live, "apply")
    assert applied.writes() == []


def test_a_missing_repository_link_is_linked():
    live = recorded()
    project(live)["repositories"]["nodes"] = []
    result, api = run(live, "apply")
    assert result == reconcile.NO_DRIFT
    assert api.named("LinkRepository") == [{"input": {"projectId": project(live)["id"], "repositoryId": "R_recorded"}}]


def test_a_repository_link_across_owners_is_reported_and_never_attempted(capsys):
    live = recorded()
    project(live)["repositories"]["nodes"] = []
    live["Issues"]["repository"]["issues"]["nodes"].append(NEW_ISSUE)
    api = RecordedApi(live)
    result = reconcile.reconcile(DECLARATION, "create", "scratch-owner", api)
    output = capsys.readouterr().out
    assert result == reconcile.NO_DRIFT
    assert api.named("LinkRepository") == []
    assert len(api.named("AddItem")) == 1
    assert f"repository {OWNER}/local-llm-eval: not linked -> link (not settable" in output
    assert "this board belongs to scratch-owner" in output


def test_owner_logins_differing_only_in_case_read_as_the_same_owner(capsys):
    declaration = copy.deepcopy(DECLARATION)
    declaration["owner"] = OWNER.lower()
    api = RecordedApi(recorded())
    result = reconcile.reconcile(declaration, "plan", OWNER.lower(), api)
    assert result == reconcile.NO_DRIFT
    assert "no drift" in capsys.readouterr().out


def test_a_board_owner_differing_only_in_case_still_links_the_repository(capsys):
    live = recorded()
    project(live)["repositories"]["nodes"] = []
    api = RecordedApi(live)
    result = reconcile.reconcile(DECLARATION, "apply", OWNER.lower(), api)
    assert result == reconcile.NO_DRIFT
    assert api.named("LinkRepository") == [{"input": {"projectId": project(live)["id"], "repositoryId": "R_recorded"}}]
    assert "this board belongs to" not in capsys.readouterr().out


def test_project_settings_are_updated_in_place():
    live = recorded()
    project(live)["public"] = False
    result, api = run(live, "apply")
    assert result == reconcile.NO_DRIFT
    assert api.named("UpdateProject") == [{"input": {"projectId": project(live)["id"], "public": True}}]


def test_a_missing_project_is_drift_in_plan_and_refused_by_apply(capsys):
    live = recorded()
    live["Owner"]["organization"]["projectsV2"]["nodes"] = []
    planned, plan_api = run(live, "plan")
    applied, apply_api = run(live, "apply")
    assert (planned, applied) == (reconcile.DRIFT, reconcile.FAILED)
    assert plan_api.writes() == apply_api.writes() == []
    assert "missing -> create, or the token cannot list" in capsys.readouterr().out


def test_create_mode_creates_a_missing_project_then_reconciles_it():
    live = recorded()
    live["Owner"]["organization"]["projectsV2"]["nodes"] = []
    result, api = run(live, "create")
    assert result == reconcile.NO_DRIFT
    owner_id = live["Owner"]["organization"]["id"]
    assert api.named("CreateProject") == [{"input": {"ownerId": owner_id, "title": DECLARATION["project"]["title"]}}]


def test_two_projects_with_the_declared_title_fail_the_run():
    live = recorded()
    nodes = live["Owner"]["organization"]["projectsV2"]["nodes"]
    nodes.append(dict(nodes[0], number=99))
    try:
        run(live, "plan")
    except reconcile.Unreconcilable as error:
        assert "projects titled" in str(error)
        return
    raise AssertionError("an ambiguous title must not pick a project")


def test_a_board_under_another_owner_still_reads_issues_and_links_from_the_declared_owner():
    api = RecordedApi()
    reconcile.reconcile(DECLARATION, "plan", "scratch-owner", api)
    board_reads = [variables["owner"] for name, variables in api.calls if name in ("Owner", "Board", "Items")]
    issue_reads = [variables["owner"] for name, variables in api.calls if name == "Issues"]
    assert board_reads and set(board_reads) == {"scratch-owner"}
    assert issue_reads and set(issue_reads) == {OWNER}


def test_items_are_read_across_pages():
    live = recorded()
    first, second = copy.deepcopy(live["Items"]), copy.deepcopy(live["Items"])
    nodes = items(live)
    first["organization"]["projectV2"]["items"] = {
        "pageInfo": {"hasNextPage": True, "endCursor": "page-2"},
        "nodes": nodes[:5],
    }
    second["organization"]["projectV2"]["items"] = {
        "pageInfo": {"hasNextPage": False, "endCursor": None},
        "nodes": nodes[5:],
    }
    pages = {None: first, "page-2": second}

    class PagedApi(RecordedApi):
        def __call__(self, query, variables):
            if reconcile.operation(query) == "Items":
                self.calls.append(("Items", variables))
                return copy.deepcopy(pages[variables["after"]])
            return super().__call__(query, variables)

    api = PagedApi(live)
    assert reconcile.reconcile(DECLARATION, "plan", OWNER, api) == reconcile.NO_DRIFT
    assert [variables["after"] for name, variables in api.calls if name == "Items"] == [None, "page-2"]


def test_a_board_hidden_from_the_token_fails_instead_of_reading_as_drift():
    live = recorded()
    live["Board"] = {"organization": {"projectV2": None}}
    try:
        run(live, "plan")
    except reconcile.ApiFailure as error:
        assert "the token cannot read it" in str(error)
        return
    raise AssertionError("a board the token cannot read must fail the run")


def record_gh(monkeypatch, live, mode="plan"):
    def recorded_run(command, input, **_):
        name = reconcile.operation(json.loads(input)["query"])
        if name not in live:
            return subprocess.CompletedProcess(command, 1, stdout="", stderr=f"unexpected {name}")
        return subprocess.CompletedProcess(command, 0, stdout=json.dumps({"data": live[name]}), stderr="")

    monkeypatch.setattr(reconcile.subprocess, "run", recorded_run)
    monkeypatch.setattr(reconcile.sys, "argv", ["reconcile.py", mode])
    monkeypatch.delenv("BOARD_OWNER", raising=False)


def test_main_exits_drift_on_a_missing_item(monkeypatch):
    record_gh(monkeypatch, with_new_issue())
    assert reconcile.main() == reconcile.DRIFT


def test_main_without_drift_exits_no_drift(monkeypatch):
    record_gh(monkeypatch, recorded())
    assert reconcile.main() == reconcile.NO_DRIFT


def test_main_fails_when_a_write_is_refused(monkeypatch, capsys):
    record_gh(monkeypatch, with_new_issue(), "apply")
    assert reconcile.main() == reconcile.FAILED
    assert "AddItem failed: unexpected AddItem" in capsys.readouterr().err


def test_graphql_errors_fail_the_read(monkeypatch, capsys):
    def erroring(command, **_):
        return subprocess.CompletedProcess(
            command, 0, stdout='{"errors": [{"type": "INSUFFICIENT_SCOPES"}]}', stderr=""
        )

    monkeypatch.setattr(reconcile.subprocess, "run", erroring)
    monkeypatch.setattr(reconcile.sys, "argv", ["reconcile.py"])
    assert reconcile.main() == reconcile.FAILED
    assert "INSUFFICIENT_SCOPES" in capsys.readouterr().err


def run_script(*arguments):
    environment = {key: value for key, value in os.environ.items() if key != "GH_TOKEN"}
    return subprocess.run(
        [sys.executable, "-I", str(SCRIPT), *arguments], check=False, capture_output=True, text=True, env=environment
    )


def test_unknown_mode_fails_before_any_read():
    result = run_script("destroy")
    assert result.returncode == reconcile.FAILED
    assert "usage:" in result.stderr


def test_extra_argument_fails_before_any_read():
    result = run_script("plan", "apply")
    assert result.returncode == reconcile.FAILED
    assert "usage:" in result.stderr
