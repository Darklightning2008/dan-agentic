'''Compatibility import for operations.dan_objectives.'''
import sys
from operations import dan_objectives as implementation

sys.modules[__name__] = implementation
