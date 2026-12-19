import tempfile
import uuid
from pathlib import Path
from .settings import *

DATABASES["default"]["TEST"]={"NAME":str(Path(tempfile.gettempdir())/f"kream-tests-{uuid.uuid4().hex}.sqlite3")}

