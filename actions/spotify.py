from core.media_controller import media_controller


def play_song(song):
    if not isinstance(song, str) or not song.strip():
        return {
            "success": False,
            "message": "A song name is required.",
        }

    return media_controller.play_media(song, target_app="spotify")
