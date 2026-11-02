# Test harness: move this process's calendar to FAKE_TODAY (YYYY-MM-DD), keeping the time of day, so date-dependent
# checks can be run as of a later date. Python's date.today() and datetime.today() read the clock through time.time(),
# which is shifted here; datetime.now() reads the C clock directly and is reported unshifted.
import os
if os.environ.get("FAKE_TODAY"):
    import datetime as _dtm
    import time as _tm
    _real_time = _tm.time
    _shift = (_dtm.date.fromisoformat(os.environ["FAKE_TODAY"]) - _dtm.date.fromtimestamp(_real_time())).days * 86400
    _tm.time = lambda: _real_time() + _shift
