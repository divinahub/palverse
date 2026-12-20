"""Add verified Windows wheels to the agent's isolated Python zip, without executing installer code."""
from pathlib import Path
import hashlib
import json
import sys
import urllib.request
import zipfile

here = Path(__file__).resolve().parent


def wheel(name, digest):
    arch = 'arm64' if 'win_arm64' in name else 'amd64'
    dest = here.parent / '.cache' / ('rtc-' + arch) / name
    if not dest.exists():
        project, version = name.split('-')[:2]
        with urllib.request.urlopen(f'https://pypi.org/pypi/{project}/{version}/json', timeout=30) as response:
            item = next(s for s in json.load(response)['urls'] if s['filename'] == name)
        if not item['url'].startswith('https://files.pythonhosted.org/') or item['digests']['sha256'] != digest:
            raise ValueError('Unexpected wheel metadata: ' + name)
        with urllib.request.urlopen(item['url'], timeout=90) as response:
            data = response.read()
        if hashlib.sha256(data).hexdigest() != digest:
            raise ValueError('Invalid wheel download: ' + name)
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(data)
    if hashlib.sha256(dest.read_bytes()).hexdigest() != digest:
        raise ValueError('Invalid wheel cache: ' + name)
    return dest


def package(target, arch):
    if arch not in ('amd64', 'arm64'):
        raise ValueError(arch)
    with zipfile.ZipFile(target, 'a', zipfile.ZIP_DEFLATED) as bundle:
        bundle.write(here.parent / 'desktop_rtc.py', 'desktop_rtc.py')
        for line in (here / 'rtc-wheels.lock').read_text().splitlines():
            digest, name = line.split()
            # No Windows ARM64 crc32c binary. Use the package's built-in Python implementation.
            pure_crc = arch == 'arm64' and name.startswith('google_crc32c-')
            if not (pure_crc or name.endswith('-any.whl') or name.endswith('-win_' + arch + '.whl')):
                continue
            with zipfile.ZipFile(wheel(name, digest)) as archive:
                for f in archive.namelist():
                    if f.endswith('/') or (pure_crc and f.lower().endswith(('.pyd', '.dll'))):
                        continue
                    if f in bundle.NameToInfo or '..' in Path(f).parts or Path(f).is_absolute():
                        raise ValueError('Unexpected archive entry: ' + f)
                    bundle.writestr(f, archive.read(f))


if __name__ == '__main__':
    package(*sys.argv[1:])
