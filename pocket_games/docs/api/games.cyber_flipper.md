# games/cyber_flipper.py

## RampZone

`class RampZone`

A rectangular ramp area. While the ball center is inside it, the ball moves
to the height layer `to_layer` (0 for the playfield, 1 for the raised deck).

## FlipperLevel

`class FlipperLevel`

Static description of one pinball table: theme colors, physics values,
the score needed to clear it, and the bumper, wall, ramp and raised deck layout.

## shade

`def shade(color: Color, factor: float) -> Color`

Scales the brightness of a color by a factor.

:param color: RGB color to scale.
:param factor: Multiplier applied to every channel.
:return: The darkened or brightened RGB color.

## brighten

`def brighten(color: Color, amount: int) -> Color`

Adds a fixed amount of brightness to every channel of a color.

:param color: RGB color to brighten.
:param amount: Value added to each channel, may be negative.
:return: The adjusted RGB color.

## closest_point_on_segment

`def closest_point_on_segment(px: float, py: float, ax: float, ay: float, bx: float, by: float) -> tuple[float, float]`

Returns the point on the segment A-B that is closest to point P.

:param px: X coordinate of the point.
:param py: Y coordinate of the point.
:param ax: X coordinate of the segment start.
:param ay: Y coordinate of the segment start.
:param bx: X coordinate of the segment end.
:param by: Y coordinate of the segment end.
:return: The closest (x, y) point on the segment.

## point_in_rect

`def point_in_rect(px: float, py: float, x: float, y: float, w: float, h: float) -> bool`

Checks whether a point lies inside an axis-aligned rectangle.

:param px: X coordinate of the point.
:param py: Y coordinate of the point.
:param x: Left edge of the rectangle.
:param y: Top edge of the rectangle.
:param w: Width of the rectangle.
:param h: Height of the rectangle.
:return: True if the point is inside or on the rectangle.

## layer_at

`def layer_at(ramps: tuple[RampZone, ...], px: float, py: float) -> int`

Determines the height layer at a position. The first zone that contains the
position decides the layer. Outside every zone the ball is on the low layer,
so leaving a raised deck makes the ball fall back to the playfield.

:param ramps: Ramp and deck zones of the active table.
:param px: X coordinate of the ball center.
:param py: Y coordinate of the ball center.
:return: LAYER_HIGH or LAYER_LOW.

## reflect_velocity

`def reflect_velocity(vx: float, vy: float, nx: float, ny: float, restitution: float) -> tuple[float, float]`

Reflects a velocity off a surface with the given unit normal. Velocities
that already move away from the surface are returned unchanged.

:param vx: Velocity along x.
:param vy: Velocity along y.
:param nx: X component of the unit surface normal.
:param ny: Y component of the unit surface normal.
:param restitution: Bounciness factor, 0 absorbs and 1 is perfectly elastic.
:return: The reflected (vx, vy) velocity.

## flipper_tip

`def flipper_tip(side: int, angle: float) -> tuple[float, float]`

Computes the tip position of a flipper for a given swing angle.

:param side: -1 for the left flipper, 1 for the right flipper.
:param angle: Swing angle in radians, see FLIPPER_REST_ANGLE and FLIPPER_ACTIVE_ANGLE.
:return: The (x, y) position of the flipper tip.

## advance_flipper_angle

`def advance_flipper_angle(angle: float, active: bool, dt: float) -> float`

Moves a flipper angle towards its active or rest target at a fixed speed.

:param angle: Current swing angle in radians.
:param active: True if the flipper button is held.
:param dt: Elapsed time in seconds.
:return: The new swing angle.

## CyberFlipperGame

`class CyberFlipperGame(BaseGame)`

Pinball game with five themed tables. The player controls two flippers and
a plunger, and must reach the score target of each table to advance.

### __init__

`def __init__(self, engine, rng: random.Random | None=None) -> None`

### table

`def table(self) -> FlipperLevel`

Returns the table definition of the current level.

:return: The active FlipperLevel.

### load_level

`def load_level(self, index: int) -> None`

Loads the table layout, physics and palette of a level and resets the ball.

:param index: Zero-based index into LEVELS.

### active_bumpers

`def active_bumpers(self) -> list[dict]`

Returns the bumpers on the height layer the ball currently occupies.

:return: Bumpers of the ball's layer.

### active_walls

`def active_walls(self) -> list[Segment]`

Returns the frame walls plus the table walls of the ball's height layer.

:return: Wall segments that can collide with the ball right now.

### reset_ball

`def reset_ball(self) -> None`

Places a fresh ball in the plunger lane, ready to be launched.

### handle_input

`def handle_input(self) -> None`

Reads flipper and plunger input. Holding the plunger charges it, releasing
it launches the ball from the plunger lane.

### update

`def update(self, dt: float) -> None`

Advances flippers, particles, bumper flashes and the ball physics.

:param dt: Elapsed time in seconds.

### render

`def render(self, surface: pygame.Surface) -> None`

Draws the themed table in layers: playfield, low walls and bumpers, the
ball if it is on the low layer, the raised deck, upper walls and bumpers,
the ball if it is on the high layer, flippers, plunger, particles and HUD.

:param surface: The surface to draw on.
