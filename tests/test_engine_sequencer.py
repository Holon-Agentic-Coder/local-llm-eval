from local_llm_eval.engines.registry import ENGINES, Engine
from local_llm_eval.engines.sequencer import (
    ABSENT,
    PROCESS,
    RUNNING,
    Outcome,
    engine_state,
    interference,
    run_sequentially,
)

TEST_ENGINES = (
    Engine("ollama", ("ollama serve",), "http://x/api/version", "http://x/api/ps"),
    Engine("omlx", ("omlx",)),
    Engine("vmlx", ("vmlx",)),
)


def no_processes(pattern):
    return []


def no_http(url):
    raise OSError("unreachable")


def processes_containing(*names):
    def find(pattern):
        return ["4242"] if any(name in pattern for name in names) else []

    return find


def http_serving(*urls):
    def get(url):
        if url in urls:
            return {}
        raise OSError("unreachable")

    return get


def record_runner(order):
    def run(engine):
        order.append(engine.name)
        return Outcome(engine.name, "ran", "")

    return run


def test_engine_names_are_unique_and_ollama_knows_its_endpoints():
    names = [engine.name for engine in ENGINES]
    assert len(names) == len(set(names))
    ollama = next(engine for engine in ENGINES if engine.name == "ollama")
    assert ollama.status_url and ollama.loaded_url and ollama.hint


def test_a_serving_endpoint_is_running_and_a_bare_process_is_process():
    assert engine_state(TEST_ENGINES[0], no_processes, http_serving("http://x/api/version")) == RUNNING
    assert engine_state(TEST_ENGINES[1], processes_containing("omlx"), no_http) == PROCESS
    assert engine_state(TEST_ENGINES[2], no_processes, no_http) == ABSENT


def test_interference_names_every_other_engine_that_is_present():
    found = interference(
        TEST_ENGINES[0], TEST_ENGINES, processes_containing("omlx"), http_serving("http://x/api/version")
    )
    assert found == [("omlx", PROCESS)]


def test_engines_run_one_at_a_time_in_the_requested_order():
    order = []
    outcomes = run_sequentially(["omlx", "ollama"], record_runner(order), TEST_ENGINES, no_processes, no_http)
    assert order == ["omlx", "ollama"]
    assert all(outcome.status == "ran" for outcome in outcomes)


def test_a_turn_is_refused_while_another_engine_is_present():
    order = []
    outcomes = run_sequentially(["ollama"], record_runner(order), TEST_ENGINES, processes_containing("omlx"), no_http)
    assert order == []
    assert outcomes[0].status == "refused" and "omlx (process)" in outcomes[0].detail


def test_wait_polls_until_the_host_is_quiet():
    order = []
    state = {"busy": True}

    def find(pattern):
        return ["1"] if state["busy"] and "omlx" in pattern else []

    def sleep(_seconds):
        state["busy"] = False

    outcomes = run_sequentially(
        ["ollama"], record_runner(order), TEST_ENGINES, find, no_http, wait_s=30.0, poll_s=5.0, sleep=sleep
    )
    assert order == ["ollama"] and outcomes[0].status == "ran"


def test_wait_gives_up_and_refuses_while_the_host_stays_busy():
    outcomes = run_sequentially(
        ["ollama"],
        record_runner([]),
        TEST_ENGINES,
        processes_containing("vmlx"),
        no_http,
        wait_s=10.0,
        poll_s=5.0,
        sleep=lambda _seconds: None,
        monotonic=_monotonic(0.0, 100.0),
    )
    assert outcomes[0].status == "refused" and "vmlx" in outcomes[0].detail


def _monotonic(start, end):
    values = iter([start, end])
    return lambda: next(values, end)


def test_an_unknown_engine_is_refused_without_touching_the_host():
    outcomes = run_sequentially(["nvidia"], record_runner([]), TEST_ENGINES, no_processes, no_http)
    assert outcomes[0].status == "refused" and "unknown engine" in outcomes[0].detail
