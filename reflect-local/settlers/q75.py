import os
import sys
from unittest.mock import patch

sys.path.insert(0, "zreflect")
import trust

has_fn = callable(getattr(trust, "default_system_pub_dir", None))
with patch.object(os, "name", "nt"), patch.dict(os.environ, {"ProgramData": "C:/ProgramData"}):
    ok_win = has_fn and "ProgramData" in str(trust.default_system_pub_dir())
sys.exit(0 if has_fn and ok_win else 1)
