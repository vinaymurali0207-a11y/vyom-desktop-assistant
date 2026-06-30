from actions.browser import (
    search_google,
    search_spotify,
)

from actions.spotify import play_song

from actions.youtube import (
    search_video,
    play_first_video,
    play_second_video,
)

from core.app_manager import open_app


class BrowserController:

    def __init__(self):

        self.current_site = None

    # ---------------------------------
    # OPEN
    # ---------------------------------

    def open(self, site):

        self.current_site = site.lower()

        return open_app(site)

    # ---------------------------------
    # SEARCH
    # ---------------------------------

    def search(self, query):

        if self.current_site == "youtube":

            return search_video(query)

        elif self.current_site == "spotify":

            return search_spotify(query)

        else:

            return search_google(query)

    # ---------------------------------
    # PLAY SONG
    # ---------------------------------

    def play_song(self, song):

        self.current_site = "spotify"

        return play_song(song)

    # ---------------------------------
    # PLAY FIRST VIDEO
    # ---------------------------------

    def play_first_video(self):

        self.current_site = "youtube"

        return play_first_video()

    # ---------------------------------
    # PLAY SECOND VIDEO
    # ---------------------------------

    def play_second_video(self):

        self.current_site = "youtube"

        return play_second_video()


browser = BrowserController()
