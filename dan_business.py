'''Compatibility import for operations.dan_business.'''
import sys
from operations import dan_business as implementation

sys.modules[__name__] = implementation
