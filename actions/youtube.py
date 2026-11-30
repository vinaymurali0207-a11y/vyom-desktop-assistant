from core.media_controller import media_controller
from memory import recall


def play_first_video():
    query = recall("last_search") or "first video"
    return media_controller.play_media(query, target_app="youtube")


def play_second_video():
    query = recall("last_search") or "second video"
    return media_controller.play_media(query, target_app="youtube")
