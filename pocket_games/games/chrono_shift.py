# ==========================================
# CHRONO SHIFT v1.2
# A fast-paced temporal continuum action game.
# Featuring dynamic quantum backgrounds, energy storms,
# and an escalating 3-zone time-warp progression.
# ==========================================
from __future__ import annotations

import math
import random

import pygame

from pocket_games.core.physics import (
    check_circle_collision,
    update_velocity_damping,
)
from pocket_games.games.base import BaseGame

ZONE_BACKGROUNDS = {
    1: (8, 14, 32),
    2: (26, 10, 32),
    3: (35, 8, 12),
}
ZONE_GRIDS = {
    1: (20, 35, 70),
    2: (50, 20, 60),
    3: (70, 18, 22),
}
ZONE_PARTICLES = {
    1: (0, 220, 255),
    2: (255, 100, 220),
    3: (255, 150, 50),
}
ZONE_TRAILS = {
    1: (0, 255, 200),
    2: (255, 0, 180),
    3: (255, 215, 0),
}
ZONE_NAMES = {1: "QUANTUM GRID", 2: "TACHYON STORM", 3: "EVENT HORIZON"}


def zone_of(level: int) -> int:
    """
    Clamps a level to the valid zone range 1-3.

    :param level: The raw level number.
    :return: The zone index clamped to 1-3.
    """
    return max(1, min(3, level))


