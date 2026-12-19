"""Opt-out handling (GDPR) for published athlete data."""

from __future__ import annotations

import os
import re
import unicodedata
from collections.abc import Iterable


def _fold(text: str) -> str:
    """Strip accents (letters keep their base character)."""
    return "".join(
        (unicodedata.normalize("NFKD", c)[0] if c.isalpha() else c) for c in text
    )


class Exclusions:
    """Athletes who asked not to appear in a published page.

    The exclusion file holds one licence number per line: ``123456``
    anonymises the athlete, ``123456;supprimer`` removes the athlete
    altogether; ``#`` starts a comment.  Names of excluded athletes found in
    free text (relay compositions, record holders) are replaced as well.

    Parameters
    ----------
    path : str, optional
        Exclusion file; a missing file means "no exclusion".
    results : iterable of ClubResult
        Results used to learn the names attached to the excluded licences.

    Examples
    --------
    >>> ex = Exclusions(None, [])
    >>> ex.mode("123456") is None
    True
    >>> ex.text("Anna DUPONT, Bea DURAND")
    'Anna DUPONT, Bea DURAND'
    """

    LABEL_TXT = "Athlète anonymisé"

    def __init__(self, path: str | None, results: Iterable) -> None:
        self.modes: dict[str, str] = {}
        if path and os.path.exists(path):
            with open(path, encoding="utf-8") as fh:
                for ln in fh:
                    ln = ln.split("#")[0].strip()
                    if not ln:
                        continue
                    parts = [x.strip() for x in ln.split(";")]
                    lic = re.sub(r"\D", "", parts[0])
                    if lic:
                        self.modes[lic] = (
                            "supprime"
                            if (len(parts) > 1 and parts[1].lower().startswith("suppr"))
                            else "anonyme"
                        )
        self.n = 0
        self.labels: dict[str, str] = {}
        self.supprimes = 0
        names: set[tuple[str, str]] = set()
        found: set[str] = set()
        for h in results:
            lic = str(h.licence or "")
            if lic in self.modes:
                found.add(lic)
                n1, n2 = (h.last_name or "").strip(), (h.first_name or "").strip()
                if n1 and n2:
                    names.add((n1, n2))
        self.absents = sorted(set(self.modes) - found)
        pats = []
        for n1, n2 in names:
            a = r"[\s\-]+".join(
                re.escape(t) for t in re.split(r"[\s\-]+", _fold(n1).lower()) if t
            )
            b = r"[\s\-]+".join(
                re.escape(t) for t in re.split(r"[\s\-]+", _fold(n2).lower()) if t
            )
            pats.append(f"(?:{a}[\\s\\-]+{b}|{b}[\\s\\-]+{a})")
        self.rx = (
            re.compile(r"(?<![^\W\d_])(?:" + "|".join(pats) + r")(?![^\W\d_])")
            if pats
            else None
        )

    def mode(self, licence) -> str | None:
        """Return ``"anonyme"``, ``"supprime"`` or ``None`` for a licence number."""
        return self.modes.get(str(licence or ""))

    def label(self, licence) -> str:
        """Return the stable pseudonym ("Athlète anonyme n° 3") of an anonymised licence."""
        licence = str(licence)
        if licence not in self.labels:
            self.n += 1
            self.labels[licence] = f"Athlète anonyme n° {self.n}"
        return self.labels[licence]

    def text(self, s: str) -> str:
        """Replace the names of excluded athletes found in free text."""
        if not s or not self.rx:
            return s
        f = _fold(s).lower()
        out = []
        i = 0
        for m in self.rx.finditer(f):
            out.append(s[i : m.start()])
            out.append(self.LABEL_TXT)
            i = m.end()
        out.append(s[i:])
        return "".join(out)

    def summary(self) -> str:
        """One-line count of anonymised and removed athletes."""
        a = sum(1 for v in self.modes.values() if v == "anonyme")
        d = sum(1 for v in self.modes.values() if v == "supprime")
        return f"{a} anonymisé(s), {d} supprimé(s)"
