import time
import pyautogui


# ---------------------------------
# WAIT
# ---------------------------------

def wait(seconds):

    time.sleep(seconds)


# ---------------------------------
# CLICK
# ---------------------------------

def click(x, y):

    pyautogui.click(x, y)


def double_click(x, y):

    pyautogui.doubleClick(x, y)


def right_click(x, y):

    pyautogui.rightClick(x, y)


# ---------------------------------
# KEYBOARD
# ---------------------------------

def press(key):

    pyautogui.press(key)


def press_multiple(key, presses, interval=0.2):

    pyautogui.press(
        key,
        presses=presses,
        interval=interval
    )


def hotkey(*keys):

    pyautogui.hotkey(*keys)


def key_down(key):

    pyautogui.keyDown(key)


def key_up(key):

    pyautogui.keyUp(key)


# ---------------------------------
# TYPING
# ---------------------------------

def write(text, interval=0.02):

    pyautogui.write(
        text,
        interval=interval
    )


def type_and_enter(text):

    write(text)

    press("enter")


# ---------------------------------
# MOUSE
# ---------------------------------

def move_to(x, y, duration=0.2):

    pyautogui.moveTo(
        x,
        y,
        duration=duration
    )


def scroll(amount):

    pyautogui.scroll(amount)


# ---------------------------------
# SCREEN
# ---------------------------------

def screenshot(path):

    pyautogui.screenshot(path)


# ---------------------------------
# WINDOW SHORTCUTS
# ---------------------------------

def alt_tab():

    hotkey("alt", "tab")


def close_window():

    hotkey("alt", "f4")


def minimize_window():

    hotkey("win", "down")


def maximize_window():

    hotkey("win", "up")


# ---------------------------------
# BROWSER SHORTCUTS
# ---------------------------------

def new_tab():

    hotkey("ctrl", "t")


def close_tab():

    hotkey("ctrl", "w")


def reopen_tab():

    hotkey("ctrl", "shift", "t")


def next_tab():

    hotkey("ctrl", "tab")


def previous_tab():

    hotkey("ctrl", "shift", "tab")


def refresh():

    press("f5")


def hard_refresh():

    hotkey("ctrl", "f5")


def browser_back():

    hotkey("alt", "left")


def browser_forward():

    hotkey("alt", "right")


def address_bar():

    hotkey("ctrl", "l")