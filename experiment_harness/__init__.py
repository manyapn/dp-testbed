"""Frozen-manifest experiment orchestration for the DP testbed."""

from .manifest import ExperimentManifest, TrialAssignment, load_manifest

__all__ = ["ExperimentManifest", "ExperimentRunner", "TrialAssignment", "load_manifest"]


def __getattr__(name):
    if name == "ExperimentRunner":
        from .runner import ExperimentRunner

        return ExperimentRunner
    raise AttributeError(name)
