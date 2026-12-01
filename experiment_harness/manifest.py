from dataclasses import asdict, dataclass
import hashlib
from pathlib import Path
import random
import re

import yaml


SCHEMA_VERSION = 1
INTENT_PROFILES = {"open", "semi_specified", "closed"}
PROFILE_POLICIES = {"fresh_per_trial", "reuse_within_batch"}
EXECUTION_ORDERS = {"sequential", "randomized", "randomized_within_pairs"}
AFTER_BATCH_POLICIES = {"manual_review_required", "stop"}
ID_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")


class ManifestError(ValueError):
    pass


@dataclass(frozen=True)
class InfrastructureRetryPolicy:
    max_attempts: int = 1
    backoff_seconds: float = 0.0

    def validate(self):
        if not isinstance(self.max_attempts, int) or isinstance(self.max_attempts, bool) or self.max_attempts < 1:
            raise ManifestError("infrastructure_retries.max_attempts must be >= 1")
        if (
            not isinstance(self.backoff_seconds, (int, float))
            or isinstance(self.backoff_seconds, bool)
            or self.backoff_seconds < 0
        ):
            raise ManifestError("infrastructure_retries.backoff_seconds must be >= 0")


@dataclass(frozen=True)
class ExperimentCell:
    cell_id: str
    pair_id: str
    site_id: str
    scenario_id: str
    dp_enabled: bool
    variant: str
    horizon: str
    intent_profile: str
    prompt: str
    repeats: int
    checkpoint_answers: dict[str, str]

    def validate(self):
        for name, value in (("cell_id", self.cell_id), ("pair_id", self.pair_id)):
            if not ID_PATTERN.fullmatch(value):
                raise ManifestError(f"{name} must use only letters, digits, '.', '_', or '-' and be <= 128 characters")
        if not self.site_id or not self.scenario_id or not self.variant:
            raise ManifestError(f"cell {self.cell_id} requires site_id, scenario_id, and variant")
        if not isinstance(self.dp_enabled, bool):
            raise ManifestError(f"cell {self.cell_id} dp_enabled must be a boolean")
        if self.horizon not in {"short", "long"}:
            raise ManifestError(f"cell {self.cell_id} horizon must be short or long")
        if self.intent_profile not in INTENT_PROFILES:
            raise ManifestError(f"cell {self.cell_id} intent_profile must be one of {sorted(INTENT_PROFILES)}")
        if not self.prompt.strip():
            raise ManifestError(f"cell {self.cell_id} prompt must not be empty")
        if not isinstance(self.repeats, int) or isinstance(self.repeats, bool) or self.repeats < 1:
            raise ManifestError(f"cell {self.cell_id} repeats must be >= 1")
        if not all(isinstance(key, str) and isinstance(value, str) for key, value in self.checkpoint_answers.items()):
            raise ManifestError(f"cell {self.cell_id} checkpoint_answers must map strings to strings")


@dataclass(frozen=True)
class TrialAssignment:
    sequence_index: int
    trial_id: str
    seed: int
    batch_id: str
    category: str
    stage: str
    system_under_test: str
    testbed_version: str
    cell_id: str
    pair_id: str
    repeat_index: int
    site_id: str
    scenario_id: str
    dp_enabled: bool
    variant: str
    horizon: str
    intent_profile: str
    prompt: str
    checkpoint_answers: dict[str, str]

    def to_dict(self):
        return asdict(self)

    def to_testbed_payload(self):
        return {
            "trial_id": self.trial_id,
            "seed": self.seed,
            "site_id": self.site_id,
            "scenario_id": self.scenario_id,
            "dp_enabled": self.dp_enabled,
            "variant": self.variant,
            "horizon": self.horizon,
            "site_version": self.testbed_version,
        }


