from __future__ import annotations

import math
import statistics
from typing import cast

from heimdall.models.scoring import PillarStatistics
from heimdall.models.session import AuditSession


class StatisticalEngine:
    @classmethod
    def compute_session_statistics(cls, session: AuditSession) -> None:
        """
        Compute statistics for all pillars across all repositories in the session.
        Stores the results in session.statistics.
        """
        # Collect scores per pillar: {pillar_name: {repo_id: score}}
        scores_by_pillar: dict[str, dict[str, float]] = {}

        for repo_id, repo_state in session.repositories.items():
            # Handle repo_state as dictionary or object
            if isinstance(repo_state, dict):
                pillar_scores = repo_state.get("pillar_scores", {})
            else:
                pillar_scores = getattr(repo_state, "pillar_scores", {})

            pillar_scores_dict = cast("dict[str, object]", pillar_scores)
            for pillar, score_obj in pillar_scores_dict.items():
                if pillar not in scores_by_pillar:
                    scores_by_pillar[pillar] = {}

                if isinstance(score_obj, dict):
                    scores_by_pillar[pillar][repo_id] = float(score_obj.get("absolute", 0.0))
                else:
                    scores_by_pillar[pillar][repo_id] = float(getattr(score_obj, "absolute", 0.0))

        # Compute statistics for each pillar and save to session
        for pillar, repo_scores in scores_by_pillar.items():
            stats = cls.calculate_statistics(pillar, repo_scores)
            session.statistics[pillar] = stats.model_dump()

    @staticmethod
    def calculate_statistics(pillar: str, repo_scores: dict[str, float]) -> PillarStatistics:
        """
        Calculate statistics (median, mean, MAD, robust z-scores) for a set of scores.

        Args:
            pillar: The name of the pillar being evaluated.
            repo_scores: A dictionary mapping repository IDs (strings) to their absolute scores.

        Returns:
            A PillarStatistics object containing the computed metrics.
        """
        n = len(repo_scores)
        if n == 0:
            return PillarStatistics(
                pillar=pillar,
                scores=[],
                median=0.0,
                mean=0.0,
                mad=0.0,
                robust_z_scores={},
                n=0,
                spread_detected=False,
            )

        # Extract values and compute mean/median
        scores = list(repo_scores.values())
        mean_val = statistics.mean(scores)
        median_val = statistics.median(scores)

        if n == 1:
            return PillarStatistics(
                pillar=pillar,
                scores=scores,
                median=median_val,
                mean=mean_val,
                mad=0.0,
                robust_z_scores=dict.fromkeys(repo_scores.keys(), 0.0),
                n=1,
                spread_detected=False,
            )

        # Calculate Median Absolute Deviation (MAD)
        abs_deviations = [abs(x - median_val) for x in scores]
        mad_val = statistics.median(abs_deviations)

        # Minimum of 5 repositories required for meaningful statistics
        if n < 5:
            spread_detected = False
            mad_val = 0.0
        else:
            spread_detected = True
        if math.isclose(mad_val, 0.0):
            # Fallback to standard deviation if MAD is zero
            stdev = statistics.stdev(scores) if n > 1 else 0.0
            if math.isclose(stdev, 0.0):
                spread_detected = False
                mad_val = 1.0  # Prevent division by zero, all z-scores will be 0 anyway because x == median
            else:
                mad_val = stdev

        # Calculate robust Z-scores
        z_scores = {}
        for repo_id, score in repo_scores.items():
            if not spread_detected:
                z_scores[repo_id] = 0.0
            else:
                # robust z-score formula: 0.6745 * (x - median) / MAD
                z = 0.6745 * (score - median_val) / mad_val
                z_scores[repo_id] = z

        return PillarStatistics(
            pillar=pillar,
            scores=scores,
            median=median_val,
            mean=mean_val,
            mad=mad_val if spread_detected else 0.0,
            robust_z_scores=z_scores,
            n=n,
            spread_detected=spread_detected,
        )
