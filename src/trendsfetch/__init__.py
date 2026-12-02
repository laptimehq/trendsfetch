"""trendsfetch: Google Trends for Python, a maintained drop-in replacement for pytrends."""

from .exceptions import ApifyError, ResponseError, TooManyRequestsError, TrendsFetchError
from .request import TrendReq

__version__ = "0.1.1"
__all__ = ["TrendReq", "TrendsFetchError", "ResponseError", "TooManyRequestsError", "ApifyError", "__version__"]