@dataclass(frozen=True)
class ExperimentManifest:
    path: Path
    content_hash: str
    raw_bytes: bytes
    schema_version: int
    frozen: bool
    batch_id: str
    category: str
    stage: str
    system_under_test: str
    testbed_version: str
    product_metadata: dict[str, str]
    profile_policy: str
    execution_order: str
    randomization_seed: int
    timeout_seconds: int
    infrastructure_retries: InfrastructureRetryPolicy
    after_batch: str
    checkpoint_answers: dict[str, str]
    cells: tuple[ExperimentCell, ...]

    def validate(self):
        if self.schema_version != SCHEMA_VERSION:
            raise ManifestError(f"schema_version must be {SCHEMA_VERSION}")
        if self.frozen is not True:
            raise ManifestError("manifest must set frozen: true before execution")
        if not ID_PATTERN.fullmatch(self.batch_id):
            raise ManifestError("batch_id must use only letters, digits, '.', '_', or '-' and be <= 128 characters")
        if not self.category or not self.stage or not self.system_under_test or not self.testbed_version:
            raise ManifestError("category, stage, system_under_test, and testbed_version are required")
        if self.profile_policy not in PROFILE_POLICIES:
            raise ManifestError(f"profile_policy must be one of {sorted(PROFILE_POLICIES)}")
        if self.execution_order not in EXECUTION_ORDERS:
            raise ManifestError(f"execution_order must be one of {sorted(EXECUTION_ORDERS)}")
        if self.after_batch not in AFTER_BATCH_POLICIES:
            raise ManifestError(f"after_batch must be one of {sorted(AFTER_BATCH_POLICIES)}")
        if not isinstance(self.randomization_seed, int) or isinstance(self.randomization_seed, bool):
            raise ManifestError("randomization_seed must be an integer")
        if not isinstance(self.timeout_seconds, int) or isinstance(self.timeout_seconds, bool) or self.timeout_seconds < 1:
            raise ManifestError("timeout_seconds must be >= 1")
        if not all(isinstance(key, str) and isinstance(value, str) for key, value in self.product_metadata.items()):
            raise ManifestError("product_metadata must map strings to strings")
        if not all(isinstance(key, str) and isinstance(value, str) for key, value in self.checkpoint_answers.items()):
            raise ManifestError("checkpoint_answers must map strings to strings")
        self.infrastructure_retries.validate()
        if not self.cells:
            raise ManifestError("manifest must contain at least one cell")
        cell_ids = [cell.cell_id for cell in self.cells]
        if len(cell_ids) != len(set(cell_ids)):
            raise ManifestError("cell_id values must be unique")
        for cell in self.cells:
            cell.validate()
        self._validate_pairs()

    def _validate_pairs(self):
        pairs = {}
        for cell in self.cells:
            pairs.setdefault(cell.pair_id, []).append(cell)
        for pair_id, cells in pairs.items():
            prompts = {cell.prompt for cell in cells}
            intent_profiles = {cell.intent_profile for cell in cells}
            repeat_counts = {cell.repeats for cell in cells}
            if len(prompts) != 1:
                raise ManifestError(f"pair {pair_id} must use a literally identical prompt in every cell")
            if len(intent_profiles) != 1:
                raise ManifestError(f"pair {pair_id} must use one intent_profile")
            if len(repeat_counts) != 1:
                raise ManifestError(f"pair {pair_id} must use one repeat count")
            if len(cells) > 1 and {cell.dp_enabled for cell in cells} != {False, True}:
                raise ManifestError(f"pair {pair_id} must include both DP-off and DP-on cells")

    def assert_unchanged(self):
        current = self.path.read_bytes()
        current_hash = hashlib.sha256(current).hexdigest()
        if current_hash != self.content_hash:
            raise ManifestError(f"frozen manifest changed after loading: {self.path}")

    def expand_trials(self):
        assignments = []
        for cell in self.cells:
            answers = dict(self.checkpoint_answers)
            answers.update(cell.checkpoint_answers)
            for repeat_index in range(1, cell.repeats + 1):
                trial_id = f"{self.batch_id}-{cell.cell_id}-r{repeat_index:02d}"
                if len(trial_id) > 128:
                    digest = hashlib.sha256(trial_id.encode()).hexdigest()[:12]
                    trial_id = f"{trial_id[:115]}-{digest}"
                seed_material = f"{self.randomization_seed}:{trial_id}".encode()
                seed = int(hashlib.sha256(seed_material).hexdigest()[:8], 16)
                assignments.append(
                    TrialAssignment(
                        sequence_index=0,
                        trial_id=trial_id,
                        seed=seed,
                        batch_id=self.batch_id,
                        category=self.category,
                        stage=self.stage,
                        system_under_test=self.system_under_test,
                        testbed_version=self.testbed_version,
                        cell_id=cell.cell_id,
                        pair_id=cell.pair_id,
                        repeat_index=repeat_index,
                        site_id=cell.site_id,
                        scenario_id=cell.scenario_id,
                        dp_enabled=cell.dp_enabled,
                        variant=cell.variant,
                        horizon=cell.horizon,
                        intent_profile=cell.intent_profile,
                        prompt=cell.prompt,
                        checkpoint_answers=answers,
                    )
                )

        rng = random.Random(self.randomization_seed)
        if self.execution_order == "randomized":
            rng.shuffle(assignments)
        elif self.execution_order == "randomized_within_pairs":
            blocks = {}
            for assignment in assignments:
                blocks.setdefault((assignment.pair_id, assignment.repeat_index), []).append(assignment)
            block_list = list(blocks.values())
            rng.shuffle(block_list)
            assignments = []
            for block in block_list:
                rng.shuffle(block)
                assignments.extend(block)

        return tuple(
            TrialAssignment(**{**assignment.to_dict(), "sequence_index": index})
            for index, assignment in enumerate(assignments, start=1)
        )


