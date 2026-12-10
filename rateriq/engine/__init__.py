"""Rating engine - one module per calculation worksheet of the specification.

=======================  ==========================
Worksheet                Module
=======================  ==========================
9. Claims History        :mod:`.claims`
12. Claims Adjustment    :mod:`.adjustment`
13. Experience Rating    :mod:`.experience`
14. Book Rating          :mod:`.book`
15. Pricing Engine       :mod:`.pricing`
16. Scenario Analysis    :mod:`.scenarios`
Validation checks        :mod:`.validation`
Quote commentary         :mod:`.commentary`
=======================  ==========================
"""

from rateriq.engine.rating import rate
from rateriq.engine.scenarios import SCENARIOS, run_scenarios
from rateriq.engine.workbook import rate_workbook

__all__ = ["SCENARIOS", "rate", "rate_workbook", "run_scenarios"]
