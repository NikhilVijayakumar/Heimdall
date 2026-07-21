from pathlib import Path

import yaml
from pydantic import ValidationError

from heimdall.models.profile import AuditProfile


class ProfileManagerError(Exception):
    pass


class ProfileManager:
    """Manages loading and resolving Heimdall Audit Profiles."""

    @classmethod
    def get_rules_dir(cls) -> Path:
        return Path(__file__).parent / "rules"

    @classmethod
    def get_rules(cls) -> list[dict[str, object]]:
        """Load all scoring rules from the rules directory."""
        all_rules: list[dict[str, object]] = []
        rules_dir = cls.get_rules_dir()
        if not rules_dir.exists():
            return all_rules
        for yaml_file in sorted(rules_dir.glob("*.yaml")):
            try:
                data = yaml.safe_load(yaml_file.read_text()) or {}
                all_rules.extend(data.get("rules", []))
            except Exception:
                pass
        return all_rules

    @classmethod
    def get_built_in_dir(cls) -> Path:
        return Path(__file__).parent / "profiles"

    @classmethod
    def get_profile(cls, name_or_path: str) -> AuditProfile:
        """
        Loads a profile by name (from built-ins) or by file path.
        Resolves 'extends' recursively.
        """
        raw_dict = cls._load_raw(name_or_path)

        # Resolve extensions
        resolved_dict = cls._resolve_extends(raw_dict, set())

        try:
            return AuditProfile.model_validate(resolved_dict)
        except ValidationError as e:
            msg = f"Profile validation failed for '{name_or_path}': {e}"
            raise ProfileManagerError(msg) from e

    @classmethod
    def _load_raw(cls, name_or_path: str) -> dict[str, object]:
        path = Path(name_or_path)

        # If it's a file that exists, load it directly
        if path.exists() and path.is_file():
            try:
                return yaml.safe_load(path.read_text()) or {}
            except Exception as e:
                msg = f"Failed to load profile file '{path}': {e}"
                raise ProfileManagerError(msg) from e

        # Try built-ins
        built_in_path = cls.get_built_in_dir() / f"{name_or_path}.yaml"
        if built_in_path.exists():
            try:
                return yaml.safe_load(built_in_path.read_text()) or {}
            except Exception as e:
                msg = f"Failed to load built-in profile '{name_or_path}': {e}"
                raise ProfileManagerError(msg) from e

        msg = f"Profile '{name_or_path}' not found locally or in built-ins."
        raise ProfileManagerError(msg)

    @classmethod
    def _resolve_extends(cls, current: dict[str, object], seen: set[str]) -> dict[str, object]:
        name = current.get("name", "unknown")

        if name in seen:
            msg = f"Circular dependency detected in profile extensions: {name}"
            raise ProfileManagerError(msg)

        seen.add(str(name))

        extends = current.get("extends")
        if not extends or not isinstance(extends, str):
            return current

        parent_raw = cls._load_raw(extends)
        parent_resolved = cls._resolve_extends(parent_raw, seen)

        # Merge dictionaries: current overrides parent
        return cls._deep_merge(parent_resolved, current)

    @staticmethod
    def _deep_merge(parent: dict[str, object], child: dict[str, object]) -> dict[str, object]:
        """
        Deep merges child into parent. Child values override parent values.
        Lists are not merged; child list replaces parent list.
        """
        merged = parent.copy()

        for key, value in child.items():
            existing = merged.get(key)
            if isinstance(existing, dict) and isinstance(value, dict):
                merged[key] = ProfileManager._deep_merge(existing, value)
            else:
                merged[key] = value

        return merged
