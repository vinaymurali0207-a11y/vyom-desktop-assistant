from core.action_registry import register

from actions.youtube import (
    play_first_video,
    play_second_video,
)

@register("play_first_video")
def play_first(value):

    play_first_video()


@register("play_second_video")
def play_second(value):

    play_second_video()