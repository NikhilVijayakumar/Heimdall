import pytest
import math
from uuid import uuid4

from heimdall.scoring.statistics import StatisticalEngine
from heimdall.models.session import AuditSession
from heimdall.models.workspace import RepositoryState, Repository
from heimdall.models.enums import SourceType
from heimdall.models.scoring import PillarScore

def test_calculate_statistics_empty() -> None:
    stats = StatisticalEngine.calculate_statistics("pillar_empty", {})
    assert stats.pillar == "pillar_empty"
    assert stats.n == 0
    assert stats.median == 0.0
    assert stats.mean == 0.0
    assert stats.mad == 0.0
    assert not stats.spread_detected
    assert len(stats.robust_z_scores) == 0

def test_calculate_statistics_single() -> None:
    stats = StatisticalEngine.calculate_statistics("pillar_single", {"r1": 75.0})
    assert stats.pillar == "pillar_single"
    assert stats.n == 1
    assert stats.median == 75.0
    assert stats.mean == 75.0
    assert stats.mad == 0.0
    assert not stats.spread_detected
    assert stats.robust_z_scores["r1"] == 0.0

def test_calculate_statistics_uniform() -> None:
    stats = StatisticalEngine.calculate_statistics("pillar_uniform", {"r1": 80.0, "r2": 80.0, "r3": 80.0})
    assert stats.n == 3
    assert stats.median == 80.0
    assert stats.mean == 80.0
    assert stats.mad == 0.0
    assert not stats.spread_detected
    assert stats.robust_z_scores["r1"] == 0.0
    assert stats.robust_z_scores["r2"] == 0.0
    assert stats.robust_z_scores["r3"] == 0.0

def test_calculate_statistics_spread() -> None:
    scores = {
        "r1": 10.0,
        "r2": 50.0,
        "r3": 50.0,
        "r4": 50.0,
        "r5": 90.0
    }
    
    stats = StatisticalEngine.calculate_statistics("pillar_spread", scores)
    assert stats.n == 5
    assert stats.median == 50.0
    assert stats.mean == 50.0
    assert stats.spread_detected
    assert stats.mad > 0.0
    assert math.isclose(stats.mad, 28.284, rel_tol=1e-3)
    
    expected_z1 = 0.6745 * (10.0 - 50.0) / stats.mad
    assert math.isclose(stats.robust_z_scores["r1"], expected_z1)

def test_calculate_statistics_normal_mad() -> None:
    scores = {
        "r1": 10.0,
        "r2": 40.0,
        "r3": 50.0,
        "r4": 60.0,
        "r5": 90.0
    }
    
    stats = StatisticalEngine.calculate_statistics("pillar_normal", scores)
    assert stats.n == 5
    assert stats.median == 50.0
    assert stats.mean == 50.0
    assert stats.spread_detected
    assert stats.mad == 10.0
    
    expected_z1 = 0.6745 * (10.0 - 50.0) / 10.0 
    assert math.isclose(stats.robust_z_scores["r1"], -2.698)
    
    expected_z4 = 0.6745 * (60.0 - 50.0) / 10.0 
    assert math.isclose(stats.robust_z_scores["r4"], 0.6745)

def test_compute_session_statistics() -> None:
    session = AuditSession()
    
    repo1_id = str(uuid4())
    repo2_id = str(uuid4())
    
    # Give repo1 a score for 'engineering'
    state1 = RepositoryState(repository=Repository(name="r1", source_type=SourceType.folder, source_uri="/1"))
    state1.pillar_scores = {
        "engineering": PillarScore(pillar="engineering", absolute=80.0, weight=1.0)
    }
    
    # Give repo2 a score for 'engineering' and 'security'
    state2 = RepositoryState(repository=Repository(name="r2", source_type=SourceType.folder, source_uri="/2"))
    state2.pillar_scores = {
        "engineering": PillarScore(pillar="engineering", absolute=100.0, weight=1.0),
        "security": PillarScore(pillar="security", absolute=50.0, weight=1.0)
    }
    
    session.repositories = {
        repo1_id: state1,
        repo2_id: state2
    }
    
    StatisticalEngine.compute_session_statistics(session)
    
    assert "engineering" in session.statistics
    assert "security" in session.statistics
    
    eng_stats = session.statistics["engineering"]
    assert eng_stats["pillar"] == "engineering"
    assert eng_stats["n"] == 2
    assert eng_stats["mean"] == 90.0
    assert eng_stats["median"] == 90.0
    
    sec_stats = session.statistics["security"]
    assert sec_stats["pillar"] == "security"
    assert sec_stats["n"] == 1
    assert sec_stats["mean"] == 50.0
