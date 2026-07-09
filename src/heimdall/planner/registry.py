from __future__ import annotations

from heimdall.models.plugin import PluginMetadata


class PluginRegistry:
    def __init__(self) -> None:
        self._plugins: dict[str, PluginMetadata] = {}
        self._duplicates: dict[str, int] = {}

    def register(self, metadata: PluginMetadata) -> None:
        name = metadata.name
        if name in self._plugins:
            self._duplicates[name] = self._duplicates.get(name, 1) + 1
        self._plugins[name] = metadata

    def get_plugin(self, name: str) -> PluginMetadata | None:
        return self._plugins.get(name)

    def get_plugins(self) -> list[PluginMetadata]:
        return list(self._plugins.values())

    def discover(self) -> None:
        """Discover plugins via entry points (not yet implemented)."""
        pass

    def validate_all(self) -> list[str]:
        errors: list[str] = []

        for name, count in self._duplicates.items():
            if count > 1:
                errors.append(f"Duplicate plugin name: {name} (registered {count} times)")

        for metadata in self._plugins.values():
            if not metadata.pillar:
                errors.append(f"Plugin '{metadata.name}' has no pillar set")

            for req in metadata.requires_plugins:
                if req not in self._plugins:
                    errors.append(
                        f"Plugin '{metadata.name}' requires unknown plugin '{req}'"
                    )

        return errors
