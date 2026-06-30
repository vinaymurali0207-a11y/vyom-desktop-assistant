from core.action_registry import register

from actions.spotify import play_song


@register("play_song")
def play_song_action(value):

    play_song(value)