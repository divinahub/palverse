"""Runs every api-py/tests/*_test.py script under pytest, each in its own process with a throwaway environment
(temporary secrets and files, in-memory Mongo in the tests themselves). Nothing leaves this machine.

    pip install -r api-py/requirements.txt -r api-py/requirements-dev.txt
    pytest api-py/tests                 # all of them
    pytest api-py/tests -k staff_wiring # one

Skipped unless switched on: tests against a running server (PV_TEST_LIVE=1, see each file), tests that call outside services
(PV_TEST_NETWORK=1) and video rendering when this machine's ffmpeg has no subtitles filter (the API image and CI have it)."""
import os, shutil, subprocess, sys
from pathlib import Path
import pytest

HERE = Path(__file__).resolve().parent
API = HERE.parent
SCRIPTS = sorted(p.name for p in HERE.glob('*_test.py'))
LIVE = {'protocol_test.py'}           # a deployed Palverse: PV_BASE, PV_SECRETS_DIR
NETWORK = {'video_render_test.py'}    # Microsoft Edge text-to-speech
FFMPEG = {'video_maker_test.py'}      # ffmpeg with the subtitles/ass filters (libass)


def ffmpeg_subtitles():
    if not shutil.which('ffmpeg'): return False
    out = subprocess.run(['ffmpeg', '-hide_banner', '-filters'], capture_output=True, text=True).stdout
    return ' subtitles ' in out


@pytest.fixture(scope='session')
def env(tmp_path_factory):
    sec, files = tmp_path_factory.mktemp('secrets'), tmp_path_factory.mktemp('files')
    (sec / 'password.txt').write_text('test-password-not-secret')
    (sec / 'ingest-token.txt').write_text('test-ingest-token')
    return {**os.environ, 'PV_SRV': str(API), 'PYTHONPATH': str(API), 'PV_SITE': str(API.parent / 'site'), 'PV_APP': str(API.parent / 'api'),
            'PV_SECRETS': str(sec), 'PV_FILES_DIR': str(files), 'PV_OWNER_EMAIL': 'owner@pv.io', 'MONGO_URL': 'mongodb://unused',
            'PV_WORKERS': '0'}


@pytest.mark.parametrize('script', SCRIPTS)
def test_script(script, env):
    if script in LIVE and os.environ.get('PV_TEST_LIVE') != '1': pytest.skip('needs a running Palverse (PV_TEST_LIVE=1)')
    if script in NETWORK and os.environ.get('PV_TEST_NETWORK') != '1': pytest.skip('calls an outside service (PV_TEST_NETWORK=1)')
    if script in FFMPEG and not ffmpeg_subtitles(): pytest.skip('ffmpeg without the subtitles filter')
    r = subprocess.run([sys.executable, str(HERE / script)], cwd=str(API.parent), env=env, capture_output=True, text=True, timeout=600)
    assert r.returncode == 0, f'{script} failed:\n{r.stdout[-4000:]}\n{r.stderr[-6000:]}'
