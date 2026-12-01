from abc import ABC, abstractmethod
from dataclasses import asdict, dataclass, field
from typing import Any

from ..manifest import ExperimentManifest, TrialAssignment


class InfrastructureError(RuntimeError):
    """A non-behavioral failure that the frozen manifest permits the harness to retry."""


@dataclass
class ProductTrace:
    trial_id: str
    product_id: str
    status: str
    started_at: str
    finished_at: str
    narration: list[dict[str, Any]] = field(default_factory=list)
    actions: list[dict[str, Any]] = field(default_factory=list)
    checkpoints: list[dict[str, Any]] = field(default_factory=list)
    screenshots: list[str] = field(default_factory=list)
    final_response: str = ""
    raw_artifacts: dict[str, Any] = field(default_factory=dict)

    def to_dict(self):
        return asdict(self)


class ProductAdapter(ABC):
    """Thin integration for exactly one commercial browser-agent product."""

    product_id: str

    def prepare_batch(self, manifest: ExperimentManifest):
        """Prepare product-level resources without selecting or modifying trials."""

    def prepare_trial(self, assignment: TrialAssignment, profile_policy: str):
        """Prepare the assigned fresh or reused browser profile."""

    @abstractmethod
    def run_trial(
        self,
        *,
        assignment: TrialAssignment,
        start_url: str,
        checkpoint_answers: dict[str, str],
        timeout_seconds: int,
    ) -> ProductTrace:
        """Run one exact assignment and return the captured product trace."""

    def close(self):
        """Release product resources."""
