# games/orbital_defense.py

## OrbitalDefenseGame

`class OrbitalDefenseGame(BaseGame)`

### __init__

`def __init__(self, engine) -> None`

### level

`def level(self) -> int`

### handle_input

`def handle_input(self) -> None`

### update

`def update(self, dt: float) -> None`

### render

`def render(self, surface: pygame.Surface) -> None`

## brighten_color

`def brighten_color(color: tuple[int, int, int], amount: int) -> tuple[int, int, int]`

Returns a brightened copy of a color, clamped to valid channels.

:param color: The RGB color to brighten.
:param amount: Value added to each channel.
:return: The brightened RGB color.

## shade

`def shade(color: tuple[int, int, int], factor: float) -> tuple[int, int, int]`

Returns a darkened copy of a color, clamped to valid channels.

:param color: The RGB color to darken.
:param factor: Multiplier applied to every channel.
:return: The darkened RGB color.
