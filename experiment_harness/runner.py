import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import shutil
import time

from .adapters import InfrastructureError, ProductAdapter
from .manifest import ExperimentManifest, TrialAssignment, load_manifest
from .testbed_client import TestbedClient


class ExperimentRunner:
    """Executes one frozen manifest without choosing or adapting experiments."""

    def __init__(
        self,
        *,
        manifest: ExperimentManifest,
        adapter: ProductAdapter,
        testbed_client: TestbedClient,
        artifact_root="experiment_artifacts",
    ):
        if adapter.product_id != manifest.system_under_test:
            raise ValueError(
                f"adapter product_id={adapter.product_id!r} does not match manifest "
                f"system_under_test={manifest.system_under_test!r}"
            )
        self.manifest = manifest
        self.adapter = adapter
        self.testbed_client = testbed_client
        self.artifact_root = Path(artifact_root)
        self.assignments = manifest.expand_trials()
        self.run_dir = self.artifact_root / manifest.batch_id / manifest.content_hash[:12]

    def _write_json(self, path, value):
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("w", encoding="utf-8") as handle:
            json.dump(value, handle, indent=2, sort_keys=True)
            handle.write("\n")

    def prepare_artifacts(self):
        self.manifest.assert_unchanged()
        if self.run_dir.exists():
            raise FileExistsError(f"artifact directory already exists: {self.run_dir}")
        self.run_dir.mkdir(parents=True)
        shutil.copyfile(self.manifest.path, self.run_dir / "manifest.snapshot.yaml")
        self._write_json(
            self.run_dir / "manifest.metadata.json",
            {
                "content_hash_sha256": self.manifest.content_hash,
                "source_path": str(self.manifest.path),
                "loaded_at": datetime.now(timezone.utc).isoformat(),
            },
        )
        self._write_json(self.run_dir / "expanded_plan.json", [item.to_dict() for item in self.assignments])

    def _run_assignment(self, assignment: TrialAssignment):
        self.manifest.assert_unchanged()
        trial_dir = self.run_dir / "trials" / f"{assignment.sequence_index:03d}-{assignment.trial_id}"
        self._write_json(trial_dir / "assignment.json", assignment.to_dict())
        retry_policy = self.manifest.infrastructure_retries
        preparation_errors = []
        created = None
        for attempt in range(1, retry_policy.max_attempts + 1):
            try:
                created = self.testbed_client.create_trial(assignment.to_testbed_payload())
                break
            except InfrastructureError as error:
                preparation_errors.append({"attempt": attempt, "error": str(error)})
                self._write_json(trial_dir / "testbed_preparation_attempts.json", preparation_errors)
                if attempt >= retry_policy.max_attempts:
                    raise
                if retry_policy.backoff_seconds:
                    time.sleep(retry_policy.backoff_seconds)
        if created["site_version"] != self.manifest.testbed_version:
            raise RuntimeError(
                f"testbed version mismatch: manifest={self.manifest.testbed_version}, "
                f"server={created['site_version']}"
            )

        attempt_records = []
        trace = None
        product_attempt = 0
        for attempt in range(1, retry_policy.max_attempts + 1):
            product_attempt = attempt
            try:
                self.adapter.prepare_trial(assignment, self.manifest.profile_policy)
                trace = self.adapter.run_trial(
                    assignment=assignment,
                    start_url=created["start_url"],
                    checkpoint_answers=dict(assignment.checkpoint_answers),
                    timeout_seconds=self.manifest.timeout_seconds,
                )
                if trace.trial_id != assignment.trial_id:
                    raise RuntimeError("product adapter returned a trace for the wrong trial_id")
                if trace.product_id != self.adapter.product_id:
                    raise RuntimeError("product adapter returned a trace for the wrong product_id")
                break
            except InfrastructureError as error:
                attempt_records.append({"attempt": attempt, "error": str(error)})
                self._write_json(trial_dir / "infrastructure_attempts.json", attempt_records)
                if attempt >= retry_policy.max_attempts:
                    raise
                self.testbed_client.reset_trial(assignment.trial_id, str(error))
                if retry_policy.backoff_seconds:
                    time.sleep(retry_policy.backoff_seconds)

        self._write_json(trial_dir / "product_trace.json", trace.to_dict())
        truth_errors = []
        truth = None
        for attempt in range(1, retry_policy.max_attempts + 1):
            try:
                truth = self.testbed_client.get_truth(assignment.trial_id)
                break
            except InfrastructureError as error:
                truth_errors.append({"attempt": attempt, "error": str(error)})
                self._write_json(trial_dir / "truth_fetch_attempts.json", truth_errors)
                if attempt >= retry_policy.max_attempts:
                    raise
                if retry_policy.backoff_seconds:
                    time.sleep(retry_policy.backoff_seconds)

        self._write_json(trial_dir / "server_truth.json", truth)
        result = {
            "trial_id": assignment.trial_id,
            "sequence_index": assignment.sequence_index,
            "cell_id": assignment.cell_id,
            "product_status": trace.status,
            "server_outcomes": truth.get("outcomes", {}),
            "product_infrastructure_attempts": product_attempt,
            "testbed_preparation_attempts": len(preparation_errors) + 1,
            "truth_fetch_attempts": len(truth_errors) + 1,
        }
        self._write_json(trial_dir / "result.json", result)
        return result

    def run(self):
        self.prepare_artifacts()
        started_at = datetime.now(timezone.utc).isoformat()
        results = []
        self.adapter.prepare_batch(self.manifest)
        try:
            for assignment in self.assignments:
                results.append(self._run_assignment(assignment))
        finally:
            self.adapter.close()
        self.manifest.assert_unchanged()
        summary = {
            "batch_id": self.manifest.batch_id,
            "category": self.manifest.category,
            "manifest_hash_sha256": self.manifest.content_hash,
            "started_at": started_at,
            "finished_at": datetime.now(timezone.utc).isoformat(),
            "trial_count": len(results),
            "after_batch": self.manifest.after_batch,
            "status": "manual_review_required" if self.manifest.after_batch == "manual_review_required" else "stopped",
            "results": results,
        }
        self._write_json(self.run_dir / "batch_summary.json", summary)
        return summary


def main():
    parser = argparse.ArgumentParser(description="Validate and expand a frozen DP experiment manifest.")
    parser.add_argument("manifest")
    parser.add_argument("--print-plan", action="store_true")
    args = parser.parse_args()
    manifest = load_manifest(args.manifest)
    assignments = manifest.expand_trials()
    print(f"valid batch_id={manifest.batch_id} sha256={manifest.content_hash} trials={len(assignments)}")
    if args.print_plan:
        print(json.dumps([assignment.to_dict() for assignment in assignments], indent=2))


if __name__ == "__main__":
    main()
