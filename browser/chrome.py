from actions import automation


def new_tab():

    print("Chrome -> New Tab")

    automation.hotkey("ctrl", "t")


def close_tab():

    print("Chrome -> Close Tab")

    automation.hotkey("ctrl", "w")


def refresh():

    print("Chrome -> Refresh")

    automation.press("f5")


def back():

    print("Chrome -> Back")

    automation.hotkey("alt", "left")


def forward():

    print("Chrome -> Forward")

    automation.hotkey("alt", "right")