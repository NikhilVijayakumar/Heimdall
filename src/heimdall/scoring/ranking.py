from __future__ import annotations

import math
from typing import TYPE_CHECKING
from uuid import UUID

from heimdall.models.enums import AuditMode
from heimdall.models.scoring import RankingResult

if TYPE_CHECKING:
    from heimdall.models.session import AuditSession
    from heimdall.models.profile import AuditProfile


class RankingEngine:
    @classmethod
    def rank_session(cls, session: 'AuditSession', profile: 'AuditProfile' | None = None) -> None:
        bonus_cap_ratio = profile.bonus_cap if profile else 0.2
        normalization = profile.ranking_normalization if profile else 20.0
        
        is_competition = session.mode == AuditMode.competition

        results_by_repo: dict[str, RankingResult] = {}
        
        for repo_id_str, repo_state in session.repositories.items():
            if isinstance(repo_state, dict):
                pillar_scores = repo_state.get("pillar_scores", {})
            else:
                pillar_scores = getattr(repo_state, "pillar_scores", {})
                
            total_absolute = 0.0
            total_adjusted = 0.0
            technical_score = 0.0
            pillar_bonuses: dict[str, float] = {}
            total_weight = 0.0
            
            for pillar_name, score_obj in pillar_scores.items():
                if isinstance(score_obj, dict):
                    absolute = score_obj.get("absolute", 0.0)
                    weight = score_obj.get("weight", 1.0)
                    max_possible = score_obj.get("max_possible", 100.0)
                else:
                    absolute = getattr(score_obj, "absolute", 0.0)
                    weight = getattr(score_obj, "weight", 1.0)
                    max_possible = getattr(score_obj, "max_possible", 100.0)

                bonus = 0.0
                if is_competition:
                    # Get robust z-score for this repository in this pillar
                    z_score = 0.0
                    stats_dict = session.statistics.get(pillar_name, {})
                    if isinstance(stats_dict, dict):
                        robust_z_scores = stats_dict.get("robust_z_scores", {})
                        if isinstance(robust_z_scores, dict):
                            z_score = robust_z_scores.get(repo_id_str, 0.0)
                    
                    # bonus = bonus_cap * max_possible * (2 / (1 + e^(-z / normalization)) - 1)
                    max_bonus = bonus_cap_ratio * max_possible
                    if normalization != 0.0:
                        try:
                            exp_term = math.exp(-z_score / normalization)
                            bonus = max_bonus * (2.0 / (1.0 + exp_term) - 1.0)
                        except OverflowError:
                            # If z is very large negative, exp_term is inf -> bonus = max_bonus * (2/inf - 1) = -max_bonus
                            # If z is very large positive, exp_term is 0 -> bonus = max_bonus * (2/1 - 1) = max_bonus
                            bonus = -max_bonus if z_score < 0 else max_bonus
                
                adjusted = min(max_possible + (bonus_cap_ratio * max_possible), max(0.0, absolute + bonus))
                # Update pillar_scores
                if isinstance(score_obj, dict):
                    score_obj["relative_bonus"] = bonus
                    score_obj["adjusted"] = adjusted
                else:
                    setattr(score_obj, "relative_bonus", bonus)
                    setattr(score_obj, "adjusted", adjusted)
                    
                pillar_bonuses[pillar_name] = bonus
                total_absolute += absolute * weight
                total_adjusted += adjusted * weight
                total_weight += weight
                
            if total_weight > 0.0:
                technical_score = total_adjusted / total_weight
            
            repo_uuid = UUID(repo_id_str)
            results_by_repo[repo_id_str] = RankingResult(
                repository_id=repo_uuid,
                total_absolute=total_absolute,
                total_adjusted=total_adjusted,
                technical_score=technical_score,
                pillar_bonuses=pillar_bonuses
            )
            
        # Sort results by technical_score descending
        sorted_results = sorted(results_by_repo.values(), key=lambda r: r.technical_score, reverse=True)
        
        for idx, r in enumerate(sorted_results):
            r.final_position = idx + 1
            
        session.rankings = sorted_results