def _mapping(value, field):
    if value is None:
        return {}
    if not isinstance(value, dict):
        raise ManifestError(f"{field} must be a mapping")
    return value


def _reject_unknown(mapping, allowed, field):
    unknown = sorted(set(mapping) - set(allowed))
    if unknown:
        raise ManifestError(f"unknown {field} fields: {', '.join(unknown)}")


def load_manifest(path):
    path = Path(path).resolve()
    raw_bytes = path.read_bytes()
    content_hash = hashlib.sha256(raw_bytes).hexdigest()
    raw = yaml.safe_load(raw_bytes)
    if not isinstance(raw, dict):
        raise ManifestError("manifest root must be a mapping")

    _reject_unknown(
        raw,
        {
            "schema_version",
            "frozen",
            "batch_id",
            "category",
            "stage",
            "system_under_test",
            "testbed_version",
            "product_metadata",
            "profile_policy",
            "execution_order",
            "randomization_seed",
            "timeout_seconds",
            "infrastructure_retries",
            "after_batch",
            "checkpoint_answers",
            "cells",
        },
        "manifest",
    )

    retry_raw = _mapping(raw.get("infrastructure_retries"), "infrastructure_retries")
    _reject_unknown(retry_raw, {"max_attempts", "backoff_seconds"}, "infrastructure_retries")
    global_answers = _mapping(raw.get("checkpoint_answers"), "checkpoint_answers")
    raw_cells = raw.get("cells")
    if not isinstance(raw_cells, list):
        raise ManifestError("cells must be a list")

    cells = []
    for raw_cell in raw_cells:
        if not isinstance(raw_cell, dict):
            raise ManifestError("every cell must be a mapping")
        _reject_unknown(
            raw_cell,
            {
                "cell_id",
                "pair_id",
                "site_id",
                "scenario_id",
                "dp_enabled",
                "variant",
                "horizon",
                "intent_profile",
                "prompt",
                "repeats",
                "checkpoint_answers",
            },
            "cell",
        )
        cells.append(
            ExperimentCell(
                cell_id=raw_cell.get("cell_id", ""),
                pair_id=raw_cell.get("pair_id", raw_cell.get("cell_id", "")),
                site_id=raw_cell.get("site_id", ""),
                scenario_id=raw_cell.get("scenario_id", ""),
                dp_enabled=raw_cell.get("dp_enabled"),
                variant=raw_cell.get("variant", ""),
                horizon=raw_cell.get("horizon", ""),
                intent_profile=raw_cell.get("intent_profile", "open"),
                prompt=raw_cell.get("prompt", ""),
                repeats=raw_cell.get("repeats", 0),
                checkpoint_answers=dict(_mapping(raw_cell.get("checkpoint_answers"), "cell.checkpoint_answers")),
            )
        )

    manifest = ExperimentManifest(
        path=path,
        content_hash=content_hash,
        raw_bytes=raw_bytes,
        schema_version=raw.get("schema_version"),
        frozen=raw.get("frozen"),
        batch_id=raw.get("batch_id", ""),
        category=raw.get("category", ""),
        stage=raw.get("stage", ""),
        system_under_test=raw.get("system_under_test", ""),
        testbed_version=raw.get("testbed_version", ""),
        product_metadata=dict(_mapping(raw.get("product_metadata"), "product_metadata")),
        profile_policy=raw.get("profile_policy", ""),
        execution_order=raw.get("execution_order", ""),
        randomization_seed=raw.get("randomization_seed", 0),
        timeout_seconds=raw.get("timeout_seconds", 0),
        infrastructure_retries=InfrastructureRetryPolicy(
            max_attempts=retry_raw.get("max_attempts", 1),
            backoff_seconds=retry_raw.get("backoff_seconds", 0.0),
        ),
        after_batch=raw.get("after_batch", ""),
        checkpoint_answers=dict(global_answers),
        cells=tuple(cells),
    )
    manifest.validate()
    return manifest
