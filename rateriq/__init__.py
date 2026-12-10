"""RaterIQ - a Python replica of the Advanced Liability Pricing Rater workbook.

The package is split into:

* ``rateriq.data``    - synthetic reference tables and claims history (JSON) + loaders
* ``rateriq.models``  - input models, reference tables and result structures
* ``rateriq.engine``  - the rating calculations, one module per calculation worksheet
* ``rateriq.web``     - the FastAPI web application (17 worksheet pages + JSON API)

All rates and claims are synthetic. This is a demonstration model and must not be
treated as an actuarially approved pricing tool.
"""

__version__ = "1.0.0"
