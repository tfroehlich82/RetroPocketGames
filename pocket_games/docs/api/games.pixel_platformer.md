# games/pixel_platformer.py

## PixelPlatformerGame

`class PixelPlatformerGame(BaseGame)`

Scrolling Mario-inspired platformer with chunk-based levels.

Levels are generated left to right from difficulty-budgeted chunks, the
camera follows the player through a ~4000 px wide world, and each level
has a countdown timer that shrinks by one second per level.

### __init__

`def __init__(self, engine) -> None`

### reset_position

`def reset_position(self) -> None`

Respawns the player at the level start and resets the camera.

Restores the level timer, clears the star and grants spawn
invulnerability.

### handle_damage

`def handle_damage(self) -> None`

Processes damage to the player, consuming the gun before a life.

### handle_input

`def handle_input(self) -> None`

Reads movement, jump and shoot input for the current frame.

### update

`def update(self, dt: float) -> None`

Advances the game simulation by one time step.

Note: ``BaseGame.update`` is already invoked once per frame by the
state wrapper in ``games/base.py``; it must not be called again here
or ``elapsed_time`` would advance at twice the real time.

:param dt: Time step in seconds.
:return: None.

### render

`def render(self, surface: pygame.Surface) -> None`

Renders the world, the entities in view, the HUD and the debug overlay.

:param surface: The target surface (320x240 virtual resolution).
:return: None.
