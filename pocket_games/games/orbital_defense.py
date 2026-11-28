# ==========================================
# ORBITAL DEFENSE v1.2
# Protect the central reactor core from incoming meteors,
# collect goodies, and survive advanced hazards.
# ==========================================
from __future__ import annotations

import math
import random

import pygame

from pocket_games.core.physics import check_circle_collision
from pocket_games.games.base import BaseGame


class OrbitalDefenseGame(BaseGame):
    def __init__(self, engine) -> None:
        super().__init__(engine, "Orbital Defense")
        self.angle = 0.0
        self.reactor_hp = 3
        self.max_reactor_hp = 5
        self.meteors = []
        self.goodies = []
        self.particles = []
        self.spawn_timer = 0.0
        self.goodie_spawn_timer = 0.0
        self.time_counter = 0.0
        self.shake_timer = 0.0
        self.hit_flash = 0.0
        self.impact_flashes: list[dict] = []
        self._backdrop = self._build_backdrop()

    def _build_backdrop(self) -> pygame.Surface:
        """
        Pre-renders the deep-space backdrop: nebula gradient, two star depths,
        faint orbital rings and a vignette frame.

        :return: The cached backdrop surface.
        """
        backdrop = pygame.Surface((320, 240))
        top, bottom = (10, 14, 34), (24, 10, 40)
        for y in range(0, 240, 2):
            t = y / 240
            color = tuple(int(top[i] + (bottom[i] - top[i]) * t) for i in range(3))
            pygame.draw.rect(backdrop, color, (0, y, 320, 2))
        rng = random.Random(7)
        for _ in range(90):
            x, y = rng.randint(0, 319), rng.randint(0, 239)
            bright = 120 if rng.random() < 0.65 else 190
            backdrop.set_at((x, y), (bright, bright, min(255, bright + 40)))
        # Faint orbital rings around the reactor.
        for radius in (70, 110, 150):
            pygame.draw.circle(backdrop, (30, 40, 70), (160, 120), radius, 1)
        # Vignette frame.
        for i in range(5):
            value = 8 + i * 2
            pygame.draw.rect(
                backdrop,
                (value, value, value + 6),
                (i * 2, i * 2, 320 - i * 4, 240 - i * 4),
                2,
            )
        return backdrop

    @property
    def level(self) -> int:
        return 1 + (self.score // 250)

    def handle_input(self) -> None:
        super().handle_input()
        if self.game_over:
            return

        inp = self.engine.input
        rot_speed = 5.0 + (self.level - 1) * 0.8
        if inp.is_left_pressed():
            self.angle -= rot_speed
        if inp.is_right_pressed():
            self.angle += rot_speed

    def update(self, dt: float) -> None:
        super().update(dt)
        if self.game_over:
            return

        self.time_counter += dt
        self.spawn_timer += dt
        self.goodie_spawn_timer += dt
        if self.shake_timer > 0:
            self.shake_timer = max(0.0, self.shake_timer - dt)
        if self.hit_flash > 0:
            self.hit_flash -= dt
        for flash in self.impact_flashes[:]:
            flash["life"] -= dt
            if flash["life"] <= 0:
                self.impact_flashes.remove(flash)

        for p in self.particles[:]:
            p["x"] += p["vx"] * dt
            p["y"] += p["vy"] * dt
            p["life"] -= dt
            if p["life"] <= 0:
                self.particles.remove(p)

        # Spawn interval for meteors / hazards
        spawn_interval = max(
            0.3, 1.6 - (self.time_counter * 0.018) - (self.level * 0.08)
        )

        if self.spawn_timer > spawn_interval:
            self.spawn_timer = 0.0
            a = random.uniform(0, math.pi * 2)

            is_smart = self.level >= 2 and random.random() < (0.15 * self.level)
            is_heavy = self.level >= 2 and random.random() < 0.2  # Meteor +2 danger

            self.meteors.append(
                {
                    "x": 160 + math.cos(a) * 190,
                    "y": 120 + math.sin(a) * 190,
                    "angle": a,
                    "size": random.randint(10, 14) if is_heavy else random.randint(6, 9),
                    "rot": random.uniform(1, 3),
                    "rot_phase": random.uniform(0, math.pi * 2),
                    "smart": is_smart,
                    "heavy": is_heavy,
                    "damage": 2 if is_heavy else 1,
                    "speed": random.uniform(65.0, 85.0) + (self.level * 5.0),
                }
            )

        # Goodies (e.g. +1 life / HP) spawn
        if self.goodie_spawn_timer > 12.0:
            self.goodie_spawn_timer = 0.0
            a = random.uniform(0, math.pi * 2)
            self.goodies.append(
                {
                    "x": 160 + math.cos(a) * 170,
                    "y": 120 + math.sin(a) * 170,
                    "angle": a,
                    "speed": 50.0,
                }
            )

        # Reactor and shield size calculation (reactor grows with each level, shields shrink)
        reactor_radius = int(12 + (self.level - 1) * 3)
        shield_radius = max(5.0, 9.0 - (self.level - 1) * 1.5)

        shield_rad = math.radians(self.angle)
        sx, sy = 160 + math.cos(shield_rad) * 42, 120 + math.sin(shield_rad) * 42

        has_dual_shield = self.level >= 3
        sx2, sy2 = 0.0, 0.0
        if has_dual_shield:
            shield_rad2 = math.radians(self.angle + 180.0)
            sx2, sy2 = (
                160 + math.cos(shield_rad2) * 42,
                120 + math.sin(shield_rad2) * 42,
            )

        # Goodies verarbeiten
        for g in self.goodies[:]:
            dx = 160.0 - g["x"]
            dy = 120.0 - g["y"]
            dist = math.hypot(dx, dy)
            g["x"] += (dx / dist) * g["speed"] * dt if dist > 0 else 0
            g["y"] += (dy / dist) * g["speed"] * dt if dist > 0 else 0

            if check_circle_collision(g["x"], g["y"], 6.0, sx, sy, shield_radius) or \
               (has_dual_shield and check_circle_collision(g["x"], g["y"], 6.0, sx2, sy2, shield_radius)):
                self.goodies.remove(g)
                self.reactor_hp = min(self.max_reactor_hp, self.reactor_hp + 1)
                self.play_sound("confirm")
                self.add_score(50)
            elif check_circle_collision(g["x"], g["y"], 6.0, 160.0, 120.0, float(reactor_radius)):
                self.goodies.remove(g)
                self.reactor_hp = min(self.max_reactor_hp, self.reactor_hp + 1)
                self.play_sound("score")

        for m in self.meteors[:]:
            if m.get("smart"):
                dx = 160.0 - m["x"]
                dy = 120.0 - m["y"]
                target_angle = math.atan2(dy, dx)
                m["angle"] += (target_angle - m["angle"]) * dt * 1.5

            m["x"] -= math.cos(m["angle"]) * m["speed"] * dt
            m["y"] -= math.sin(m["angle"]) * m["speed"] * dt

            hit_shield1 = check_circle_collision(
                m["x"], m["y"], float(m["size"]), sx, sy, shield_radius
            )
            hit_shield2 = has_dual_shield and check_circle_collision(
                m["x"], m["y"], float(m["size"]), sx2, sy2, shield_radius
            )

            if hit_shield1 or hit_shield2:
                impact_x, impact_y = m["x"], m["y"]
                self.meteors.remove(m)
                pts = 40 if m.get("heavy") else (30 if m.get("smart") else 20)
                self.add_score(pts)
                self.play_sound("bounce")
                self.impact_flashes.append({"x": impact_x, "y": impact_y, "life": 0.25})

                for _ in range(10):
                    ang = random.uniform(0, math.pi * 2)
                    spd = random.uniform(40, 120)
                    self.particles.append(
                        {
                            "x": impact_x,
                            "y": impact_y,
                            "vx": math.cos(ang) * spd,
                            "vy": math.sin(ang) * spd,
                            "life": 0.3,
                            "color": (255, 220, 50) if hit_shield1 else (0, 255, 200),
                        }
                    )

            elif check_circle_collision(
                m["x"], m["y"], float(m["size"]), 160.0, 120.0, float(reactor_radius)
            ):
                # Meteor trifft den Reaktor direkt (Heavy Meteor zieht 2 HP ab)
                self.meteors.remove(m)
                damage = m.get("damage", 1)
                self.reactor_hp -= damage
                self.play_sound("hit")
                self.shake_timer = 0.3
                self.hit_flash = 0.25

                for _ in range(15):
                    ang = random.uniform(0, math.pi * 2)
                    spd = random.uniform(30, 90)
                    self.particles.append(
                        {
                            "x": 160.0,
                            "y": 120.0,
                            "vx": math.cos(ang) * spd,
                            "vy": math.sin(ang) * spd,
                            "life": 0.4,
                            "color": (255, 50, 50),
                        }
                    )

                if self.reactor_hp <= 0:
                    self.game_over = True
                    self.play_sound("gameover")

    def render(self, surface: pygame.Surface) -> None:
        surface.blit(self._backdrop, (0, 0))

        reactor_radius = int(12 + (self.level - 1) * 3)
        shield_radius = int(max(5, 9 - (self.level - 1) * 1.5))

        pulse = (math.sin(self.time_counter * 6) + 1) * 0.5
        core_rad = int(reactor_radius + pulse * 2)

        # Plasma reactor: glow halo, rotating arcs, core and white heart.
        core_col = (0, 220, 255) if self.reactor_hp > 1 else (255, 80, 80)
        halo_col = (0, 120, 255) if self.reactor_hp > 1 else (180, 30, 30)
        pygame.draw.circle(surface, shade(halo_col, 0.4), (160, 120), core_rad + 12, 1)
        pygame.draw.circle(
            surface,
            halo_col,
            (160, 120),
            core_rad + 6,
            2,
        )
        for arc in range(3):
            start = self.time_counter * (2.0 + arc) + arc * 2.1
            pygame.draw.arc(
                surface, brighten_color(core_col, 40 + arc * 20),
                (160 - core_rad - 10, 120 - core_rad - 10, (core_rad + 10) * 2, (core_rad + 10) * 2),
                start, start + 1.2, 2,
            )
        pygame.draw.circle(surface, core_col, (160, 120), core_rad)
        pygame.draw.circle(surface, (255, 255, 255), (160, 120), 4)
        if self.reactor_hp <= 1:
            # Cracks on a dying core.
            for k in range(4):
                ang = k * math.pi / 2 + 0.4
                pygame.draw.line(
                    surface, (255, 120, 120),
                    (160, 120),
                    (int(160 + core_rad * math.cos(ang)), int(120 + core_rad * math.sin(ang))),
                    1,
                )

        pygame.draw.circle(surface, (30, 60, 100), (160, 120), 42, 1)

        # Shields: energy nodes with a fading motion trail along the orbit.
        for offset, col in ((0.0, (255, 215, 0)), (180.0, (0, 255, 200))):
            if offset == 180.0 and self.level < 3:
                continue
            for trail_step in range(3, 0, -1):
                trail_angle = math.radians(self.angle + offset - trail_step * 9.0 * (1 if offset == 0.0 else -1))
                tx = 160 + math.cos(trail_angle) * 42
                ty = 120 + math.sin(trail_angle) * 42
                pygame.draw.circle(surface, shade(col, 0.25 + 0.1 * (3 - trail_step)), (int(tx), int(ty)), max(2, shield_radius - trail_step))
            shield_rad_angle = math.radians(self.angle + offset)
            sx, sy = 160 + math.cos(shield_rad_angle) * 42, 120 + math.sin(shield_rad_angle) * 42
            pygame.draw.circle(surface, col, (int(sx), int(sy)), shield_radius)
            pygame.draw.circle(surface, (255, 255, 255), (int(sx), int(sy)), max(2, shield_radius - 4))

        # Shield impact flashes.
        for flash in self.impact_flashes:
            flash_radius = int(6 + (0.25 - flash["life"]) * 60)
            pygame.draw.circle(surface, (255, 240, 150), (int(flash["x"]), int(flash["y"])), flash_radius, 2)

        for g in self.goodies:
            self._draw_goodie(surface, g)

        for m in self.meteors:
            self._draw_meteor(surface, m)

        for p in self.particles:
            pygame.draw.circle(surface, p["color"], (int(p["x"]), int(p["y"])), 2)

        self._apply_shake(surface)
        if self.hit_flash > 0:
            pygame.draw.rect(surface, (255, 50, 50), (0, 0, 320, 240), 6, border_radius=8)

        # Segmented reactor HP bar + level badge.
        for i in range(self.max_reactor_hp):
            seg_col = (0, 220, 255) if i < self.reactor_hp else (40, 50, 70)
            pygame.draw.rect(surface, seg_col, (160 - self.max_reactor_hp * 9 + i * 18, 224, 14, 8), border_radius=2)
        lvl_txt = self.font.render(f"LVL {self.level}", True, (255, 215, 0))
        surface.blit(lvl_txt, (160 - lvl_txt.get_width() // 2, 6))

        self.render_ui(surface)

    def _draw_meteor(self, surface: pygame.Surface, m: dict) -> None:
        """
        Draws one cratered, rotating meteor with a motion trail and rim light.

        :param m: The meteor state dictionary.
        """
        mx, my = int(m["x"]), int(m["y"])
        size = m["size"]
        col = (255, 50, 150) if m.get("heavy") else ((255, 80, 40) if m.get("smart") else (180, 50, 40))
        # Motion trail opposite to the travel direction.
        trail_x = math.cos(m["angle"]) * size * 2.2
        trail_y = math.sin(m["angle"]) * size * 2.2
        pygame.draw.line(surface, shade(col, 0.4), (int(mx + trail_x), int(my + trail_y)), (mx, my), 2)
        # Rotating body polygon.
        rot = m.get("rot_phase", 0.0) + self.time_counter * m["rot"]
        body = []
        for i in range(8):
            ang = rot + i * math.pi / 4
            wobble = size * (0.82 + 0.18 * ((i * 5 + int(m["rot_phase"] * 10)) % 3) / 2)
            body.append((int(mx + wobble * math.cos(ang)), int(my + wobble * math.sin(ang))))
        pygame.draw.polygon(surface, shade(col, 0.55), body)
        pygame.draw.polygon(surface, col, body, 2)
        # Craters at fixed rotated offsets.
        for crater_ang, crater_dist in ((0.5, 0.4), (2.4, 0.55), (4.2, 0.3)):
            cx = int(mx + size * crater_dist * math.cos(rot + crater_ang))
            cy = int(my + size * crater_dist * math.sin(rot + crater_ang))
            pygame.draw.circle(surface, shade(col, 0.3), (cx, cy), max(1, size // 4))
        # Rim light towards the reactor.
        rim_angle = math.atan2(120 - my, 160 - mx)
        pygame.draw.arc(surface, (255, 200, 160), (mx - size, my - size, size * 2, size * 2), rim_angle - 0.7, rim_angle + 0.7, 2)

    def _draw_goodie(self, surface: pygame.Surface, g: dict) -> None:
        """
        Draws one rotating pickup capsule with an icon and glow.

        :param g: The goodie state dictionary.
        """
        gx, gy = int(g["x"]), int(g["y"])
        rot = self.time_counter * 4.0
        glow = 7 + int(2 * abs(math.sin(rot)))
        pygame.draw.circle(surface, (25, 70, 35), (gx, gy), glow + 2, 1)
        pygame.draw.circle(surface, (50, 255, 50), (gx, gy), glow)
        pygame.draw.circle(surface, (220, 255, 220), (gx, gy), 4)
        pygame.draw.circle(surface, (255, 255, 255), (int(gx + 2 * math.cos(rot)), int(gy + 2 * math.sin(rot))), 1)

    def _apply_shake(self, surface: pygame.Surface) -> None:
        """
        Applies the reactor-hit screen shake by shifting the rendered content.

        :param surface: The surface to draw on.
        """
        if self.shake_timer <= 0.0:
            return
        dx = 3 if int(self.shake_timer * 40) % 2 == 0 else -3
        surface.blit(surface, (dx, 0))
        if dx > 0:
            pygame.draw.rect(surface, (10, 14, 34), (0, 0, dx, 240))
        else:
            pygame.draw.rect(surface, (10, 14, 34), (320 + dx, 0, -dx, 240))


def brighten_color(color: tuple[int, int, int], amount: int) -> tuple[int, int, int]:
    """
    Returns a brightened copy of a color, clamped to valid channels.

    :param color: The RGB color to brighten.
    :param amount: Value added to each channel.
    :return: The brightened RGB color.
    """
    return tuple(max(0, min(255, c + amount)) for c in color)  # type: ignore[return-value]


def shade(color: tuple[int, int, int], factor: float) -> tuple[int, int, int]:
    """
    Returns a darkened copy of a color, clamped to valid channels.

    :param color: The RGB color to darken.
    :param factor: Multiplier applied to every channel.
    :return: The darkened RGB color.
    """
    return tuple(max(0, min(255, int(c * factor))) for c in color)  # type: ignore[return-value]
