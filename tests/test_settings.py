"""One settings file: overrides reach every reader; typos are caught."""

from pathlib import Path

import pytest

from labjack_photometry_gui.analysis import config as C
from labjack_photometry_gui.analysis import events as E


def test_repo_settings_file_loads_and_matches_code_defaults_for_filters():
    cfg = C.load_analysis_config(C.DEFAULT_SETTINGS_FILE)
    assert cfg.events == C.EventConfig()
    assert cfg.demodulation == C.DemodulationConfig()
    assert cfg.rig.carriers_hz == C.RigConfig().carriers_hz
    assert cfg.rig.decoding_channels == C.RigConfig().decoding_channels


def test_override_file_changes_only_what_it_names(tmp_path: Path):
    p = tmp_path / "s.yaml"
    p.write_text("output:\n  photometry_root: 'X:\\Lab'\nevents:\n  min_pulse_s: 0.002\n"
                 "cohort:\n  animals: [PS200]\n", encoding="utf-8")
    cfg = C.load_analysis_config(p)
    assert cfg.output.photometry_root == "X:\\Lab"
    assert cfg.output.session_dir("PS200_20270101_090000") == Path(
        "X:\\Lab", "sessions", "PS200", "20270101", "PS200_20270101_090000")
    assert cfg.output.lick_regressed_dir("20270101") == Path("X:\\Lab", "decoding", "20270101", "lick_regressed")
    assert cfg.events.min_pulse_s == 0.002 and cfg.events.sync_gap_s == C.EventConfig().sync_gap_s
    assert cfg.cohort.animals == ("PS200",)
    assert cfg.output.behavior_root == C.OutputConfig().behavior_root


def test_misspelt_setting_is_an_error(tmp_path: Path):
    p = tmp_path / "s.yaml"
    p.write_text("events:\n  min_pulse: 0.002\n", encoding="utf-8")
    with pytest.raises(ValueError, match="min_pulse"):
        C.load_analysis_config(p)
    p.write_text("event:\n  min_pulse_s: 0.002\n", encoding="utf-8")
    with pytest.raises(ValueError, match="event"):
        C.load_analysis_config(p)


def test_environment_variable_selects_settings_file(tmp_path: Path, monkeypatch):
    p = tmp_path / "s.yaml"
    p.write_text("output:\n  photometry_root: 'Y:\\Test'\n", encoding="utf-8")
    monkeypatch.setenv(C.SETTINGS_ENV, str(p))
    assert C.settings_path() == p
    assert C.settings().output.photometry_root == "Y:\\Test"
    monkeypatch.setenv(C.SETTINGS_ENV, str(tmp_path / "missing.yaml"))
    with pytest.raises(FileNotFoundError):
        C.settings()
    monkeypatch.delenv(C.SETTINGS_ENV)
    assert C.settings_path() == C.DEFAULT_SETTINGS_FILE


def test_event_filter_constants_come_from_settings():
    cfg = C.settings()
    assert E.MIN_PULSE_S == cfg.events.min_pulse_s
    assert E.SYNC_GAP_S == cfg.events.sync_gap_s
    assert E.EDGE_GUARD_S == cfg.events.edge_guard_s
    assert E.STROBE_SETTLE_S == cfg.events.strobe_settle_s


def test_demodulation_cache_key_ignores_non_demodulation_settings(tmp_path: Path):
    """Adding path/cohort settings must not invalidate cached demodulations."""
    from dataclasses import asdict

    a = C.load_analysis_config(None)
    p = tmp_path / "s.yaml"
    p.write_text("output:\n  photometry_root: 'Z:\\'\ncohort:\n  animals: [A]\n", encoding="utf-8")
    b = C.load_analysis_config(p)
    assert asdict(a.demodulation) == asdict(b.demodulation)
