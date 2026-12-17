from ascii_animator import Animator, AsciiAnimation, Speed

Animator(
    animation=AsciiAnimation("my.gif", columns=100),
    speed=Speed.NORMAL,
    max_loops=0
)
