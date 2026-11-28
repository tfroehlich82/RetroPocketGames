# games/chrono_shift.py

## zone_of

`def zone_of(level: int) -> int`

Clamps a level to the valid zone range 1-3.

:param level: The raw level number.
:return: The zone index clamped to 1-3.

## ChronoShiftGame

`class ChronoShiftGame(BaseGame)`

### __init__

`def __init__(self, engine) -> None`

### handle_damage

`def handle_damage(self) -> None`

### handle_input

`def handle_input(self) -> None`

### update

`def update(self, dt: float) -> None`

### render

`def render(self, surface: pygame.Surface) -> None`

## shade_color

`def shade_color(color: tuple[int, int, int], factor: float) -> tuple[int, int, int]`

Returns a darkened copy of a color, clamped to valid channels.

:param color: The RGB color to darken.
:param factor: Multiplier applied to every channel.
:return: The darkened RGB color.
