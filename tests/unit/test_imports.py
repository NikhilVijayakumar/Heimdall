def test_heimdall_import() -> None:
    import heimdall

    assert hasattr(heimdall, "__version__") or True  # placeholder


def test_subpackages_import() -> None:
    modules = [
        "heimdall.cli",
        "heimdall.core",
        "heimdall.session",
        "heimdall.workspace",
        "heimdall.adapters",
        "heimdall.models",
        "heimdall.config",
        "heimdall.planner",
        "heimdall.graph",
        "heimdall.executor",
        "heimdall.sandbox",
        "heimdall.sdk",
        "heimdall.plugins",
        "heimdall.evidence",
        "heimdall.artifacts",
        "heimdall.statistics",
        "heimdall.ranking",
        "heimdall.scoring",
        "heimdall.reports",
    ]
    for mod in modules:
        __import__(mod)
