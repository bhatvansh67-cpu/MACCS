from enum import StrEnum


class MemberRole(StrEnum):
    OWNER = "owner"
    ADMIN = "admin"
    MEMBER = "member"


class VerificationStatus(StrEnum):
    """Intrinsic truth status — separate from commit-relative FreshnessStatus."""

    VERIFIED = "verified"
    PROPOSED = "proposed"
    UNVERIFIED = "unverified"
    HISTORICAL = "historical"
    CONFLICTED = "conflicted"


class FreshnessStatus(StrEnum):
    """Evaluated relative to a target branch and commit SHA."""

    CURRENT = "current"
    NEEDS_REVALIDATION = "needs_revalidation"
    INVALIDATED = "invalidated"
    HISTORICAL = "historical"
    UNKNOWN = "unknown"


class ContextType(StrEnum):
    IMPLEMENTATION_FACT = "implementation_fact"
    ARCHITECTURE_DECISION = "architecture_decision"
    INTERFACE = "interface"
    TASK_STATE = "task_state"
    ISSUE = "issue"
    DISCOVERY = "discovery"


class SourceType(StrEnum):
    COMMIT = "commit"
    FILE = "file"
    AGENT = "agent"
    DEVELOPER = "developer"
    ISSUE = "issue"
    TEST = "test"
    PARSER = "parser"


class EntityType(StrEnum):
    FILE = "file"
    MODULE = "module"
    CLASS = "class"
    FUNCTION = "function"
    METHOD = "method"
    INTERFACE = "interface"
    TYPE_ALIAS = "type_alias"
    EXPORT = "export"
    API = "api"
    SCHEMA = "schema"
    PACKAGE = "package"


class EdgeType(StrEnum):
    IMPORTS = "imports"
    REEXPORTS = "reexports"
    CALLS = "calls"
    INHERITS = "inherits"
    IMPLEMENTS = "implements"
    REFERENCES = "references"
    DEFINES = "defines"
    USES_SCHEMA = "uses_schema"
    DEPENDS_ON = "depends_on"
    TESTS = "tests"


class JobStatus(StrEnum):
    PENDING = "pending"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    DEAD_LETTER = "dead_letter"
