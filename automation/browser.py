from . import browser_impl


def open(url):

    return browser_impl.open(url)


def search_google(query):

    return browser_impl.search_google(query)


def search_youtube(query):

    return browser_impl.search_youtube(query)


def play_youtube_video(index=1):

    return browser_impl.play_youtube_video(index)


def search_spotify(query):

    return browser_impl.search_spotify(query)


def play_spotify(query):

    return browser_impl.play_spotify(query)


def new_tab():

    return browser_impl.new_tab()


def close_tab():

    return browser_impl.close_tab()


def refresh():

    return browser_impl.refresh()


def back():

    return browser_impl.back()


def forward():

    return browser_impl.forward()