class ChronoShiftGame(BaseGame):
    def __init__(self, engine) -> None:
        super().__init__(engine, "Chrono Shift")
        self.px, self.py = 160.0, 120.0
        self.vx, self.vy = 0.0, 0.0
        self.lives = 3
        self.level = 1
        self.score_in_level = 0
        self.fragments: list[dict] = []
        self.anomalies: list[dict] = []
        self.trail: list[tuple[float, float]] = []
        self.trail_timer = 0.0
        self.spawn_protection = 1.0
        self.invulnerable_timer = 0.0
        self.hit_flash = 0.0
        self.banner_timer = 0.0
        self.anim_timer = 0.0
        self._zone_backdrops: dict[int, pygame.Surface] = {}

        # Corrected list comprehension for the quantum particles
        self.quantum_particles = [
            {
                "x": random.randint(0, 320),
                "y": random.randint(0, 240),
                "speed": random.uniform(20.0, 50.0),
                "size": random.randint(1, 3),
            }
            for _ in range(35)
        ]
        self._reset_level_objects()

    def _build_zone_backdrop(self, zone: int) -> pygame.Surface:
        """
        Pre-renders the layered background of one zone: sky gradient, horizon
        grid, floating quantum glyphs and a vignette frame.

        :param zone: The zone index (1-3).
        :return: The cached zone backdrop surface.
        """
        zone = zone_of(zone)
        backdrop = pygame.Surface((320, 240))
        base = ZONE_BACKGROUNDS[zone]
        for y in range(0, 240, 2):
            t = y / 240
            color = tuple(int(base[i] * (1.35 - 0.35 * t)) for i in range(3))
            pygame.draw.rect(backdrop, color, (0, y, 320, 2))
        grid_col = ZONE_GRIDS[zone]
        # Horizon grid: denser towards the horizon (upper quarter).
        for i in range(8):
            y = 44 + int(i * i * 3.2)
            pygame.draw.line(backdrop, grid_col, (0, y), (320, y), 1)
        for x in range(0, 320, 24):
            pygame.draw.line(backdrop, grid_col, (x, 44), (x, 240), 1)
        rng = random.Random(100 + zone)
        glyph_col = ZONE_PARTICLES[zone]
        for _ in range(24):
            x, y = rng.randint(0, 318), rng.randint(46, 236)
            backdrop.set_at((x, y), glyph_col)
            backdrop.set_at((x + 1, y), glyph_col)
        for i in range(5):
            value = 8 + i * 2
            pygame.draw.rect(
                backdrop,
                (value, value, value + 6),
                (i * 2, i * 2, 320 - i * 4, 240 - i * 4),
                2,
            )
        return backdrop

    def _zone_backdrop(self, zone: int) -> pygame.Surface:
        """
        Returns the cached backdrop of a zone, building it on first use.

        :param zone: The zone index (1-3).
        :return: The cached zone backdrop surface.
        """
        zone = zone_of(zone)
        if zone not in self._zone_backdrops:
            self._zone_backdrops[zone] = self._build_zone_backdrop(zone)
        return self._zone_backdrops[zone]

    def _spawn_fragment(self) -> None:
        self.fragments = [
            {
                "x": float(random.randint(50, 270)),
                "y": float(random.randint(50, 190)),
                "r": 9,
                "pulse": 0.0,
            }
        ]

    def _reset_level_objects(self) -> None:
        self._spawn_fragment()
        self.anomalies = []
        anomaly_count = min(6, self.level + 2)
        for _ in range(anomaly_count):
            self.anomalies.append(
                {
                    "x": float(random.randint(40, 280)),
                    "y": float(random.randint(50, 190)),
                    "vx": random.uniform(-45.0, 45.0) * (1 + 0.35 * self.level),
                    "vy": random.uniform(-45.0, 45.0) * (1 + 0.35 * self.level),
                    "r": 11,
                }
            )

    def handle_damage(self) -> None:
        if self.invulnerable_timer > 0.0 or self.spawn_protection > 0.0:
            return
        self.lives -= 1
        self.play_sound("hit")
        self.hit_flash = 0.25
        if self.lives <= 0:
            self.game_over = True
            self.play_sound("gameover")
        else:
            self.px, self.py = 160.0, 120.0
            self.vx, self.vy = 0.0, 0.0
            self.invulnerable_timer = 1.5
            self.trail.clear()

    def handle_input(self) -> None:
        super().handle_input()
        if self.game_over:
            return

        inp = self.engine.input
        accel = 360.0 + (self.level * 40.0)
        dt = 0.016

        dx, dy = 0.0, 0.0
        if inp.is_left_pressed():
            dx -= accel * dt
        if inp.is_right_pressed():
            dx += accel * dt
        if inp.is_up_pressed():
            dy -= accel * dt
        if inp.is_down_pressed():
            dy += accel * dt

        damping = 0.93 - (self.level * 0.01)
        self.vx, self.vy = update_velocity_damping(self.vx + dx, self.vy + dy, damping)

    def update(self, dt: float) -> None:
        super().update(dt)
        if self.game_over or self.paused:
            return

        if self.spawn_protection > 0:
            self.spawn_protection -= dt

        if self.invulnerable_timer > 0:
            self.invulnerable_timer -= dt

        self.anim_timer += dt

        for qp in self.quantum_particles:
            qp["y"] += qp["speed"] * dt
            if qp["y"] > 240:
                qp["y"] = 0
                qp["x"] = random.randint(0, 320)

        self.px += self.vx * dt
        self.py += self.vy * dt

        if (
            self.px < 20 or self.px > 300 or self.py < 40 or self.py > 220
        ) and self.invulnerable_timer <= 0.0:
            self.handle_damage()
            return

        self.trail_timer += dt
        if self.trail_timer > 0.1:
            self.trail_timer = 0.0
            if (
                not self.trail
                or math.hypot(self.px - self.trail[0][0], self.py - self.trail[0][1])
                > 4.0
            ):
                self.trail.insert(0, (self.px, self.py))
                max_trail = max(30, 50 - (self.level * 5))
                if len(self.trail) > max_trail:
                    self.trail.pop()

        if self.spawn_protection <= 0 and self.invulnerable_timer <= 0.0:
            for pos in self.trail[8:]:
                if check_circle_collision(self.px, self.py, 4.0, pos[0], pos[1], 5.0):
                    self.handle_damage()
                    return

        for an in self.anomalies:
            an["x"] += an["vx"] * dt
            an["y"] += an["vy"] * dt
            if an["x"] < 30 or an["x"] > 290:
                an["vx"] *= -1
            if an["y"] < 50 or an["y"] > 210:
                an["vy"] *= -1

            if self.invulnerable_timer <= 0.0 and check_circle_collision(
                self.px, self.py, 6.0, an["x"], an["y"], float(an["r"])
            ):
                self.handle_damage()
                return

        for f in self.fragments[:]:
            f["pulse"] += dt * 6
            if check_circle_collision(
                self.px, self.py, 7.0, f["x"], f["y"], float(f["r"])
            ):
                self.fragments.remove(f)
                self.add_score(50 + self.level * 25)
                self.score_in_level += 1
                self.play_sound("score")

                if self.score_in_level >= 4 and self.level < 3:
                    self.level += 1
                    self.score_in_level = 0
                    self.play_sound("confirm")
                    self.banner_timer = 2.0
                    self._reset_level_objects()
                else:
                    self._spawn_fragment()

    def render(self, surface: pygame.Surface) -> None:
        zone = zone_of(self.level)
        surface.blit(self._zone_backdrop(zone), (0, 0))
        p_col = ZONE_PARTICLES[zone]

        for qp in self.quantum_particles:
            surface.set_at((int(qp["x"]), int(qp["y"])), p_col)

        # Screen-edge warning glow when the player nears the danger boundary.
        edge_zone = 25
        edge_col = (255, 60, 60)
        if self.px < 20 + edge_zone:
            pygame.draw.rect(surface, edge_col, (0, 0, 6, 240))
        if self.px > 300 - edge_zone:
            pygame.draw.rect(surface, edge_col, (314, 0, 6, 240))
        if self.py < 40 + edge_zone:
            pygame.draw.rect(surface, edge_col, (0, 0, 320, 6))
        if self.py > 220 - edge_zone:
            pygame.draw.rect(surface, edge_col, (0, 234, 320, 6))

        trail_col = ZONE_TRAILS[zone]
        for i, pos in enumerate(self.trail):
            alpha_radius = max(2, 7 - int(i / 5))
            pygame.draw.circle(
                surface, shade_color(trail_col, max(0.3, 1.0 - i / max(1, len(self.trail)))),
                (int(pos[0]), int(pos[1])), alpha_radius
            )

        # Anomalies: rotating vortex spirals with distortion rings.
        for index, an in enumerate(self.anomalies):
            ax, ay, ar = int(an["x"]), int(an["y"]), int(an["r"])
            phase = self.anim_timer * 4.0 + index
            for arm in range(3):
                start = phase + arm * 2 * math.pi / 3
                pygame.draw.arc(
                    surface, (255, 50, 100),
                    (ax - ar, ay - ar, ar * 2, ar * 2), start, start + 1.9, 2,
                )
            pygame.draw.circle(surface, (10, 10, 15), (ax, ay), ar - 4)
            pygame.draw.circle(surface, shade_color((255, 50, 100), 0.5), (ax, ay), ar, 1)
            pygame.draw.circle(surface, (255, 255, 255), (ax, ay), 3)

        # Fragments: spinning crystal shards with glow.
        for f in self.fragments:
            fx, fy = int(f["x"]), int(f["y"])
            pulse_r = int(f["r"] + math.sin(f["pulse"]) * 2)
            pygame.draw.circle(surface, (25, 70, 45), (fx, fy), pulse_r + 4, 1)
            spin = self.anim_timer * 3.0 + f["pulse"]
            shard = []
            for i in range(4):
                ang = spin + i * math.pi / 2
                shard.append((int(fx + pulse_r * math.cos(ang)), int(fy + pulse_r * math.sin(ang))))
            pygame.draw.polygon(surface, (50, 255, 150), shard)
            pygame.draw.lines(surface, (200, 255, 220), True, shard, 1)

        if self.invulnerable_timer <= 0 or int(pygame.time.get_ticks() / 100) % 2 == 0:
            px, py = int(self.px), int(self.py)
            # Rotating outer ring + pulsing core.
            ring_angle = self.anim_timer * 4.0
            pygame.draw.arc(surface, (0, 180, 255), (px - 12, py - 12, 24, 24), ring_angle, ring_angle + 4.5, 2)
            pygame.draw.circle(surface, (0, 240, 255), (px, py), 9)
            pygame.draw.circle(surface, (255, 255, 255), (px, py), 4)

        pygame.draw.rect(
            surface, (10, 12, 22, 220), (10, 215, 300, 20), border_radius=4
        )

        info_txt = self.font.render(
            f"ZONE {zone}: {ZONE_NAMES.get(zone, '')}  |  LIVES: {self.lives}",
            True,
            (200, 220, 255),
        )
        surface.blit(info_txt, (160 - info_txt.get_width() // 2, 218))

        if self.hit_flash > 0:
            pygame.draw.rect(surface, (255, 50, 50), (0, 0, 320, 240), 6, border_radius=8)
        if self.banner_timer > 0:
            banner = self.title_font.render(
                f"ZONE {zone}: {ZONE_NAMES.get(zone, '')}", True, (255, 215, 0)
            )
            surface.blit(banner, (160 - banner.get_width() // 2, 100))

        self.render_ui(surface)


def shade_color(color: tuple[int, int, int], factor: float) -> tuple[int, int, int]:
    """
    Returns a darkened copy of a color, clamped to valid channels.

    :param color: The RGB color to darken.
    :param factor: Multiplier applied to every channel.
    :return: The darkened RGB color.
    """
    return tuple(max(0, min(255, int(c * factor))) for c in color)  # type: ignore[return-value]
