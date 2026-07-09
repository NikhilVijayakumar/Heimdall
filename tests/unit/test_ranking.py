import pytest
from uuid import uuid4
import math

from heimdall.scoring.ranking import RankingEngine
from heimdall.models.session import AuditSession
from heimdall.models.workspace import RepositoryState, Repository
from heimdall.models.enums import AuditMode, SourceType
from heimdall.models.scoring import PillarScore
from heimdall.models.profile import AuditProfile


def test_ranking_single_mode() -> None:
    session = AuditSession(mode=AuditMode.single)
    repo_id = str(uuid4())
    
    state = RepositoryState(repository=Repository(name="r1", source_type=SourceType.folder, source_uri="/1"))
    state.pillar_scores = {
        "engineering": PillarScore(pillar="engineering", absolute=80.0, weight=1.0, max_possible=100.0)
    }
    session.repositories = {repo_id: state}
    
    RankingEngine.rank_session(session)
    
    assert len(session.rankings) == 1
    rank = session.rankings[0]
    assert rank.repository_id == UUID(repo_id)
    assert rank.total_absolute == 80.0
    assert rank.total_adjusted == 80.0 # No bonuses in single mode
    assert rank.technical_score == 80.0
    assert rank.final_position == 1
    
    assert state.pillar_scores["engineering"].relative_bonus == 0.0
    assert state.pillar_scores["engineering"].adjusted == 80.0


def test_ranking_competition_mode() -> None:
    session = AuditSession(mode=AuditMode.competition)
    
    repo1 = str(uuid4())
    repo2 = str(uuid4())
    repo3 = str(uuid4())
    
    # repo1 is below average (negative z-score)
    # repo2 is average (zero z-score)
    # repo3 is above average (positive z-score)
    
    session.statistics = {
        "engineering": {
            "robust_z_scores": {
                repo1: -10.0,
                repo2: 0.0,
                repo3: 10.0
            }
        }
    }
    
    state1 = RepositoryState(repository=Repository(name="r1", source_type=SourceType.folder, source_uri="/1"))
    state1.pillar_scores = {"engineering": PillarScore(pillar="engineering", absolute=50.0, weight=1.0, max_possible=100.0)}
    
    state2 = RepositoryState(repository=Repository(name="r2", source_type=SourceType.folder, source_uri="/2"))
    state2.pillar_scores = {"engineering": PillarScore(pillar="engineering", absolute=70.0, weight=1.0, max_possible=100.0)}
    
    state3 = RepositoryState(repository=Repository(name="r3", source_type=SourceType.folder, source_uri="/3"))
    state3.pillar_scores = {"engineering": PillarScore(pillar="engineering", absolute=90.0, weight=1.0, max_possible=100.0)}
    
    session.repositories = {
        repo1: state1,
        repo2: state2,
        repo3: state3
    }
    
    profile = AuditProfile(name="comp", bonus_cap=0.2, ranking_normalization=20.0)
    RankingEngine.rank_session(session, profile=profile)
    
    assert len(session.rankings) == 3
    
    # Check repo2 (z=0)
    # bonus = 20 * (2/(1+exp(0)) - 1) = 20 * (2/2 - 1) = 0
    assert math.isclose(state2.pillar_scores["engineering"].relative_bonus, 0.0)
    assert math.isclose(state2.pillar_scores["engineering"].adjusted, 70.0)
    
    # Check repo3 (z=10)
    # exp(-10/20) = exp(-0.5) ≈ 0.6065
    # bonus = 20 * (2/(1.6065) - 1) = 20 * (1.2449 - 1) = 20 * 0.2449 = 4.898
    bonus3 = state3.pillar_scores["engineering"].relative_bonus
    assert bonus3 > 0.0
    assert math.isclose(state3.pillar_scores["engineering"].adjusted, 90.0 + bonus3)
    
    # Check repo1 (z=-10)
    # bonus should be negative
    bonus1 = state1.pillar_scores["engineering"].relative_bonus
    assert bonus1 < 0.0
    assert math.isclose(state1.pillar_scores["engineering"].adjusted, 50.0 + bonus1)
    
    # Rankings should be ordered by technical_score (repo3 > repo2 > repo1)
    assert session.rankings[0].repository_id == UUID(repo3)
    assert session.rankings[0].final_position == 1
    assert session.rankings[1].repository_id == UUID(repo2)
    assert session.rankings[1].final_position == 2
    assert session.rankings[2].repository_id == UUID(repo1)
    assert session.rankings[2].final_position == 3

from uuid import UUID
