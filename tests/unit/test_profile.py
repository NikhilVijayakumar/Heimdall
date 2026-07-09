import pytest
import os
from pathlib import Path
from pydantic import ValidationError

from heimdall.config.profile import ProfileManager, ProfileManagerError
from heimdall.models.profile import AuditProfile


def test_load_built_in_default() -> None:
    profile = ProfileManager.get_profile("default")
    assert profile.name == "default"
    assert profile.version == "0.1.0"
    assert profile.bonus_cap == 0.0
    assert profile.ranking_normalization == 0.0

def test_load_built_in_competition() -> None:
    profile = ProfileManager.get_profile("competition")
    assert profile.name == "competition"
    # Competition extends default, but wait, competition.yaml specifies bonus_cap 0.2
    assert profile.bonus_cap == 0.2
    assert profile.ranking_normalization == 20.0

def test_custom_profile_loading(tmp_path: Path) -> None:
    custom_yaml = """
name: custom-audit
display_name: Custom Audit Profile
extends: default
bonus_cap: 0.5
weights:
  engineering: 2.0
"""
    profile_path = tmp_path / "custom.yaml"
    profile_path.write_text(custom_yaml)
    
    profile = ProfileManager.get_profile(str(profile_path))
    assert profile.name == "custom-audit"
    assert profile.bonus_cap == 0.5
    # Should inherit output_formats from default
    assert "markdown" in [f.value for f in profile.output_formats]
    assert profile.weights == {"engineering": 2.0}

def test_circular_dependency(tmp_path: Path) -> None:
    yaml1 = """
name: one
extends: two
"""
    yaml2 = """
name: two
extends: one
"""
    path1 = tmp_path / "one.yaml"
    path2 = tmp_path / "two.yaml"
    
    path1.write_text(yaml1.replace("two", str(path2)))
    path2.write_text(yaml2.replace("one", str(path1)))
    
    with pytest.raises(ProfileManagerError, match="Circular dependency"):
        ProfileManager.get_profile(str(path1))

def test_invalid_profile(tmp_path: Path) -> None:
    yaml_bad = """
name: bad
bonus_cap: "not-a-float"
"""
    path = tmp_path / "bad.yaml"
    path.write_text(yaml_bad)
    
    with pytest.raises(ProfileManagerError, match="Profile validation failed"):
        ProfileManager.get_profile(str(path))

def test_nonexistent_profile() -> None:
    with pytest.raises(ProfileManagerError, match="not found locally or in built-ins"):
        ProfileManager.get_profile("does-not-exist-profile-1234")
