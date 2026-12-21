import ctypes
import sys
import unittest
from unittest.mock import Mock, patch

from dan_voice import CopilotKeyListener


class CopilotTests(unittest.TestCase):
    def setUp(self):
        self.press = Mock()
        self.listener = CopilotKeyListener(self.press, Mock())

    def test_only_chord_once_per_press(self):
        consume = self.listener._consume
        keys = {0x5B, 0x10}
        def state(key):
            return 0x8000 if key in keys else 0

        self.assertFalse(consume(0xB7, 0x100, state))
        for modifier in (0x11, 0x12):
            keys.add(modifier)
            self.assertFalse(consume(0x86, 0x100, state))
            keys.remove(modifier)
        keys.remove(0x5B)
        self.assertFalse(consume(0x86, 0x100, state))
        keys.add(0x5C)
        self.assertTrue(consume(0x86, 0x100, state))
        self.assertTrue(consume(0x86, 0x100, state))
        self.press.assert_called_once()
        keys.clear()
        self.assertTrue(consume(0x86, 0x101, state))
        keys.update((0x5B, 0x10))
        self.assertTrue(consume(0x86, 0x104, state))
        self.assertEqual(self.press.call_count, 2)

    @unittest.skipUnless(sys.platform == "win32", "Windows messages")
    def test_registration_and_release(self):
        api = Mock()
        def receive(msg, *_):
            msg._obj.message = 0x312
            msg._obj.wParam = self.listener.HOTKEY_ID
            api.GetMessageW.side_effect = None
            api.GetMessageW.return_value = 0
            return 1

        api.GetMessageW.side_effect = receive
        with patch.object(ctypes, "WinDLL", return_value=api):
            self.listener._run()
        api.RegisterHotKey.assert_called_once_with(None, self.listener.HOTKEY_ID, 0x400C, 0x86)
        self.press.assert_called_once()
        api.UnregisterHotKey.assert_called_once_with(None, self.listener.HOTKEY_ID)

    @unittest.skipUnless(sys.platform == "win32", "Windows messages")
    def test_reserved_chord_fallback_and_cleanup(self):
        api = Mock()
        api.RegisterHotKey.return_value = False
        api.SetWindowsHookExW.return_value = 123
        api.GetAsyncKeyState.side_effect = lambda vk: -32768 if vk in (0x5B, 0x10) else 0
        api.CallNextHookEx.return_value = 0
        def receive(*_):
            callback = api.SetWindowsHookExW.call_args.args[1]
            vk = ctypes.c_uint(0x41)
            self.assertEqual(callback(0, 0x100, ctypes.addressof(vk)), 0)
            api.GetAsyncKeyState.assert_not_called()
            vk.value = 0x86
            self.assertEqual(callback(0, 0x100, ctypes.addressof(vk)), 1)
            return 0

        api.GetMessageW.side_effect = receive
        with patch.object(ctypes, "WinDLL", return_value=api):
            self.listener._run()
        self.press.assert_called_once()
        api.UnhookWindowsHookEx.assert_called_once_with(123)
