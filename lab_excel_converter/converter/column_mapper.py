"""Column mapping module using exact match, aliases.json, and optional semantic similarity."""

from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np

logger = logging.getLogger(__name__)

_SentenceTransformer: Any = None
_st_util: Any = None
_ST_IMPORT_ERROR: Exception | None = None

try:
    from sentence_transformers import SentenceTransformer as _ImportedSentenceTransformer
    from sentence_transformers import util as _imported_st_util

    _SentenceTransformer = _ImportedSentenceTransformer
    _st_util = _imported_st_util
except (ImportError, OSError) as exc:
    _ST_IMPORT_ERROR = exc


TARGET_MET_COLUMNS = [
    "timestamp",
    "date",
    "time",
    "temperature",
    "humidity",
    "pressure",
    "wind_speed",
    "wind_direction",
    "rainfall",
    "solar_radiation",
    "cloud_cover",
    "height",
    "sigma_theta",
    "sigma_w",
    "sensible_heat_flux",
    "friction_velocity",
    "mixing_height",
    "monin_obukhov_length",
    "surface_roughness",
]


@dataclass
class MappingEntry:
    source_column: str
    target_column: str
    method: str
    confidence: float


def normalize_header(name: str) -> str:
    """Normalize a column header for exact and alias matching."""
    cleaned = re.sub(r"[^a-zA-Z0-9]+", "_", str(name).strip().lower())
    return cleaned.strip("_")


def load_aliases(aliases_path: Path) -> dict[str, str]:
    """Load aliases.json into a normalized alias -> canonical column lookup."""
    if not aliases_path.exists():
        logger.warning("aliases.json not found at %s; using empty alias table.", aliases_path)
        return {}
    raw = json.loads(aliases_path.read_text(encoding="utf-8"))
    lookup: dict[str, str] = {}
    for canonical, alias_list in raw.items():
        lookup[normalize_header(canonical)] = canonical
        for alias in alias_list:
            lookup[normalize_header(alias)] = canonical
    return lookup


def load_semantic_model(model_dir: Path) -> Any | None:
    """Load local SentenceTransformer if available and permitted by OS policy."""
    if _SentenceTransformer is None:
        logger.warning("Semantic matching unavailable (%s); using exact/alias matching.", _ST_IMPORT_ERROR)
        return None
    if not model_dir.exists():
        logger.warning("Semantic model directory not found at %s.", model_dir)
        return None
    try:
        return _SentenceTransformer(str(model_dir))
    except Exception as exc:
        logger.warning("Failed to load semantic model from %s (%s); using exact/alias matching.", model_dir, exc)
        return None


def map_worksheet_columns(
    source_columns: list[str],
    alias_lookup: dict[str, str],
    target_columns: list[str] | None = None,
    semantic_model: Any | None = None,
    semantic_threshold: float = 0.58,
) -> tuple[dict[str, str], list[MappingEntry]]:
    """Map source headers to canonical meteorological columns."""
    targets = target_columns or TARGET_MET_COLUMNS
    target_norm_map = {normalize_header(t): t for t in targets}

    mapping: dict[str, str] = {}
    report: list[MappingEntry] = []
    used_targets: set[str] = set()
    unmapped_sources: list[str] = []

    # Prefer station/absolute pressure over sea-level barometer when both exist
    ordered_sources = list(source_columns)
    preferred_pressure = [
        s for s in source_columns
        if any(k in normalize_header(s) for k in ("absolute_pressure", "station_pressure", "abs_press"))
    ]
    if preferred_pressure:
        ordered_sources = preferred_pressure + [s for s in source_columns if s not in preferred_pressure]

    for src in ordered_sources:
        norm_src = normalize_header(src)
        if norm_src in target_norm_map and target_norm_map[norm_src] not in used_targets:
            tgt = target_norm_map[norm_src]
            mapping[src] = tgt
            used_targets.add(tgt)
            report.append(MappingEntry(src, tgt, "exact", 1.0))
        elif norm_src in alias_lookup and alias_lookup[norm_src] in targets:
            tgt = alias_lookup[norm_src]
            if tgt not in used_targets:
                mapping[src] = tgt
                used_targets.add(tgt)
                report.append(MappingEntry(src, tgt, "alias", 0.95))
            else:
                unmapped_sources.append(src)
        else:
            unmapped_sources.append(src)

    remaining_targets = [t for t in targets if t not in used_targets]
    if semantic_model is not None and _st_util is not None and unmapped_sources and remaining_targets:
        src_texts = [s.replace("_", " ") for s in unmapped_sources]
        tgt_texts = [t.replace("_", " ") for t in remaining_targets]
        src_emb = semantic_model.encode(src_texts, convert_to_tensor=True)
        tgt_emb = semantic_model.encode(tgt_texts, convert_to_tensor=True)
        sim_matrix = _st_util.cos_sim(src_emb, tgt_emb).cpu().numpy()

        still_unmapped: list[str] = []
        for idx, src in enumerate(unmapped_sources):
            best_idx = int(np.argmax(sim_matrix[idx]))
            best_score = float(sim_matrix[idx][best_idx])
            cand = remaining_targets[best_idx]
            if best_score >= semantic_threshold and cand not in used_targets:
                mapping[src] = cand
                used_targets.add(cand)
                report.append(MappingEntry(src, cand, "semantic", round(best_score, 4)))
            else:
                still_unmapped.append(src)
        unmapped_sources = still_unmapped

    for src in unmapped_sources:
        report.append(MappingEntry(src, "(unmapped)", "none", 0.0))

    return mapping, report
