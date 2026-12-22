'''Compatibility import for tools.dan_time.'''
import sys
from tools import dan_time as implementation

sys.modules[__name__] = implementation
