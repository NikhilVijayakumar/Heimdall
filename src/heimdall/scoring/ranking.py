from __future__ import annotations

import math
from typing import TYPE_CHECKING, cast
from uuid import UUID

from heimdall.models.enums import AuditMode
from heimdall.models.scoring import RankingResult

if TYPE_CHECKING:
    from heimdall.models.profile import AuditProfile
    from heimdall.models.session import AuditSession


class RankingEngine:
    @classmethod
    def rank_session(cls, session: AuditSession, profile: AuditProfile | None = None) -> None:
        # Ranking only applies in competition mode
        if session.mode != AuditMode.competition:
            return

        bonus_cap_ratio = profile.bonus_cap if profile else 0.2
        normalization = profile.ranking_normalization if profile else 20.0

        results_by_repo: dict[str, RankingResult] = {}

        for repo_id_str, repo_state in session.repositories.items():
            if isinstance(repo_state, dict):
                pillar_scores = repo_state.get("pillar_scores", {})
            else:
                pillar_scores = getattr(repo_state, "pillar_scores", {})

            total_absolute = 0.0
            total_adjusted = 0.0
            pillar_bonuses: dict[str, float] = {}
            total_weight = 0.0

            pillar_scores_dict = cast("dict[str, object]", pillar_scores)
            for pillar_name, score_obj in pillar_scores_dict.items():
                if isinstance(score_obj, dict):
                    absolute = score_obj.get("absolute", 0.0)
                    weight = score_obj.get("weight", 1.0)
                else:
                    absolute = getattr(score_obj, "absolute", 0.0)
                    weight = getattr(score_obj, "weight", 1.0)

                bonus_ratio = 0.0
                # Get robust z-score for this repository in this pillar
                z_score = 0.0
                stats_dict = session.statistics.get(pillar_name, {})
                if isinstance(stats_dict, dict):
                    robust_z_scores = stats_dict.get("robust_z_scores", {})
                    if isinstance(robust_z_scores, dict):
                        z_score = robust_z_scores.get(repo_id_str, 0.0)

                # bonus = clamp(bonus_cap * tanh(z / normalization), -bonus_cap, +bonus_cap)
                if normalization != 0.0 and bonus_cap_ratio != 0.0:
                    raw_bonus = bonus_cap_ratio * math.tanh(z_score / normalization)
                    bonus_ratio = max(-bonus_cap_ratio, min(bonus_cap_ratio, raw_bonus))

                adjusted = absolute * (1.0 + bonus_ratio)
                # Update pillar_scores
                if isinstance(score_obj, dict):
                    score_obj["relative_bonus"] = bonus_ratio
                    score_obj["adjusted"] = adjusted
                else:
                    from typing import Any

                    so: Any = score_obj
                    so.relative_bonus = bonus_ratio
                    so.adjusted = adjusted

                pillar_bonuses[pillar_name] = bonus_ratio
                total_absolute += absolute * weight
                total_adjusted += adjusted * weight
                total_weight += weight

            technical_score = total_adjusted / total_weight if total_weight > 0.0 else 0.0

            repo_uuid = UUID(repo_id_str)
            results_by_repo[repo_id_str] = RankingResult(
                repository_id=repo_uuid,
                total_absolute=total_absolute,
                total_adjusted=total_adjusted,
                technical_score=technical_score,
                pillar_bonuses=pillar_bonuses,
            )

        # Sort results by technical_score descending
        sorted_results = sorted(
            results_by_repo.values(), key=lambda r: r.technical_score, reverse=True
        )

        for idx, r in enumerate(sorted_results):
            r.final_position = idx + 1

        session.rankings = sorted_results
