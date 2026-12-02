"""trendsfetch: Google Trends for Python, a maintained drop-in replacement for pytrends."""

from .exceptions import ApifyError, ResponseError, TooManyRequestsError, TrendsFetchError
from .request import TrendReq

__version__ = "1.3.0"
__all__ = ["TrendReq", "TrendsFetchError", "ResponseError", "TooManyRequestsError", "ApifyError", "__version__"]
