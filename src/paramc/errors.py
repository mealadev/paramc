"""Custom exceptions for paramc."""


class ParamcError(Exception):
    """Base exception for all paramc errors."""


class LoomSyntaxError(ParamcError):
    """Raised when a .loom file contains invalid syntax or tokens."""

    def __init__(self, message: str, file_path: str = "<string>", line: int = 0, col: int = 0):
        loc = f"{file_path}:{line}:{col}" if line > 0 else file_path
        super().__init__(f"{loc}: {message}")
        self.file_path = file_path
        self.line = line
        self.col = col


class IncludeResolutionError(ParamcError):
    """Raised when an included .loom file cannot be found or forms a dependency cycle."""


class ValidationError(ParamcError):
    """Raised when resolved parameters violate firmware schema rules."""

    def __init__(self, issues: list[str]):
        self.issues = issues
        formatted = "\n".join(f"  - {issue}" for issue in issues)
        super().__init__(f"Parameter validation failed with {len(issues)} error(s):\n{formatted}")
