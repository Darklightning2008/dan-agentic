'''Compatibility import for workflow.dan_workflows.'''
import sys
from workflow import dan_workflows as implementation

sys.modules[__name__] = implementation
