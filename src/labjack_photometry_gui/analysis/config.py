"""All analysis settings, in one place.

Every setting has a default here.  The lab's values live in one human-editable
file, ``config/analysis.yaml`` (in the repository), which overrides these
defaults; a setting missing from the file keeps its default.  To try other
settings without editing that file, point the environment variable
``PHOTOMETRY_SETTINGS`` at another YAML file (or pass ``--settings`` to the
``photometry`` command).

Code reads settings through :func:`settings`, never by re-typing a value, so a
change in the file reaches every command and script that uses it::

    from labjack_photometry_gui.analysis.config import settings
    root = settings().output.photometry_root
"""

from __future__ import annotations

import os
from dataclasses import asdict, dataclass, field, fields
from functools import cache
from pathlib import Path
from typing import Any

import yaml

#: Repository checkout this package was installed from (editable install).
REPO_ROOT = Path(__file__).resolve().parents[3]
#: The lab's settings file.
DEFAULT_SETTINGS_FILE = REPO_ROOT / "config" / "analysis.yaml"
#: Environment variable naming an alternative settings file.
SETTINGS_ENV = "PHOTOMETRY_SETTINGS"


@dataclass(frozen=True)
class DemodulationConfig:
    method: str = "spectrogram"
    target_rate_hz: float = 50.0
    nearest_bins: int = 2
    min_carrier_separation_bins: float = 8.0
    lockin_lowpass_hz: float = 4.0
    # Robust-z threshold for removing single-sample electrical spikes from the
    # raw detector trace before demodulation (0 disables). See
    # docs/analysis_decisions.md, "Left-detector electrical spikes".
    despike_z: float = 10.0


@dataclass(frozen=True)
class NormalizationConfig:
    methods: tuple[str, ...] = ("rolling_f", "rolling_dff", "zscore")
    window_s: float = 60.0
    dff_percentile: float = 50.0


@dataclass(frozen=True)
class AlignmentConfig:
    pre_s: float = 2.0
    post_s: float = 5.0
    baseline_s: tuple[float, float] = (-2.0, -0.5)
    events: tuple[str, ...] = ("cue", "reward", "first_lick_after_reward", "lick")


@dataclass(frozen=True)
class BehaviorConfig:
    response_window_s: float = 3.0
    lick_free_s: float = 2.0
    raster_pre_s: float = 12.0
    raster_post_s: float = 5.0


@dataclass(frozen=True)
class EventConfig:
    """Rules for turning the digital lines into events (``events.py``)."""

    # Pulses shorter than this are acquisition glitches, not events (0.1.4).
    min_pulse_s: float = 0.001
    # A gap in the Sync train longer than this splits the behavior session (0.1.8).
    sync_gap_s: float = 5.0
    # Edges this close to the first sample are recording-start artefacts.
    edge_guard_s: float = 0.05
    # Position bits are read this long after the strobe edge.
    strobe_settle_s: float = 0.005


@dataclass(frozen=True)
class RigConfig:
    """What the rig records: sample rate, detector channels and their carriers."""

    # Used only when an H5 does not store its own sample rate.
    sample_rate_hz: float = 5000.0
    # Detector channel -> LED carrier (Hz). Order = row order in the QC figures.
    carriers_hz: dict[str, float] = field(default_factory=lambda: {
        "L_470_detect": 211.0, "R_470_detect": 211.0,
        "L_565_detect": 331.0, "R_565_detect": 331.0,
    })
    # Channel order used to build decoding features (changing it changes results).
    decoding_channels: tuple[str, ...] = (
        "L_470_detect", "L_565_detect", "R_470_detect", "R_565_detect",
    )
    # Wavelength -> sensor name, for figure labels.
    sensors: dict[str, str] = field(default_factory=lambda: {"470": "GCaMP", "565": "rdLight"})


@dataclass(frozen=True)
class CohortConfig:
    """The animals being run and the daily-workflow choices."""

    animals: tuple[str, ...] = ("PS135", "PS136", "PS137")
    animal_colors: dict[str, str] = field(default_factory=lambda: {
        "PS135": "#1f77b4", "PS136": "#d62728", "PS137": "#2ca02c",
    })
    # Excitation/gain note stored with each session unless --power-note is given.
    default_power_note: str = ""
    # Recordings smaller than this are tests/false starts: left out of summaries.
    summary_min_mb: float = 50.0
    # Recordings smaller than this (~20 min sessions) are not decoded:
    # too few position blocks for leave-blocks-out cross-validation.
    decode_min_mb: float = 300.0
    # Per-session start (minutes) for decoding, e.g. when lick detection failed early.
    decode_from_min: dict[str, float] = field(default_factory=lambda: {"PS136_20261221_133126": 53.0})


