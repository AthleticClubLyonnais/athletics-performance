"""Collect warnings and errors raised while reading and checking club data."""

from __future__ import annotations


class Diagnostics:
    """Accumulate warnings and errors during an import or a build.

    Readers and builders of this package never raise on questionable input
    data: they record a message here and carry on, so that a whole data set
    can be checked in one pass and reported together.

    Parameters
    ----------
    echo : bool, default True
        Print each message as it is recorded (``!`` for warnings, ``✗`` for
        errors, ``i`` for information).

    Examples
    --------
    >>> d = Diagnostics(echo=False)
    >>> d.warn("unexpected column")
    >>> d.ok
    True
    >>> d.error("file is empty")
    >>> d.ok
    False
    """

    def __init__(self, echo: bool = True) -> None:
        self.echo = echo
        self.warnings: list[str] = []
        self.errors: list[str] = []

    @property
    def ok(self) -> bool:
        """``True`` when no error has been recorded (warnings are tolerated)."""
        return not self.errors

    def warn(self, message: str) -> None:
        """Record a warning."""
        self.warnings.append(message)
        if self.echo:
            print("  ! " + message)

    def error(self, message: str) -> None:
        """Record an error."""
        self.errors.append(message)
        if self.echo:
            print("  ✗ " + message)

    def info(self, message: str) -> None:
        """Print an informational message (not stored)."""
        if self.echo:
            print(message)

    def __repr__(self) -> str:
        return f"Diagnostics(warnings={len(self.warnings)}, errors={len(self.errors)})"
