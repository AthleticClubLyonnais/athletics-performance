# Examples

Runnable scripts for `athletics_performance`. Install the package first
(`pip install athletics_performance`, or `uv sync` in a clone), then run them
from the repository root:

| Script | Shows |
| --- | --- |
| [`01_scores_and_performances.py`](01_scores_and_performances.py) | `Athlete`, `Performance`, World Athletics points, category tables, multilingual event names |
| [`02_club_dashboard.py`](02_club_dashboard.py) | SI-FFA exports → `ClubResult` history → GDPR exclusions → records beaten |

`_synthetic.py` writes a tiny demo club (published records of well-known French athletes, made-up licences and two fictional athletes) so
that every example is self-contained. For the same walkthrough with
explanations, open [`notebooks/club_dashboard.ipynb`](../notebooks/club_dashboard.ipynb).