@dataclass(frozen=True)
class OutputConfig:
    """Where files live: the server folders and the rig computer's local folders."""

    # Server: analysis outputs (data/, sessions/, decoding/, summary/, qc/, decks).
    photometry_root: str = r"N:\MICROSCOPE\Priya\Photometry"
    # Server: behavior-GUI logs (one folder per session with events.csv).
    behavior_root: str = r"N:\MICROSCOPE\Priya\Behavior_logs\GB219"
    # Server: archived camera recordings, <camera_root>\<YYYYMMDD>\<animal>\.
    camera_root: str = r"N:\MICROSCOPE\Priya\Behavior_cameras\photometry"
    # Rig computer: where the GUI saves H5 files.
    local_data_dir: str = r"C:\Users\SabatiniLab\data"
    # Rig computer: where Bonsai saves camera files.
    local_camera_dir: str = r"C:\camera"
    # Rig computer: local copies of archive verification logs and camera QC.
    local_records_dir: str = r"C:\Users\SabatiniLab\data\archive_records"
    cache_subdir: str = "derived_cache"
    dpi: int = 160

    # -- derived locations (never configured separately) -------------------
    @property
    def data_dir(self) -> Path:
        return Path(self.photometry_root) / "data"

    @property
    def sessions_dir(self) -> Path:
        return Path(self.photometry_root) / "sessions"

    @property
    def decoding_dir(self) -> Path:
        return Path(self.photometry_root) / "decoding"

    @property
    def summary_dir(self) -> Path:
        return Path(self.photometry_root) / "summary"

    @property
    def qc_dir(self) -> Path:
        return Path(self.photometry_root) / "qc"

    @property
    def notes_file(self) -> Path:
        return Path(self.photometry_root) / "experiment_notes.md"

    def session_dir(self, stem: str) -> Path:
        """``sessions/<animal>/<YYYYMMDD>/<stem>`` for an H5 stem like PS135_20261224_110539."""
        animal, date = stem.split("_")[:2]
        return self.sessions_dir / animal / date / stem

    def lick_regressed_dir(self, date: str) -> Path:
        return self.decoding_dir / date / "lick_regressed"


@dataclass(frozen=True)
class AnalysisConfig:
    schema_version: int = 1
    demodulation: DemodulationConfig = field(default_factory=DemodulationConfig)
    normalization: NormalizationConfig = field(default_factory=NormalizationConfig)
    alignment: AlignmentConfig = field(default_factory=AlignmentConfig)
    behavior: BehaviorConfig = field(default_factory=BehaviorConfig)
    events: EventConfig = field(default_factory=EventConfig)
    rig: RigConfig = field(default_factory=RigConfig)
    cohort: CohortConfig = field(default_factory=CohortConfig)
    output: OutputConfig = field(default_factory=OutputConfig)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


_SECTIONS = {
    "demodulation": DemodulationConfig,
    "normalization": NormalizationConfig,
    "alignment": AlignmentConfig,
    "behavior": BehaviorConfig,
    "events": EventConfig,
    "rig": RigConfig,
    "cohort": CohortConfig,
    "output": OutputConfig,
}
_TUPLE_KEYS = ("methods", "baseline_s", "events", "decoding_channels", "animals")


def _section(cls, values: dict[str, Any] | None, name: str = ""):
    values = dict(values or {})
    known = {f.name for f in fields(cls)}
    unknown = sorted(set(values) - known)
    if unknown:
        raise ValueError(
            f"Unknown setting(s) {unknown} in section '{name or cls.__name__}'. "
            f"Known settings: {sorted(known)}"
        )
    for key in _TUPLE_KEYS:
        if key in values and values[key] is not None:
            values[key] = tuple(values[key])
    return cls(**values)


def load_analysis_config(path: str | Path | None = None) -> AnalysisConfig:
    """Load a YAML settings file, applying the defaults above to omitted settings."""
    raw: dict[str, Any] = {}
    if path is not None:
        with Path(path).open(encoding="utf-8") as handle:
            raw = yaml.safe_load(handle) or {}
    unknown = sorted(set(raw) - set(_SECTIONS) - {"schema_version"})
    if unknown:
        raise ValueError(f"Unknown section(s) {unknown} in {path}. Known: {sorted(_SECTIONS)}")
    return AnalysisConfig(
        schema_version=int(raw.get("schema_version", 1)),
        **{name: _section(cls, raw.get(name), name) for name, cls in _SECTIONS.items()},
    )


def settings_path() -> Path | None:
    """The settings file in use: $PHOTOMETRY_SETTINGS, else config/analysis.yaml if present."""
    env = os.environ.get(SETTINGS_ENV)
    if env:
        path = Path(env)
        if not path.is_file():
            raise FileNotFoundError(f"{SETTINGS_ENV} points to a missing file: {path}")
        return path
    return DEFAULT_SETTINGS_FILE if DEFAULT_SETTINGS_FILE.is_file() else None


@cache
def _load_cached(path: str | None) -> AnalysisConfig:
    return load_analysis_config(path)


def settings() -> AnalysisConfig:
    """The lab's current settings (file values over code defaults), loaded once per file."""
    path = settings_path()
    return _load_cached(None if path is None else str(path))
