"""Tests for R9 (m8): streamed file I/O.

- sha256_of hashes incrementally in 64 KiB chunks and returns the same
  digest as one-shot hashlib.sha256 on files of every size around the
  chunk boundary (including empty and multi-chunk files).
- VaultAPIHandler._send_file streams the file in 64 KiB chunks instead
  of read_bytes()ing it whole: no single wfile.write exceeds 64 KiB,
  the reassembled bytes are identical, and Content-Length still names
  the full file size.
"""

import hashlib
import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from studio_service import vault_rest_api
from studio_service.image_forge import HASH_CHUNK_SIZE, sha256_of
from studio_service.vault_rest_api import SEND_CHUNK_SIZE


class Sha256OfTests(unittest.TestCase):
    def _check(self, size: int) -> None:
        with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
            path = Path(tmp) / f"fixture_{size}.bin"
            path.write_bytes(os.urandom(size))
            self.assertEqual(
                sha256_of(path),
                hashlib.sha256(path.read_bytes()).hexdigest(),
                f"sha256 mismatch for {size}-byte file",
            )

    def test_matches_one_shot_hash(self) -> None:
        for size in (0, 1, 65535, 65536, 65537, 200_000):
            with self.subTest(size=size):
                self._check(size)


class SendFileStreamingTests(unittest.TestCase):
    def _handler_with_recorder(self):
        handler = vault_rest_api.VaultAPIHandler.__new__(
            vault_rest_api.VaultAPIHandler
        )
        writes: list[bytes] = []
        headers: dict[str, str] = {}
        status: list[int] = []

        class Recorder:
            def write(self, data: bytes) -> int:
                writes.append(bytes(data))
                return len(data)

        handler.wfile = Recorder()
        handler.send_response = lambda code: status.append(code)  # type: ignore[method-assign]
        handler.send_header = lambda k, v: headers.__setitem__(k, v)  # type: ignore[method-assign]
        handler.end_headers = lambda: None  # type: ignore[method-assign]
        return handler, writes, headers, status

    def test_streams_in_64k_chunks(self) -> None:
        self.assertEqual(SEND_CHUNK_SIZE, 64 * 1024)
        self.assertEqual(HASH_CHUNK_SIZE, 64 * 1024)
        data = os.urandom(3 * SEND_CHUNK_SIZE + 12345)
        with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
            path = Path(tmp) / "bundle.zip"
            path.write_bytes(data)
            handler, writes, headers, status = self._handler_with_recorder()
            handler._send_file(path, "application/zip")

        self.assertEqual(status, [200])
        self.assertEqual(headers["Content-Type"], "application/zip")
        self.assertEqual(headers["Content-Length"], str(len(data)))
        self.assertTrue(all(len(w) <= SEND_CHUNK_SIZE for w in writes),
                        "a single wfile.write exceeded 64 KiB")
        self.assertGreater(len(writes), 1, "file was sent in a single write")
        self.assertEqual(b"".join(writes), data)

    def test_empty_file(self) -> None:
        with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
            path = Path(tmp) / "empty.zip"
            path.write_bytes(b"")
            handler, writes, headers, status = self._handler_with_recorder()
            handler._send_file(path, "application/zip")
        self.assertEqual(status, [200])
        self.assertEqual(headers["Content-Length"], "0")
        self.assertEqual(b"".join(writes), b"")


if __name__ == "__main__":
    unittest.main()
