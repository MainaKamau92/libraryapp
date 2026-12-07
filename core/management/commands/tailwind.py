"""Build the site stylesheet with the Tailwind CSS standalone CLI.

The standalone CLI is a single executable, so no Node.js is needed. This
command downloads a pinned release for the current platform into
``.tailwind/`` (git-ignored), checks it against the release's published
SHA-256 checksum, and runs it.

    python manage.py tailwind build   # one-off build
    python manage.py tailwind watch   # rebuild on every template change

The compiled stylesheet (static/css/site.css) is committed, so running the
site does not need this command; only changing styles does.
"""
import hashlib
import platform
import stat
import subprocess
import tempfile
import urllib.request

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

TAILWIND_VERSION = '4.3.5'

# From https://github.com/tailwindlabs/tailwindcss/releases/download/v4.3.5/sha256sums.txt
CHECKSUMS = {
    'tailwindcss-linux-arm64': 'ffcd0d21dbd7c605dc12743ff0c0b47debc963c86b399674084c1c8f2c96ecad',
    'tailwindcss-linux-x64': 'e47695cee3f0d90623a91f3939b08bdee610eb5ad99340adff9d4145b284d6cc',
    'tailwindcss-macos-arm64': 'f3f4f5d1727e2b693b8f1c9a1492b5dd87008c86ea286bee1589cb458e6235fc',
    'tailwindcss-macos-x64': 'a63702686a3ed048b3135d84a73be49ea9d47f880c9b20e54b3ef60934ad8cdf',
    'tailwindcss-windows-x64.exe': '2803583268c53f4713e89943e211081fddb186c0a4a7d07b5c342c6ae853ec95',
}

DOWNLOAD_URL = 'https://github.com/tailwindlabs/tailwindcss/releases/download/v{version}/{asset}'

ARCHITECTURES = {
    'x86_64': 'x64',
    'amd64': 'x64',
    'arm64': 'arm64',
    'aarch64': 'arm64',
}


def asset_name(system=None, machine=None):
    """Name of the release asset for this platform, e.g. 'tailwindcss-macos-arm64'."""
    system = system or platform.system()
    arch = ARCHITECTURES.get((machine or platform.machine()).lower())
    names = {
        'Darwin': f'tailwindcss-macos-{arch}',
        'Linux': f'tailwindcss-linux-{arch}',
        'Windows': f'tailwindcss-windows-{arch}.exe',
    }
    name = names.get(system)
    if arch is None or name not in CHECKSUMS:
        raise CommandError(
            f'No Tailwind standalone build for {system} {machine or platform.machine()}. '
            'See https://tailwindcss.com/docs/installation/tailwind-cli for alternatives.'
        )
    return name


def sha256(path):
    digest = hashlib.sha256()
    with open(path, 'rb') as file:
        for chunk in iter(lambda: file.read(1024 * 1024), b''):
            digest.update(chunk)
    return digest.hexdigest()


class Command(BaseCommand):
    help = 'Build (or watch) static/css/site.css with the Tailwind CSS standalone CLI.'

    input_path = settings.BASE_DIR / 'core' / 'tailwind' / 'input.css'
    output_path = settings.BASE_DIR / 'static' / 'css' / 'site.css'
    bin_dir = settings.BASE_DIR / '.tailwind'

    def add_arguments(self, parser):
        parser.add_argument('action', choices=['build', 'watch'])

    def handle(self, *args, action, **options):
        executable = self.ensure_executable()
        command = [str(executable), '--input', str(self.input_path), '--output', str(self.output_path)]
        if action == 'watch':
            command.append('--watch')
            self.stdout.write('Watching templates for changes. Press Ctrl+C to stop.')

        try:
            subprocess.run(command, cwd=settings.BASE_DIR, check=True)
        except KeyboardInterrupt:
            pass
        except subprocess.CalledProcessError as error:
            raise CommandError(f'Tailwind exited with status {error.returncode}.')
        except OSError as error:
            raise CommandError(
                f'Could not run {executable}: {error}. The standalone build needs a '
                'glibc-based Linux (not Alpine/musl) and a filesystem that allows executables.'
            )

    def ensure_executable(self):
        name = asset_name()
        executable = self.bin_dir / f'v{TAILWIND_VERSION}' / name
        if executable.exists() and sha256(executable) == CHECKSUMS[name]:
            return executable

        url = DOWNLOAD_URL.format(version=TAILWIND_VERSION, asset=name)
        self.stdout.write(f'Downloading Tailwind CSS v{TAILWIND_VERSION} ({name})...')
        executable.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=executable.parent, delete=False) as tmp:
            tmp_path = executable.parent / tmp.name
            try:
                self.download(url, tmp)
            except BaseException as error:
                # Never leave a partial download behind, even on Ctrl+C.
                tmp.close()
                tmp_path.unlink(missing_ok=True)
                if isinstance(error, Exception):
                    raise CommandError(f'Could not download {url}: {error}') from error
                raise

        actual = sha256(tmp_path)
        if actual != CHECKSUMS[name]:
            tmp_path.unlink()
            raise CommandError(
                f'Checksum mismatch for {name}: expected {CHECKSUMS[name]}, got {actual}. '
                'The download was discarded.'
            )

        tmp_path.replace(executable)
        executable.chmod(executable.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
        return executable

    def download(self, url, file):
        with urllib.request.urlopen(url, timeout=60) as response:
            total = int(response.headers.get('Content-Length') or 0)
            received = 0
            last_reported = -1
            while chunk := response.read(1024 * 1024):
                file.write(chunk)
                received += len(chunk)
                if total:
                    percent = received * 100 // total
                    if percent // 10 > last_reported:
                        last_reported = percent // 10
                        self.stdout.write(f'  {received // 1_000_000} of {total // 1_000_000} MB')
