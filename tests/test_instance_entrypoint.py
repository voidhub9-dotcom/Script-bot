"""Entrypoint safety: the guard is held before constructing Discord bot."""
from __future__ import annotations

import tempfile
import types
import unittest
from unittest.mock import MagicMock, patch

import bot
from config import Config
from instance_guard import single_instance


class EntrypointTests(unittest.TestCase):
    def test_refuses_second_process_before_discord_setup(self):
        with tempfile.TemporaryDirectory() as root:
            build=MagicMock()
            fake=types.SimpleNamespace(build_bot=build)
            cfg=Config(data_dir=root,discord_token='fake',openrouter_key='fake')
            with single_instance(root), patch.object(bot.Config,'from_env',return_value=cfg), \
                patch.dict('sys.modules',{'discord_app':fake}), \
                patch.object(bot,'load_env'):
                self.assertEqual(bot.main([]),2)
                build.assert_not_called()

    def test_lock_held_while_bot_runs(self):
        from instance_guard import InstanceAlreadyRunning
        with tempfile.TemporaryDirectory() as root:
            cfg=Config(data_dir=root,discord_token='fake',openrouter_key='fake')
            seen=[]
            def run(*args,**kwargs):
                with self.assertRaises(InstanceAlreadyRunning):
                    with single_instance(root): pass
                seen.append('locked')
            fake_bot=types.SimpleNamespace(run=run)
            fake=types.SimpleNamespace(build_bot=lambda cfg:fake_bot)
            with patch.object(bot.Config,'from_env',return_value=cfg), \
                patch.dict('sys.modules',{'discord_app':fake}), \
                patch.object(bot,'load_env'):
                self.assertEqual(bot.main([]),0)
            self.assertEqual(seen,['locked'])
            with single_instance(root): pass

    def test_insecure_remote_mcp_prevents_startup(self):
        with tempfile.TemporaryDirectory() as root:
            cfg=Config(data_dir=root,discord_token='fake',openrouter_key='fake',
                       mcp_url='http://public.example/mcp',mcp_token='secret')
            with patch.object(bot.Config,'from_env',return_value=cfg), patch.object(bot,'load_env'):
                self.assertEqual(bot.main([]),3)
