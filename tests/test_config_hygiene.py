"""Config hygiene (M44/P42).

- The DAW host/port live in FoundryConfig and _daw_rpc honours
  them (no import-time module globals).
- VENV_HUB_DIR / OLLAMA_MODELS are deleted: nothing ever loaded a
  venv or a model from them.
- A garbage numeric env var warns and falls back to the default
  instead of crashing the import.
"""

import json
import os
import socket
import sys
import threading
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from studio_service.foundry_config import FoundryConfig, _env_float, _env_int
from studio_service import tcs_audio_bridge as bridge


def _serve(sock):
    """Fake DAW: read the request line, answer one state response."""
    try:
        request = b""
        while b"\n" not in request:
            data = sock.recv(4096)
            if not data:
                return
            request += data
        payload = json.dumps({"jsonrpc": "2.0", "id": 1, "result": {"state": "ready"}}).encode() + b"\n"
        sock.sendall(payload)
    except OSError:
        pass
    finally:
        try:
            sock.close()
        except OSError:
            pass


class TestNumericEnvParsing(unittest.TestCase):
    def test_valid_values_parse(self):
        with mock.patch.dict(os.environ, {"VAULT_API_PORT": "9999", "OLLAMA_TEMPERATURE": "0.7"}):
            self.assertEqual(_env_int("VAULT_API_PORT", 8787), 9999)
            self.assertEqual(_env_float("OLLAMA_TEMPERATURE", 0.25), 0.7)

    def test_unset_value_uses_default(self):
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("VAULT_API_PORT", None)
            self.assertEqual(_env_int("VAULT_API_PORT", 8787), 8787)

    def test_garbage_warns_and_falls_back(self):
        with mock.patch.dict(os.environ, {"VAULT_API_PORT": "not-a-port"}):
            with self.assertWarns(UserWarning) as ctx:
                self.assertEqual(_env_int("VAULT_API_PORT", 8787), 8787)
            self.assertIn("VAULT_API_PORT", str(ctx.warning))
        with mock.patch.dict(os.environ, {"TCS_DAW_PORT": "nine"}):
            with self.assertWarns(UserWarning):
                self.assertEqual(_env_int("TCS_DAW_PORT", 9450), 9450)
        with mock.patch.dict(os.environ, {"OLLAMA_TEMPERATURE": "warm"}):
            with self.assertWarns(UserWarning):
                self.assertEqual(_env_float("OLLAMA_TEMPERATURE", 0.25), 0.25)


class TestDeletedFields(unittest.TestCase):
    def test_dead_path_fields_are_gone(self):
        cfg = FoundryConfig()
        self.assertFalse(hasattr(cfg, "venv_hub_dir"))
        self.assertFalse(hasattr(cfg, "ollama_models_dir"))
        with self.assertRaises(TypeError):
            FoundryConfig(venv_hub_dir="/tmp")
        with self.assertRaises(TypeError):
            FoundryConfig(ollama_models_dir="/tmp")

    def test_no_dead_fields_in_public_config(self):
        from studio_service.forge_pipeline import _public_config
        public = _public_config(FoundryConfig())
        self.assertNotIn("venv_hub_dir_exists", public)
        self.assertNotIn("ollama_models_dir_exists", public)
        self.assertIn("tcs_repo_dir_exists", public)


class TestDawAddressFromConfig(unittest.TestCase):
    def _rpc_with_server(self, cfg):
        client, server = socket.socketpair()
        thread = threading.Thread(target=_serve, args=(server,), daemon=True)
        thread.start()
        try:
            with mock.patch.object(bridge.socket, "create_connection", return_value=client) as create:
                result = bridge._daw_rpc("daw.get_state", {}, timeout=5, cfg=cfg)
            return result, create
        finally:
            try:
                client.close()
            except OSError:
                pass
            thread.join(timeout=5)

    def test_daw_rpc_connects_to_config_address(self):
        cfg = FoundryConfig(tcs_daw_host="127.0.0.1", tcs_daw_port=19999)
        result, create = self._rpc_with_server(cfg)
        self.assertEqual(result, {"state": "ready"})
        create.assert_called_once_with(("127.0.0.1", 19999), timeout=4)

    def test_daw_rpc_without_cfg_uses_default_address(self):
        result, create = self._rpc_with_server(None)
        self.assertEqual(result, {"state": "ready"})
        create.assert_called_once_with(("127.0.0.1", 9450), timeout=4)

    def test_no_daw_globals_remain(self):
        self.assertFalse(hasattr(bridge, "DAW_HOST"))
        self.assertFalse(hasattr(bridge, "DAW_PORT"))

    def test_probe_reports_config_daw_address(self):
        # Closed ports everywhere, so the probe fails fast.
        cfg = FoundryConfig(
            tcs_daw_host="127.0.0.1",
            tcs_daw_port=19998,
            tcs_api_url="http://127.0.0.1:1",
        )
        probe = bridge.probe_tcs(cfg)
        self.assertEqual(probe["tcs_daw_ipc"], "127.0.0.1:19998")
        self.assertFalse(probe["tcs_daw_ipc_online"])
        # The empty-repo-dir trap (P41): an unconfigured repo dir
        # must not report as existing.
        self.assertFalse(probe["tcs_repo_exists"])


if __name__ == "__main__":
    unittest.main()
