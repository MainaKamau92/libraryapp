import hashlib
import io
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import mock

from django.core.management import CommandError, call_command
from django.test import SimpleTestCase

from core.management.commands import tailwind


class AssetNameTests(SimpleTestCase):
    def test_supported_platforms(self):
        cases = [
            ('Darwin', 'arm64', 'tailwindcss-macos-arm64'),
            ('Darwin', 'x86_64', 'tailwindcss-macos-x64'),
            ('Linux', 'x86_64', 'tailwindcss-linux-x64'),
            ('Linux', 'aarch64', 'tailwindcss-linux-arm64'),
            ('Windows', 'AMD64', 'tailwindcss-windows-x64.exe'),
        ]
        for system, machine, expected in cases:
            with self.subTest(system=system, machine=machine):
                self.assertEqual(tailwind.asset_name(system, machine), expected)

    def test_unsupported_platform(self):
        with self.assertRaises(CommandError):
            tailwind.asset_name('Windows', 'arm64')
        with self.assertRaises(CommandError):
            tailwind.asset_name('FreeBSD', 'x86_64')

    def test_every_asset_has_a_sha256_checksum(self):
        for name, checksum in tailwind.CHECKSUMS.items():
            with self.subTest(name=name):
                self.assertRegex(checksum, r'^[0-9a-f]{64}$')


class FakeResponse(io.BytesIO):
    def __init__(self, data):
        super().__init__(data)
        self.headers = {'Content-Length': str(len(data))}

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class DownloadTests(SimpleTestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.bin_dir = Path(tmp.name)
        # Use a fixed platform so these tests also run where Tailwind has no build.
        self.name = 'tailwindcss-linux-x64'
        for patcher in (
            mock.patch.object(tailwind.Command, 'bin_dir', self.bin_dir),
            mock.patch.object(tailwind, 'asset_name', return_value=self.name),
        ):
            patcher.start()
            self.addCleanup(patcher.stop)

    def run_with_download(self, data, checksum, urlopen=None, run_side_effect=None):
        checksums = {**tailwind.CHECKSUMS, self.name: checksum}
        urlopen = urlopen or mock.Mock(return_value=FakeResponse(data))
        with (
            mock.patch.object(tailwind, 'CHECKSUMS', checksums),
            mock.patch.object(tailwind.urllib.request, 'urlopen', urlopen),
            mock.patch.object(tailwind.subprocess, 'run', side_effect=run_side_effect) as run,
        ):
            call_command('tailwind', 'build', stdout=io.StringIO())
        return run

    def version_dir_contents(self):
        return list((self.bin_dir / f'v{tailwind.TAILWIND_VERSION}').iterdir())

    def test_verified_download_is_installed_and_run(self):
        data = b'fake tailwind binary'
        run = self.run_with_download(data, hashlib.sha256(data).hexdigest())
        executable = self.bin_dir / f'v{tailwind.TAILWIND_VERSION}' / self.name
        self.assertEqual(executable.read_bytes(), data)
        command = run.call_args.args[0]
        self.assertEqual(command[0], str(executable))
        self.assertIn('--output', command)
        self.assertNotIn('--watch', command)

    def test_checksum_mismatch_is_rejected_and_discarded(self):
        with self.assertRaisesMessage(CommandError, 'Checksum mismatch'):
            self.run_with_download(b'tampered', '0' * 64)
        self.assertEqual(self.version_dir_contents(), [])

    def test_interrupted_download_leaves_no_partial_file(self):
        class Interrupted(FakeResponse):
            def read(self, size=-1):
                raise KeyboardInterrupt

        with self.assertRaises(KeyboardInterrupt):
            self.run_with_download(b'', '0' * 64, urlopen=mock.Mock(return_value=Interrupted(b'x')))
        self.assertEqual(self.version_dir_contents(), [])

    def test_failed_download_is_reported_and_cleaned_up(self):
        import http.client

        class Broken(FakeResponse):
            def read(self, size=-1):
                raise http.client.IncompleteRead(b'partial')

        with self.assertRaisesMessage(CommandError, 'Could not download'):
            self.run_with_download(b'', '0' * 64, urlopen=mock.Mock(return_value=Broken(b'x')))
        self.assertEqual(self.version_dir_contents(), [])

    def test_binary_that_cannot_start_gives_a_clear_error(self):
        data = b'fake tailwind binary'
        with self.assertRaisesMessage(CommandError, 'Could not run'):
            self.run_with_download(
                data, hashlib.sha256(data).hexdigest(), run_side_effect=FileNotFoundError(2, 'No such file')
            )
