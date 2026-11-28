# ==========================================
# AETHER DEFENDER v1.2
# A fast-paced action game in a cyber-core design.
# Skillfully switch between 2 distinct color states (Cyan and Magenta)
# to intercept incoming enemies of the matching color. A smoothly increasing
# difficulty curve ensure long-lasting and engaging gameplay.
# Features a pre-rendered cyber-core backdrop with color-state tinting,
# an animated aether core player, hexagonal drone enemies and switch
# shockwave effects.
# ==========================================
from __future__ import annotations

import math
import random

import pygame

from pocket_games.core.settings import AETHER_DEFENDER_TUNING_FILE
from pocket_games.core.tuning import get_number, get_section
from pocket_games.games.base import BaseGame

COLOR_MAP = [
    (0, 240, 255),   # Cyan
    (255, 40, 150),  # Magenta
]
TINT_ALPHA = 20


class AetherDefenderGame(BaseGame):
    def __init__(self, engine) -> None:
        super().__init__(engine, "Aether Defender", tuning_file=AETHER_DEFENDER_TUNING_FILE)
        self._player = get_section(self.tuning, "player")
        self._enemies_cfg = get_section(self.tuning, "enemies")
        self.px = 160.0
        self.color_state = 0  # 0: Cyan, 1: Magenta (2 colors are plenty)
        self.enemies = []
        self.particles = []
        self.spawn_timer = 0.0
        self.time_counter = 0.0
        self.lives = int(get_number(self._player, "lives", 3))  # Player starts with 3 lives
        self.invulnerable_timer = 0.0  # Brief invulnerability after a hit
        self.switch_flash = 0.0  # Shockwave timer after a color switch
        self.hit_flash = 0.0  # Red vignette timer after a hit
        self._spawn_count = 0
        self._backdrop = self._build_backdrop()
        self._tints = [
            self._build_tint(color) for color in COLOR_MAP
        ]

    def _build_backdrop(self) -> pygame.Surface:
        """
        Pre-renders the static cyber-core backdrop: starfield, energy
        conduits, hexagonal core rings and a vignette frame.

        :return: The cached backdrop surface.
        """
        backdrop = pygame.Surface((320, 240))
        backdrop.fill((8, 6, 18))
        rng = random.Random(41)
        for _ in range(60):
            x, y = rng.randint(0, 319), rng.randint(0, 239)
            backdrop.set_at((x, y), (60, 60, 100) if rng.random() < 0.7 else (90, 90, 140))
        for x in range(40, 320, 40):
            pygame.draw.line(backdrop, (22, 16, 45), (x, 0), (x, 240), 1)
        for y in range(0, 240, 40):
            pygame.draw.line(backdrop, (16, 12, 35), (0, y), (320, y), 1)
        # Concentric hexagonal core rings around the screen centre.
        for ring in range(3):
            radius = 60 + ring * 45
            points = []
            for i in range(6):
                ang = math.pi / 6 + i * math.pi / 3
                points.append(
                    (int(160 + radius * math.cos(ang)), int(120 + radius * math.sin(ang)))
                )
            pygame.draw.polygon(backdrop, (30, 24, 60), points, 1)
        # Vignette frame: nested dark outlines towards the edges.
        for i in range(5):
            shade_value = 10 + i * 2
            pygame.draw.rect(
                backdrop,
                (shade_value, shade_value, shade_value + 8),
                (i * 2, i * 2, 320 - i * 4, 240 - i * 4),
                2,
            )
        return backdrop

    def _build_tint(self, color: tuple[int, int, int]) -> pygame.Surface:
        """
        Pre-renders the ambient tint overlay for one color state.

        :param color: The state color for the tint.
        :return: The cached translucent tint surface.
        """
        tint = pygame.Surface((320, 240), pygame.SRCALPHA)
        tint.fill((*color, TINT_ALPHA))
        return tint

    def handle_input(self) -> None:
        super().handle_input()
        if self.game_over:
            return

        inp = self.engine.input
        step = get_number(self._player, "speed", 190.0) * 0.016
        min_x = get_number(self._player, "min_x", 25.0)
        max_x = get_number(self._player, "max_x", 295.0)
        if inp.is_key_down(pygame.K_LEFT) or inp.is_key_down(pygame.K_a):
            self.px = max(min_x, self.px - step)
        if inp.is_key_down(pygame.K_RIGHT) or inp.is_key_down(pygame.K_d):
            self.px = min(max_x, self.px + step)
        if (
            inp.is_key_just_pressed(pygame.K_SPACE)
            or inp.mouse_clicked
            or inp.is_key_just_pressed(pygame.K_UP)
        ):
            # Only 2 color states (0 and 1)
            self.color_state = (self.color_state + 1) % 2
            self.switch_flash = 0.2
            self.play_sound("bounce")
            curr_col = COLOR_MAP[self.color_state]
            for _ in range(int(get_number(self._player, "particles_per_switch", 6))):
                ang = random.uniform(0, math.pi * 2)
                self.particles.append(
                    {
                        "x": self.px,
                        "y": 205,
                        "vx": math.cos(ang) * 60,
                        "vy": math.sin(ang) * 60,
                        "life": 0.35,
                        "color": curr_col,
                    }
                )

    def update(self, dt: float) -> None:
        super().update(dt)
        if self.game_over:
            return

        self.time_counter += dt
        self.spawn_timer += dt

        if self.invulnerable_timer > 0:
            self.invulnerable_timer -= dt
        if self.switch_flash > 0:
            self.switch_flash -= dt
        if self.hit_flash > 0:
            self.hit_flash -= dt

        for p in self.particles[:]:
            p["x"] += p["vx"] * dt
            p["y"] += p["vy"] * dt
            p["life"] -= dt
            if p["life"] <= 0:
                self.particles.remove(p)

        enemies_cfg = self._enemies_cfg
        dynamic_spawn_interval = max(
            get_number(enemies_cfg, "spawn_min_interval", 0.35),
            get_number(enemies_cfg, "spawn_base_interval", 0.9)
            - (self.elapsed_time * get_number(enemies_cfg, "spawn_ramp", 0.008)),
        )
        if self.spawn_timer > dynamic_spawn_interval:
            self.spawn_timer = 0.0
            speed_boost = min(
                get_number(enemies_cfg, "speed_boost_max", 45.0),
                self.elapsed_time * get_number(enemies_cfg, "speed_ramp", 0.8),
            )
            # Only enemies in 2 colors (0 or 1); the shape is purely visual.
            self._spawn_count += 1
            self.enemies.append(
                {
                    "x": random.randint(30, 290),
                    "y": -15,
                    "color": random.randint(0, 1),
                    "shape": self._spawn_count % 3,
                    "rot": random.uniform(0.0, math.pi / 3),
                    "speed": random.uniform(
                        get_number(enemies_cfg, "speed_min", 70.0),
                        get_number(enemies_cfg, "speed_max", 105.0),
                    )
                    + speed_boost,
                }
            )

        p_rect = pygame.Rect(int(self.px) - 14, 195, 28, 20)
        for e in self.enemies[:]:
            e["y"] += e["speed"] * dt
            e["rot"] += dt * 2.5
            e_rect = pygame.Rect(e["x"] - 10, int(e["y"]) - 10, 20, 20)

            if p_rect.colliderect(e_rect):
                if e["color"] == self.color_state:
                    self.enemies.remove(e)
                    self.add_score(int(get_number(self._enemies_cfg, "kill_score", 40)))
                    self.play_sound("score")
                    for _ in range(8):
                        ang = random.uniform(0, math.pi * 2)
                        self.particles.append(
                            {
                                "x": e["x"],
                                "y": e["y"],
                                "vx": math.cos(ang) * 70,
                                "vy": math.sin(ang) * 70,
                                "life": 0.3,
                                "color": (255, 255, 255),
                            }
                        )
                else:
                    if self.invulnerable_timer <= 0:
                        self.lives -= 1
                        self.hit_flash = 0.25
                        self.enemies.remove(e)
                        if self.lives <= 0:
                            self.game_over = True
                            self.play_sound("gameover")
                        else:
                            # Invulnerability after a hit (1.5 s by default)
                            self.invulnerable_timer = get_number(self._player, "hit_invulnerability", 1.5)
                            self.play_sound("bounce")

            if e["y"] > 250:
                self.enemies.remove(e)

    def _draw_hud(self, surface: pygame.Surface) -> None:
        """
        Draws the lives as core icons and the active-color indicator orb.

        :param surface: The surface to draw on.
        """
        for i in range(self.lives):
            cx = 250 + i * 18
            pygame.draw.circle(surface, (255, 60, 80), (cx, 10), 6)
            pygame.draw.circle(surface, (255, 200, 210), (cx, 10), 2)
        pygame.draw.circle(surface, COLOR_MAP[self.color_state], (28, 12), 5)
        pygame.draw.circle(surface, (255, 255, 255), (28, 12), 2)

    def render(self, surface: pygame.Surface) -> None:
        surface.blit(self._backdrop, (0, 0))
        # Ambient tint of the active color state.
        surface.blit(self._tints[self.color_state], (0, 0))

        for p in self.particles:
            pygame.draw.circle(surface, p["color"], (int(p["x"]), int(p["y"])), 2)

        p_color = COLOR_MAP[self.color_state]
        px, py = int(self.px), 205

        # Color-switch shockwave: an expanding ring at the player position.
        if self.switch_flash > 0:
            wave_radius = int(20 + (0.2 - self.switch_flash) * 260)
            pygame.draw.circle(surface, p_color, (px, py), wave_radius, 2)

        # Blink while invulnerable
        if self.invulnerable_timer <= 0 or int(pygame.time.get_ticks() / 100) % 2 == 0:
            # Rotating outer ring.
            ring_angle = self.time_counter * 3.0
            ring_points = []
            for i in range(8):
                ang = ring_angle + i * math.pi / 4
                ring_points.append(
                    (int(px + 16 * math.cos(ang)), int(py + 16 * math.sin(ang)))
                )
            pygame.draw.lines(surface, shade_color(p_color, 0.7), False, ring_points, 2)
            # Energy tendrils below the core.
            for tendril in (-1, 0, 1):
                sway = math.sin(self.time_counter * 9.0 + tendril) * 3.0
                pygame.draw.line(
                    surface, shade_color(p_color, 0.55),
                    (px + tendril * 6, py + 8), (px + tendril * 6 + sway, py + 16), 1,
                )
            # Pulsing inner core.
            core_radius = 6 + int(2 * abs(math.sin(self.time_counter * 6.0)))
            pygame.draw.circle(surface, p_color, (px, py), core_radius)
            pygame.draw.circle(surface, (255, 255, 255), (px, py - 1), 2)

        for e in self.enemies:
            self._draw_drone(surface, e)

        # Red vignette flash while the hit flash timer runs.
        if self.hit_flash > 0:
            pygame.draw.rect(surface, (255, 50, 50), (0, 0, 320, 240), 6, border_radius=8)

        self._draw_hud(surface)
        self.render_ui(surface)

    def _draw_drone(self, surface: pygame.Surface, e: dict) -> None:
        """
        Draws one hexagonal drone enemy with a rotating inner glyph and a glow.

        :param surface: The surface to draw on.
        :param e: The enemy state dictionary.
        """
        ex, ey = int(e["x"]), int(e["y"])
        e_color = COLOR_MAP[e["color"]]
        # Fake glow: two dim concentric outlines.
        pygame.draw.circle(surface, shade_color(e_color, 0.3), (ex, ey), 16, 1)
        pygame.draw.circle(surface, shade_color(e_color, 0.18), (ex, ey), 19, 1)
        # Hexagonal hull: flat-top, pointy-top or rotated variant per shape.
        start = (0.0, math.pi / 6, math.pi / 3)[e["shape"]]
        hull = []
        for i in range(6):
            ang = start + i * math.pi / 3
            hull.append((int(ex + 11 * math.cos(ang)), int(ey + 11 * math.sin(ang))))
        pygame.draw.polygon(surface, shade_color(e_color, 0.35), hull)
        pygame.draw.polygon(surface, e_color, hull, 2)
        # Rotating inner glyph.
        glyph = []
        for i in range(3):
            ang = -e["rot"] + i * 2 * math.pi / 3
            glyph.append((int(ex + 5 * math.cos(ang)), int(ey + 5 * math.sin(ang))))
        pygame.draw.lines(surface, (255, 255, 255), True, glyph, 1)


def shade_color(color: tuple[int, int, int], factor: float) -> tuple[int, int, int]:
    """
    Returns a darkened copy of a color, clamped to valid channels.

    :param color: The RGB color to darken.
    :param factor: Multiplier applied to every channel.
    :return: The darkened RGB color.
    """
    return tuple(max(0, min(255, int(c * factor))) for c in color)  # type: ignore[return-value]
