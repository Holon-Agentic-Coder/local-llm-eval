import argparse
import importlib.util
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "probe_prefill.py"
SPEC = importlib.util.spec_from_file_location("probe_prefill", SCRIPT)
assert SPEC and SPEC.loader
probe = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(probe)


def test_build_prompt_reaches_target_and_stays_random():
    prompt = probe.build_prompt(4096, seed=1)
    assert len(prompt.split()) >= 4096 / probe.TOKENS_PER_RANDOM_WORD
    assert probe.build_prompt(4096, seed=1) == prompt
    assert probe.build_prompt(4096, seed=2) != prompt


def test_build_prompt_distinct_seeds_do_not_collide():
    assert probe.build_prompt(1024, seed=10) != probe.build_prompt(1024, seed=11)


def test_fit_separates_fixed_cost_from_per_token_cost():
    samples = [(100, 0.5 + 0.002 * 100), (200, 0.5 + 0.002 * 200), (400, 0.5 + 0.002 * 400)]
    fixed, per_token = probe.fit_fixed_and_per_token(samples)
    assert fixed == pytest.approx(0.5, abs=1e-9)
    assert per_token == pytest.approx(0.002, abs=1e-9)


def test_fit_ignores_repeat_noise_at_the_same_length():
    samples = [(100, 0.4), (100, 0.6), (200, 0.6), (200, 0.8)]
    fixed, per_token = probe.fit_fixed_and_per_token(samples)
    assert fixed == pytest.approx(0.3, abs=1e-9)
    assert per_token == pytest.approx(0.002, abs=1e-9)


def test_parse_lengths_accepts_csv():
    assert probe.parse_lengths("4096, 16384") == [4096, 16384]


def test_parse_lengths_rejects_empty():
    with pytest.raises(argparse.ArgumentTypeError):
        probe.parse_lengths("  ")
