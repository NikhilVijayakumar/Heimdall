from enum import StrEnum, auto


class EvidenceType(StrEnum):
    file_exists = auto()
    metric = auto()
    log = auto()
    finding = auto()
    benchmark = auto()
    error = auto()
    info = auto()
    warning = auto()


class Severity(StrEnum):
    info = auto()
    warning = auto()
    error = auto()
    critical = auto()


class RepositoryStatus(StrEnum):
    pending = auto()
    acquired = auto()
    prepared = auto()
    discovered = auto()
    planned = auto()
    executing = auto()
    completed = auto()
    failed = auto()


class DependencyKind(StrEnum):
    required = auto()
    optional = auto()


class Operator(StrEnum):
    le = "<="
    ge = ">="
    eq = "=="
    lt = "<"
    gt = ">"
    between = "between"
    exists = "exists"
    not_exists = "not_exists"


class ArtifactType(StrEnum):
    xml = auto()
    json = auto()
    log = auto()
    html = auto()
    image = auto()
    binary = auto()


class SourceType(StrEnum):
    git = auto()
    zip = auto()
    folder = auto()


class AuditMode(StrEnum):
    single = auto()
    competition = auto()


class OutputFormat(StrEnum):
    markdown = auto()
    html = auto()
    json = auto()
    csv = auto()
