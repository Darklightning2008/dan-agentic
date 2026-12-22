'''Compatibility import for modules.dan_agent_memory.'''
import sys
from modules import dan_agent_memory as implementation

sys.modules[__name__] = implementation
