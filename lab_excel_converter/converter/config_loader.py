"""Configuration loader resolving Windows-safe pathlib paths from pipeline_config.json."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

DEFAULT_CONFIG_PATH = Path(__file__).resolve().parent.parent / "config" / "pipeline_config.json"


@dataclass(frozen=True)
class PipelineConfig:
    """Resolved workspace configuration for AERMET, AERMAP, converter, and verifier."""

    workspace_root: Path
    raw: dict[str, Any]

    def resolve(self, rel_path: str) -> Path:
        return (self.workspace_root / rel_path).resolve()

    @property
    def aermet_exe(self) -> Path:
        return self.resolve(self.raw["aermet"]["executable_rel"])

    @property
    def aermet_working_dir(self) -> Path:
        return self.resolve(self.raw["aermet"]["working_dir_rel"])

    @property
    def aermet_test_cases_dir(self) -> Path:
        return self.resolve(self.raw["aermet"]["test_cases_dir_rel"])

    @property
    def aermet_user_guide_dir(self) -> Path:
        return self.resolve(self.raw["aermet"]["user_guide_dir_rel"])

    @property
    def aermet_logs_dir(self) -> Path:
        return self.resolve(self.raw["aermet"]["logs_dir_rel"])

    @property
    def aermet_timeout(self) -> int:
        return int(self.raw["aermet"].get("timeout_seconds", 120))

    @property
    def aermap_exe(self) -> Path:
        return self.resolve(self.raw["aermap"]["executable_rel"])

    @property
    def aermap_working_dir(self) -> Path:
        return self.resolve(self.raw["aermap"]["working_dir_rel"])

    @property
    def aermap_terrain_data_dir(self) -> Path:
        return self.resolve(self.raw["aermap"].get("terrain_data_dir_rel", "AERMAP/terrain_data"))

    @property
    def aermap_default_dem(self) -> Path:
        return self.resolve(
            self.raw["aermap"].get("default_dem_rel", "AERMAP/terrain_data/rasters_COP30/output_hh.tif")
        )

    @property
    def aermap_test_cases_dir(self) -> Path:
        return self.resolve(self.raw["aermap"]["test_cases_dir_rel"])

    @property
    def aermap_user_guide_dir(self) -> Path:
        return self.resolve(self.raw["aermap"]["user_guide_dir_rel"])

    @property
    def aermap_logs_dir(self) -> Path:
        return self.resolve(self.raw["aermap"]["logs_dir_rel"])

    @property
    def aermap_timeout(self) -> int:
        return int(self.raw["aermap"].get("timeout_seconds", 180))

    @property
    def aermod_exe(self) -> Path:
        return self.resolve(self.raw.get("aermod", {}).get("executable_rel", "AERMOD/executable/aermod.exe"))

    @property
    def aermod_working_dir(self) -> Path:
        return self.resolve(self.raw.get("aermod", {}).get("working_dir_rel", "AERMOD/working"))

    @property
    def aermod_test_cases_dir(self) -> Path:
        return self.resolve(self.raw.get("aermod", {}).get("test_cases_dir_rel", "AERMOD/test_cases"))

    @property
    def aermod_user_guide_dir(self) -> Path:
        return self.resolve(self.raw.get("aermod", {}).get("user_guide_dir_rel", "AERMOD/user_guide"))

    @property
    def aermod_sample_instructions_dir(self) -> Path:
        return self.resolve(
            self.raw.get("aermod", {}).get("sample_run_instructions_dir_rel", "AERMOD/sample_run_instructions")
        )

    @property
    def aermod_logs_dir(self) -> Path:
        return self.resolve(self.raw.get("aermod", {}).get("logs_dir_rel", "logs/aermod"))

    @property
    def aermod_timeout(self) -> int:
        return int(self.raw.get("aermod", {}).get("timeout_seconds", 180))

    @property
    def aliases_path(self) -> Path:
        return self.resolve(self.raw["converter"]["aliases_rel"])

    @property
    def templates_path(self) -> Path:
        return self.resolve(self.raw["converter"]["templates_rel"])

    @property
    def semantic_model_dir(self) -> Path:
        return self.resolve(self.raw["converter"]["semantic_model_dir_rel"])

    @property
    def isolation_forest_model_path(self) -> Path:
        return self.resolve(self.raw["converter"]["isolation_forest_model_rel"])

    @property
    def isolation_forest_features_path(self) -> Path:
        return self.resolve(self.raw["converter"]["isolation_forest_features_rel"])

    @property
    def output_sfc_dir(self) -> Path:
        return self.resolve(self.raw["converter"]["output_sfc_rel"])

    @property
    def output_plc_dir(self) -> Path:
        return self.resolve(self.raw["converter"]["output_plc_rel"])

    @property
    def output_aermap_dir(self) -> Path:
        return self.resolve(self.raw["converter"]["output_aermap_rel"])

    @property
    def output_aermod_dir(self) -> Path:
        return self.resolve(self.raw["converter"].get("output_aermod_rel", "lab_excel_converter/output/generated_aermod"))

    @property
    def logs_dir(self) -> Path:
        return self.resolve(self.raw["converter"]["logs_dir_rel"])

    @property
    def verifier_root(self) -> Path:
        return self.resolve(self.raw["verifier"]["root_rel"])

    @property
    def verifier_reports_dir(self) -> Path:
        return self.resolve(self.raw["verifier"]["reports_dir_rel"])


def load_pipeline_config(
    config_path: Path | None = None,
    workspace_root: Path | None = None,
) -> PipelineConfig:
    """Load pipeline_config.json and resolve paths relative to workspace_root."""
    cfg_file = config_path or DEFAULT_CONFIG_PATH
    raw = json.loads(cfg_file.read_text(encoding="utf-8"))
    root = workspace_root or cfg_file.resolve().parent.parent.parent
    return PipelineConfig(workspace_root=root, raw=raw)
