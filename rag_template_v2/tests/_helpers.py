from contextlib import contextmanager
from pathlib import Path
import shutil
from uuid import uuid4


ROOT = Path(__file__).resolve().parents[1]
TEST_TMP_ROOT = ROOT / "outputs" / "test_tmp"
TEST_TMP_ROOT.mkdir(exist_ok=True)


@contextmanager
def workspace_tempdir():
    path = TEST_TMP_ROOT / uuid4().hex
    path.mkdir(parents=True, exist_ok=False)
    try:
        yield path
    finally:
        shutil.rmtree(path, ignore_errors=True)
