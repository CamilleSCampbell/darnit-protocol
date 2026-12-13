"""darnit ask-humans: an MCP server that lets an AI agent ask real people, run as a tiny darnit operator."""
import sys
from pathlib import Path

# Run straight from a clone of darnit-protocol: the reference implementation lives beside this package.
_REFERENCE = Path(__file__).resolve().parents[2] / "reference" / "python"
if _REFERENCE.is_dir() and str(_REFERENCE) not in sys.path:
    sys.path.insert(0, str(_REFERENCE))

__version__ = "0.1.0"
