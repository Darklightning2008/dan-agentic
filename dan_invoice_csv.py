'''Compatibility import for tools.dan_invoice_csv.'''
import sys
from tools import dan_invoice_csv as implementation

sys.modules[__name__] = implementation
