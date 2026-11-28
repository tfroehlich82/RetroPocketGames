# games/matrix_invaders.py

## shade

`def shade(color: tuple[int, int, int], factor: float) -> tuple[int, int, int]`

Returns a darkened copy of a color, clamped to valid channels.

:param color: The RGB color to darken.
:param factor: Multiplier applied to every channel.
:return: The darkened RGB color.

## MatrixInvadersGame

`class MatrixInvadersGame(BaseGame)`

### __init__

`def __init__(self, engine) -> None`

### handle_input

`def handle_input(self) -> None`

### update

`def update(self, dt: float) -> None`

### render

`def render(self, surface: pygame.Surface) -> None`
