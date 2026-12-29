
# Portfolio safety gate: external runtime is not part of offline verification.
import os
if os.environ.get("TA_V5_ENABLE_EXTERNAL_RUNTIME") != "1":
    raise RuntimeError("External runtime disabled in this portfolio; offline tests only")

import time,traceback
from unified_preview import main
if __name__=='__main__':
    while True:
        try: main()
        except KeyboardInterrupt: break
        except Exception: traceback.print_exc()
        time.sleep(30)
