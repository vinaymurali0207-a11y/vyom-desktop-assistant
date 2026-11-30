import unittest
from unittest.mock import patch, MagicMock
from actions import keyboard_actions

class TestKeyboardActions(unittest.TestCase):

    @patch("actions.keyboard_actions.pyautogui")
    def test_shortcuts(self, mock_pyautogui):
        self.assertEqual(keyboard_actions.keyboard_copy()["success"], True)
        mock_pyautogui.hotkey.assert_called_with("ctrl", "c")

        self.assertEqual(keyboard_actions.keyboard_paste()["success"], True)
        mock_pyautogui.hotkey.assert_called_with("ctrl", "v")

        self.assertEqual(keyboard_actions.keyboard_cut()["success"], True)
        mock_pyautogui.hotkey.assert_called_with("ctrl", "x")

        self.assertEqual(keyboard_actions.keyboard_undo()["success"], True)
        mock_pyautogui.hotkey.assert_called_with("ctrl", "z")

        self.assertEqual(keyboard_actions.keyboard_redo()["success"], True)
        mock_pyautogui.hotkey.assert_called_with("ctrl", "y")

        self.assertEqual(keyboard_actions.keyboard_save()["success"], True)
        mock_pyautogui.hotkey.assert_called_with("ctrl", "s")

        self.assertEqual(keyboard_actions.keyboard_save_as()["success"], True)
        mock_pyautogui.hotkey.assert_called_with("ctrl", "shift", "s")

        self.assertEqual(keyboard_actions.keyboard_select_all()["success"], True)
        mock_pyautogui.hotkey.assert_called_with("ctrl", "a")

        self.assertEqual(keyboard_actions.keyboard_find()["success"], True)
        mock_pyautogui.hotkey.assert_called_with("ctrl", "f")

        self.assertEqual(keyboard_actions.keyboard_replace()["success"], True)
        mock_pyautogui.hotkey.assert_called_with("ctrl", "h")

        self.assertEqual(keyboard_actions.keyboard_print()["success"], True)
        mock_pyautogui.hotkey.assert_called_with("ctrl", "p")

        self.assertEqual(keyboard_actions.keyboard_new()["success"], True)
        mock_pyautogui.hotkey.assert_called_with("ctrl", "n")

    @patch("actions.keyboard_actions.pyautogui")
    def test_single_keys(self, mock_pyautogui):
        self.assertEqual(keyboard_actions.keyboard_delete()["success"], True)
        mock_pyautogui.press.assert_called_with("delete")

        self.assertEqual(keyboard_actions.keyboard_enter()["success"], True)
        mock_pyautogui.press.assert_called_with("enter")

        self.assertEqual(keyboard_actions.keyboard_escape()["success"], True)
        mock_pyautogui.press.assert_called_with("escape")

    @patch("actions.keyboard_actions.pyautogui")
    def test_arrow_keys(self, mock_pyautogui):
        res = keyboard_actions.keyboard_arrow("down", 3)
        self.assertEqual(res["success"], True)
        mock_pyautogui.press.assert_called_with("down", presses=3)

        res_invalid = keyboard_actions.keyboard_arrow("invalid")
        self.assertEqual(res_invalid["success"], False)

    @patch("actions.keyboard_actions.pyautogui")
    def test_type_text(self, mock_pyautogui):
        res = keyboard_actions.type_text("hello")
        self.assertEqual(res["success"], True)
        mock_pyautogui.write.assert_called_with("hello", interval=0)

        res_empty = keyboard_actions.type_text("")
        self.assertEqual(res_empty["success"], False)

    @patch("actions.keyboard_actions.pyautogui")
    def test_hotkey(self, mock_pyautogui):
        res = keyboard_actions.hotkey("ctrl+shift+t")
        self.assertEqual(res["success"], True)
        mock_pyautogui.hotkey.assert_called_with("ctrl", "shift", "t")

    @patch("actions.keyboard_actions.pyperclip")
    def test_clipboard(self, mock_pyperclip):
        mock_pyperclip.paste.return_value = "clipboard data"
        res = keyboard_actions.read_clipboard()
        self.assertEqual(res["success"], True)
        self.assertEqual(res["message"], "clipboard data")

        res_clear = keyboard_actions.clear_clipboard()
        self.assertEqual(res_clear["success"], True)
        mock_pyperclip.copy.assert_called_with("")

if __name__ == "__main__":
    unittest.main()
