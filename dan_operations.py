'''Compatibility import for operations.dan_operations.'''
import sys
from operations import dan_operations as implementation

sys.modules[__name__] = implementation
