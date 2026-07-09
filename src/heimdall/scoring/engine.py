from __future__ import annotations

from typing import TYPE_CHECKING
import yaml
from pathlib import Path

from heimdall.models.scoring import ScoringRule, ScoreContribution, PillarScore
from heimdall.models.enums import Operator

if TYPE_CHECKING:
    from heimdall.models.session import AuditSession
    from heimdall.evidence.store import EvidenceStore
    from heimdall.models.evidence import Evidence
    from heimdall.models.profile import AuditProfile


class ScoringEngineError(Exception):
    pass


class ScoringEngine:
    def __init__(self, rules: list[ScoringRule]) -> None:
        self.rules = rules
        self._validate_weights()

    def _validate_weights(self) -> None:
        pillar_weights: dict[str, float] = {}
        for rule in self.rules:
            pillar = rule.metric_ref.split(".")[0]
            pillar_weights[pillar] = pillar_weights.get(pillar, 0.0) + rule.weight
        
        for pillar, total in pillar_weights.items():
            if not (99.9 <= total <= 100.1):  # float tolerance
                raise ScoringEngineError(f"Weights for pillar '{pillar}' do not sum to 100.0 (got {total})")

    @classmethod
    def from_yaml(cls, yaml_content: str) -> ScoringEngine:
        data = yaml.safe_load(yaml_content)
        rules = [ScoringRule(**r) for r in data.get("rules", [])]
        return cls(rules)
        
    @classmethod
    def from_file(cls, path: str | Path) -> ScoringEngine:
        return cls.from_yaml(Path(path).read_text(encoding="utf-8"))

    def score(self, session: AuditSession, profile: AuditProfile | None = None) -> None:
        for repo_id_str, repo_state in session.repositories.items():
            if isinstance(repo_state, dict):
                evidence_store = repo_state.get("evidence_store")
            else:
                evidence_store = getattr(repo_state, "evidence_store", None)
                
            if not evidence_store:
                continue
            
            pillar_scores = self._evaluate_store(evidence_store, profile)
            
            # Save scores back into repo_state
            if isinstance(repo_state, dict):
                repo_state["pillar_scores"] = {p: s.model_dump() for p, s in pillar_scores.items()}
            else:
                repo_state.pillar_scores.update(pillar_scores)

    def _evaluate_store(self, store: EvidenceStore, profile: AuditProfile | None) -> dict[str, PillarScore]:
        pillar_contributions: dict[str, list[ScoreContribution]] = {}
        
        for rule in self.rules:
            pillar = rule.metric_ref.split(".")[0]
            
            # If profile provides weights, we skip if weight is 0
            if profile and profile.weights.get(pillar, 1.0) == 0.0:
                continue
            
            # Find evidence
            target_category = rule.evidence_category if rule.evidence_category else rule.metric_ref
            
            evidences = store.by_category(target_category)
            passed = self._evaluate_rule(rule, evidences)
            
            contrib = ScoreContribution(
                rule_id=rule.id,
                description=rule.description,
                weight=rule.weight,
                condition_result=passed,
                passed=passed,
                evidence_refs=[e.evidence_id for e in evidences]
            )
            
            pillar_contributions.setdefault(pillar, []).append(contrib)

        results: dict[str, PillarScore] = {}
        for pillar, contributions in pillar_contributions.items():
            if profile and profile.weights.get(pillar, 1.0) == 0.0:
                continue
                
            score_absolute = 0.0
            total_weight = 0.0
            for c in contributions:
                total_weight += c.weight
                if c.passed:
                    score_absolute += c.weight
                    
            if total_weight > 0:
                absolute = (score_absolute / total_weight) * 100.0
            else:
                absolute = 0.0
                
            results[pillar] = PillarScore(
                pillar=pillar,
                absolute=absolute,
                weight=profile.weights.get(pillar, 1.0) if profile else 1.0,
                contributions=contributions
            )
            
        return results

    def _evaluate_rule(self, rule: ScoringRule, evidences: list[Evidence]) -> bool:
        if rule.operator == Operator.exists:
            return len(evidences) > 0
        if rule.operator == Operator.not_exists:
            return len(evidences) == 0
            
        if not evidences:
            return False
            
        # For value-based operators, we take the first evidence's value
        e = evidences[0]
        val = e.value
        if val is None:
            return False
            
        target = rule.target_value
        
        if rule.operator == Operator.eq:
            return val == float(target)  # type: ignore
        elif rule.operator == Operator.le:
            return val <= float(target)  # type: ignore
        elif rule.operator == Operator.ge:
            return val >= float(target)  # type: ignore
        elif rule.operator == Operator.lt:
            return val < float(target)   # type: ignore
        elif rule.operator == Operator.gt:
            return val > float(target)   # type: ignore
        elif rule.operator == Operator.between:
            if isinstance(target, list) and len(target) == 2:
                return float(target[0]) <= val <= float(target[1])
            return False
            
        return False
