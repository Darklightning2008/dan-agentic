'''Compatibility import for workflow.dan_csv_arrivals.'''
import sys
from workflow import dan_csv_arrivals as implementation

sys.modules[__name__] = implementation
