import pytest
from uuid import UUID, uuid4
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

    state = RepositoryState(
        repository=Repository(name="r1", source_type=SourceType.folder, source_uri="/1")
    )
    state.pillar_scores = {
        "engineering": PillarScore(
            pillar="engineering", absolute=80.0, weight=1.0, max_possible=100.0
        )
    }
    session.repositories = {repo_id: state}

    RankingEngine.rank_session(session)

    # No ranking computed in single mode
    assert len(session.rankings) == 0


def test_ranking_competition_mode() -> None:
    session = AuditSession(mode=AuditMode.competition)

    repo1 = str(uuid4())
    repo2 = str(uuid4())
    repo3 = str(uuid4())

    # repo1 is below average (negative z-score)
    # repo2 is average (zero z-score)
    # repo3 is above average (positive z-score)

    session.statistics = {
        "engineering": {"robust_z_scores": {repo1: -10.0, repo2: 0.0, repo3: 10.0}}
    }

    state1 = RepositoryState(
        repository=Repository(name="r1", source_type=SourceType.folder, source_uri="/1")
    )
    state1.pillar_scores = {
        "engineering": PillarScore(
            pillar="engineering", absolute=50.0, weight=1.0, max_possible=100.0
        )
    }

    state2 = RepositoryState(
        repository=Repository(name="r2", source_type=SourceType.folder, source_uri="/2")
    )
    state2.pillar_scores = {
        "engineering": PillarScore(
            pillar="engineering", absolute=70.0, weight=1.0, max_possible=100.0
        )
    }

    state3 = RepositoryState(
        repository=Repository(name="r3", source_type=SourceType.folder, source_uri="/3")
    )
    state3.pillar_scores = {
        "engineering": PillarScore(
            pillar="engineering", absolute=90.0, weight=1.0, max_possible=100.0
        )
    }

    session.repositories = {repo1: state1, repo2: state2, repo3: state3}

    profile = AuditProfile(name="comp", bonus_cap=0.2, ranking_normalization=20.0)
    RankingEngine.rank_session(session, profile=profile)

    assert len(session.rankings) == 3

    # z=0 → tanh(0) = 0 → bonus = 0
    assert math.isclose(state2.pillar_scores["engineering"].relative_bonus, 0.0, abs_tol=1e-10)
    assert math.isclose(state2.pillar_scores["engineering"].adjusted, 70.0)

    # z=10 → tanh(10/20) = tanh(0.5) ≈ 0.4621
    # bonus = 0.2 * 0.4621 ≈ 0.09242
    # adjusted = 90.0 * (1 + 0.09242) ≈ 98.318
    bonus3 = state3.pillar_scores["engineering"].relative_bonus
    assert bonus3 > 0.0
    expected_bonus3 = 0.2 * math.tanh(0.5)
    assert math.isclose(bonus3, expected_bonus3)
    assert math.isclose(state3.pillar_scores["engineering"].adjusted, 90.0 * (1.0 + bonus3))

    # z=-10 → tanh(-0.5) ≈ -0.4621
    # bonus = 0.2 * -0.4621 ≈ -0.09242
    # adjusted = 50.0 * (1 + -0.09242) ≈ 45.379
    bonus1 = state1.pillar_scores["engineering"].relative_bonus
    assert bonus1 < 0.0
    expected_bonus1 = 0.2 * math.tanh(-0.5)
    assert math.isclose(bonus1, expected_bonus1)
    assert math.isclose(state1.pillar_scores["engineering"].adjusted, 50.0 * (1.0 + bonus1))

    # Rankings should be ordered by technical_score (repo3 > repo2 > repo1)
    assert session.rankings[0].repository_id == UUID(repo3)
    assert session.rankings[0].final_position == 1
    assert session.rankings[1].repository_id == UUID(repo2)
    assert session.rankings[1].final_position == 2
    assert session.rankings[2].repository_id == UUID(repo1)
    assert session.rankings[2].final_position == 3
