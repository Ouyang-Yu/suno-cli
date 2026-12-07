"""Offline unit tests for suno_mcp.cli."""

from __future__ import annotations

import argparse
import base64
import hashlib
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from suno_mcp import cli


class SunoCliTests(unittest.TestCase):
    def test_parse_sse_single_and_multiline_events(self) -> None:
        raw = (
            b'event: message\ndata: {"jsonrpc":"2.0","method":"notifications/progress"}\n\n'
            b'event: message\ndata: {"jsonrpc":"2.0","id":2,\n'
            b'data: "result":{"ok":true}}\n\n'
        )
        msg = cli.parse_sse_response(raw, 2)
        self.assertEqual(msg, {"jsonrpc": "2.0", "id": 2, "result": {"ok": True}})

    def test_build_controls_preserves_zero(self) -> None:
        ns = argparse.Namespace(
            variety=0,
            weirdness=None,
            style_influence=0.85,
            audio_influence=None,
        )
        self.assertEqual(cli._build_controls(ns), {"variety": 0, "style_influence": 0.85})

    def test_build_controls_returns_none_when_unset(self) -> None:
        ns = argparse.Namespace(
            variety=None,
            weirdness=None,
            style_influence=None,
            audio_influence=None,
        )
        self.assertIsNone(cli._build_controls(ns))

    def test_pkce_pair_matches_s256(self) -> None:
        verifier, challenge = cli._pkce_pair()
        expected = (
            base64.urlsafe_b64encode(hashlib.sha256(verifier.encode("ascii")).digest())
            .rstrip(b"=")
            .decode("ascii")
        )
        self.assertEqual(challenge, expected)

    def test_save_and_load_auth_permissions(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            auth_path = Path(tmpdir) / "nested" / "auth.json"
            with mock.patch.object(cli, "AUTH_FILE", auth_path):
                cli.save_auth({"access_token": "tok-123", "expires_at": 9999999999})
                loaded = cli.load_auth()
                self.assertEqual(loaded, {"access_token": "tok-123", "expires_at": 9999999999})
                if os.name != "nt":
                    self.assertEqual(auth_path.stat().st_mode & 0o777, 0o600)

    def test_extract_clip_ids(self) -> None:
        self.assertEqual(cli._extract_clip_ids({"clip_ids": ["a", "b"]}), ["a", "b"])
        self.assertEqual(cli._extract_clip_ids({"id": "solo"}), ["solo"])
        self.assertEqual(cli._extract_clip_ids({}), [])

    def test_parser_smoke(self) -> None:
        parser = cli.build_parser()
        args = parser.parse_args(
            ["create", "--title", "Demo", "--style", "jazz", "--variety", "0", "--wait"]
        )
        self.assertEqual(args.command, "create")
        self.assertEqual(args.variety, 0)
        self.assertEqual(args.wait, "complete")

        args_cover = parser.parse_args(["cover", "clip-1", "--style", "rock", "--wait", "playable"])
        self.assertEqual(args_cover.clip_id, "clip-1")
        self.assertEqual(args_cover.wait, "playable")


if __name__ == "__main__":
    unittest.main()
