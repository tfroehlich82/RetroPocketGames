# ==========================================
# MATRIX INVADERS v2.0 (CLASSIC)
# A classic Space Invaders demake with a cyber look.
# A marching formation accelerates as it thins out, only the lowest invader
# per column fires, a mystery UFO crosses the top for bonus points, and
# destructible bunkers shield the single-hit defender over three lives.
# ==========================================
from __future__ import annotations

import math
import random

import pygame

from pocket_games.games.base import BaseGame

UFO_INTERVAL = 15.0
UFO_Y = 30.0
MAX_PLAYER_BULLETS = 2
RESPAWN_INVULNERABILITY = 1.2
LIVES = 3


def shade(color: tuple[int, int, int], factor: float) -> tuple[int, int, int]:
    """
    Returns a darkened copy of a color, clamped to valid channels.

    :param color: The RGB color to darken.
    :param factor: Multiplier applied to every channel.
    :return: The darkened RGB color.
    """
    return tuple(max(0, min(255, int(c * factor))) for c in color)  # type: ignore[return-value]


class MatrixInvadersGame(BaseGame):
    def __init__(self, engine) -> None:
        super().__init__(engine, game_name="Matrix Invaders")
        self.px = 160.0
        self.lives = LIVES
        self.invulnerable_timer = 0.0
        self.bullets: list[dict] = []
        self.enemy_bullets: list[dict] = []
        self.bugs: list[dict] = []
        self.bunkers: list[dict] = []
        self.particles: list[dict] = []
        self.ufo: dict | None = None
        self.ufo_timer = UFO_INTERVAL
        self.wave = 1
        self.formation_dir = 1.0
        self.formation_speed = 22.0
        self.rest_timer = 0.0
        self.anim_timer = 0.0
        self.rain_columns = [
            {
                "x": float(6 + (i % 24) * 13),
                "y": random.uniform(-240.0, 0.0),
                "speed": random.uniform(60.0, 140.0),
            }
            for i in range(24)
        ]
        self._glyph_cache: dict[tuple[str, int], pygame.Surface] = {}
        self._start_wave()

    def _start_wave(self) -> None:
        self.bugs.clear()
        self.enemy_bullets.clear()
        self.bullets.clear()

        # Limit the number of columns/rows to prevent overwhelming the player
        cols = min(7, 4 + (self.wave // 3))
        rows = min(4, 2 + (self.wave // 3))
        start_x = max(25, 160 - (cols * 20))
        start_y = 45
        spacing_x = 40
        spacing_y = 25

        for r in range(rows):
            # Stronger enemy types in higher waves instead of too many enemies
            if r == 0 and self.wave >= 6:
                b_type = "cyber_lord"
            elif r == 0 and self.wave >= 3:
                b_type = "elite"
            elif r == 0:
                b_type = "tank"
            elif r == 1:
                b_type = "speeder"
            else:
                b_type = "drone"

            base_hp = 3 if b_type == "cyber_lord" else (2 if b_type in ["elite", "tank"] else 1)
            hp = min(4, base_hp + (self.wave // 4))

            for c in range(cols):
                self.bugs.append(
                    {
                        "x": float(start_x + c * spacing_x),
                        "y": float(start_y + r * spacing_y),
                        "type": b_type,
                        "hp": hp,
                        "max_hp": hp,
                        "can_shoot": b_type in ["tank", "elite", "speeder", "cyber_lord"],
                        "shoot_cooldown": random.uniform(2.0, 5.0),
                        "is_diving": False,
                        "phase": c % 2,
                    }
                )

        self.total_wave_bugs = len(self.bugs)
        self.formation_speed = 20.0 + (self.wave * 2.0)

        self.bunkers.clear()
        if self.wave >= 2:
            bunker_xs = [70, 160, 250]
            for bx in bunker_xs:
                for bx_offset in [-12, 0, 12]:
                    self.bunkers.append(
                        {"rect": pygame.Rect(bx + bx_offset - 5, 180, 10, 10), "hp": 3}
                    )
                # Notch: the classic bunker gap at the bottom centre.
                for bx_offset in [-12, 12]:
                    self.bunkers.append(
                        {"rect": pygame.Rect(bx + bx_offset - 5, 190, 10, 8), "hp": 3}
                    )

    # ------------------------------------------------------------------
    # Input
    # ------------------------------------------------------------------

    def handle_input(self) -> None:
        super().handle_input()
        if not self.active or self.game_over or self.rest_timer > 0:
            return

        inp = self.engine.input
        speed = 220.0
        dt = 0.016

        if inp.is_left_pressed():
            self.px = max(20.0, self.px - speed * dt)
        if inp.is_right_pressed():
            self.px = min(300.0, self.px + speed * dt)

        if inp.is_action_just_pressed() and len(self.bullets) < MAX_PLAYER_BULLETS:
            self.bullets.append({"x": self.px, "y": 205.0})
            self.engine.audio.play("select")

    # ------------------------------------------------------------------
    # Update
    # ------------------------------------------------------------------

    def update(self, dt: float) -> None:
        super().update(dt)
        if not self.active or self.paused or self.game_over:
            return

        if self.rest_timer > 0:
            self.rest_timer -= dt
            return

        self.anim_timer += dt
        if self.invulnerable_timer > 0:
            self.invulnerable_timer -= dt

        self._update_rain(dt)
        self._update_particles(dt)
        self._update_bullets(dt)
        self._update_ufo(dt)
        self._update_formation(dt)

        if len(self.bugs) == 0:
            self.wave += 1
            self.add_score(400 * self.wave)
            self.rest_timer = 2.0
            self.play_sound("confirm")
            self._start_wave()
            return

        self._check_bugs_reached_bottom()

    def _update_rain(self, dt: float) -> None:
        """
        Advances the Matrix-rain glyph columns.

        :param dt: Time step in seconds.
        """
        for col in self.rain_columns:
            col["y"] += col["speed"] * dt
            if col["y"] > 260:
                col["y"] = random.uniform(-120.0, -10.0)
                col["x"] = float(random.randint(4, 310))

    def _update_particles(self, dt: float) -> None:
        """
        Moves particles and removes the expired ones.

        :param dt: Time step in seconds.
        """
        for p in self.particles[:]:
            p["x"] += p["vx"] * dt
            p["y"] += p["vy"] * dt
            p["life"] -= dt
            if p["life"] <= 0:
                self.particles.remove(p)

    def _spawn_explosion(self, x: float, y: float, color: tuple[int, int, int], count: int = 6) -> None:
        """
        Spawns a small shard burst at a position.

        :param x: Explosion x coordinate.
        :param y: Explosion y coordinate.
        :param color: Shard color.
        :param count: Number of shards.
        """
        for _ in range(count):
            angle = random.uniform(0, math.pi * 2)
            spd = random.uniform(30, 80)
            self.particles.append(
                {
                    "x": x,
                    "y": y,
                    "vx": math.cos(angle) * spd,
                    "vy": math.sin(angle) * spd,
                    "life": 0.3,
                    "color": color,
                }
            )

    def _hit_player(self) -> None:
        """
        Costs one life for a single-hit player and respawns with brief
        invulnerability. Ends the game when the last life is gone.
        """
        if self.invulnerable_timer > 0:
            return
        self.lives -= 1
        self.play_sound("hit")
        self._spawn_explosion(self.px, 210.0, (255, 80, 80), 10)
        if self.lives <= 0:
            self.game_over = True
            self.play_sound("gameover")
            return
        self.px = 160.0
        self.invulnerable_timer = RESPAWN_INVULNERABILITY

    def _update_bullets(self, dt: float) -> None:
        """
        Moves player and enemy bullets, applies bunker damage and player hits.

        :param dt: Time step in seconds.
        """
        for b in self.bullets[:]:
            b["y"] -= 420.0 * dt
            if b["y"] < 10:
                self.bullets.remove(b)
                continue
            if self.ufo is not None and abs(b["x"] - self.ufo["x"]) < 16 and abs(b["y"] - UFO_Y) < 10:
                self.bullets.remove(b)
                pts = 300 if self.wave % 5 == 0 else (150 if self.wave % 2 == 1 else 200)
                self.add_score(pts)
                self.play_sound("confirm")
                self._spawn_explosion(self.ufo["x"], UFO_Y, (255, 215, 0), 10)
                self.ufo = None

        for eb in self.enemy_bullets[:]:
            eb["y"] += eb["speed"] * dt

            eb_rect = pygame.Rect(int(eb["x"]) - 2, int(eb["y"]) - 4, 4, 8)
            bunker_hit = False
            for bk in self.bunkers[:]:
                if bk["rect"].colliderect(eb_rect):
                    bk["hp"] -= 1
                    if bk["hp"] <= 0:
                        self.bunkers.remove(bk)
                    bunker_hit = True
                    break

            if bunker_hit:
                self.enemy_bullets.remove(eb)
                continue

            if self.invulnerable_timer <= 0 and abs(eb["x"] - self.px) < 12 and abs(eb["y"] - 215.0) < 14:
                self.enemy_bullets.remove(eb)
                self._hit_player()
                if self.game_over:
                    return
                continue

            if eb["y"] > 240:
                self.enemy_bullets.remove(eb)

    def _update_ufo(self, dt: float) -> None:
        """
        Spawns the mystery UFO periodically and moves it across the top.

        :param dt: Time step in seconds.
        """
        if self.ufo is None:
            self.ufo_timer -= dt
            if self.ufo_timer <= 0:
                self.ufo_timer = UFO_INTERVAL
                direction = random.choice((-1.0, 1.0))
                self.ufo = {
                    "x": -20.0 if direction > 0 else 340.0,
                    "dir": direction,
                    "speed": 90.0,
                }
            return
        self.ufo["x"] += self.ufo["dir"] * self.ufo["speed"] * dt
        if self.ufo["x"] < -30 or self.ufo["x"] > 350:
            self.ufo = None

    def _lowest_bug_per_column(self) -> list[dict]:
        """
        Returns the bugs that may fire: the lowest survivor of each column.

        :return: The bugs allowed to shoot.
        """
        shooters = []
        for bug in self.bugs:
            lower = [
                other
                for other in self.bugs
                if other is not bug and abs(other["x"] - bug["x"]) < 2.0 and other["y"] > bug["y"]
            ]
            if not lower:
                shooters.append(bug)
        return shooters

    def _update_formation(self, dt: float) -> None:
        """
        Marches the formation sideways, dives kamikaze invaders, fires the
        lowest invader per column and steps down at the edges.

        :param dt: Time step in seconds.
        """
        # Classic accelerando: the formation speeds up as it thins out.
        speed = self.formation_speed + (self.total_wave_bugs - len(self.bugs)) * 1.5

        shooters = self._lowest_bug_per_column()
        edge_reached = False
        for bug in self.bugs:
            # From level 8: kamikaze invaders dive straight down at the player
            if self.wave >= 8 and not bug["is_diving"] and random.random() < 0.001 * self.wave:
                bug["is_diving"] = True

            if bug["is_diving"]:
                bug["y"] += 140.0 * dt
            else:
                bug["x"] += speed * self.formation_dir * dt
                if bug["x"] > 295 or bug["x"] < 25:
                    edge_reached = True

            if bug in shooters and bug.get("can_shoot") and not bug["is_diving"]:
                bug["shoot_cooldown"] -= dt
                if bug["shoot_cooldown"] <= 0:
                    bug["shoot_cooldown"] = random.uniform(1.8, 4.5) - min(
                        1.2, self.wave * 0.1
                    )
                    self.enemy_bullets.append(
                        {
                            "x": bug["x"],
                            "y": bug["y"] + 8,
                            "speed": 130.0 + (self.wave * 10.0),
                        }
                    )

        if edge_reached:
            self.formation_dir *= -1.0
            for bug in self.bugs:
                if not bug["is_diving"]:
                    bug["y"] += 8.0

        for bug in self.bugs[:]:
            if bug["y"] >= 200 or (bug["is_diving"] and bug["y"] >= 230):
                self.game_over = True
                self.play_sound("gameover")
                return

            if self.invulnerable_timer <= 0 and abs(bug["x"] - self.px) < 16 and abs(bug["y"] - 215.0) < 16:
                self.game_over = True
                self.play_sound("gameover")
                return

        self._collide_player_bullets()

    def _collide_player_bullets(self) -> None:
        """
        Applies player bullet hits to the invaders.
        """
        for b in self.bullets[:]:
            for bug in self.bugs[:]:
                if abs(b["x"] - bug["x"]) < 12 and abs(b["y"] - bug["y"]) < 12:
                    self.bullets.remove(b)
                    bug["hp"] -= 1
                    if bug["hp"] <= 0:
                        self.bugs.remove(bug)
                        pts = (
                            100
                            if bug["type"] == "cyber_lord"
                            else (60 if bug["type"] == "elite" else (40 if bug["type"] == "tank" else 25))
                        )
                        self.add_score(pts)
                        self.play_sound("confirm")
                        self._spawn_explosion(bug["x"], bug["y"], (0, 255, 180))
                    else:
                        self.play_sound("select")
                    break

    def _check_bugs_reached_bottom(self) -> None:
        """
        Placeholder kept for readability; the reach-bottom check lives in
        ``_update_formation``.
        """

    # ------------------------------------------------------------------
    # Rendering
    # ------------------------------------------------------------------

    def _glyph(self, char: str, color: tuple[int, int, int]) -> pygame.Surface:
        """
        Returns a cached glyph surface for the Matrix rain.

        :param char: The glyph character.
        :param color: Glyph color.
        :return: The cached rendered glyph.
        """
        key = (char, color)
        glyph = self._glyph_cache.get(key)
        if glyph is None:
            glyph = self.font.render(char, True, color)
            self._glyph_cache[key] = glyph
        return glyph

    def _draw_rain(self, surface: pygame.Surface) -> None:
        """
        Draws the Matrix-rain columns: a bright head glyph with a fading trail.

        :param surface: The surface to draw on.
        """
        for col in self.rain_columns:
            x, y = int(col["x"]), int(col["y"])
            for step in range(5):
                gy = y - step * 10
                if gy < -10 or gy > 240:
                    continue
                char = "01<>*+"[(int(x) + step) % 6]
                brightness = 180 - step * 38
                color = (0, brightness, 60)
                surface.blit(self._glyph(char, color), (x, gy))

    def _draw_bug(self, surface: pygame.Surface, bug: dict) -> None:
        """
        Draws one invader with a shaded two-frame march pose.

        :param surface: The surface to draw on.
        :param bug: The invader state dictionary.
        """
        bx, by = int(bug["x"]), int(bug["y"])
        frame = int(self.anim_timer * 3) % 2
        dark = (60, 10, 60)
        if bug["type"] == "drone":
            body = (255, 40, 120)
            pygame.draw.line(surface, dark, (bx - 6, by + 7), (bx - 8, by + 11), 2)
            pygame.draw.line(surface, dark, (bx + 6, by + 7), (bx + 8, by + 11), 2)
            pygame.draw.rect(surface, body, (bx - 8, by - 6, 16, 12), border_radius=3)
            pygame.draw.rect(surface, shade(body, 0.6), (bx - 8, by + 2, 16, 4), border_radius=2)
            eye_y = by - 3 + frame
            pygame.draw.rect(surface, (255, 255, 255), (bx - 4, eye_y, 2, 2))
            pygame.draw.rect(surface, (255, 255, 255), (bx + 2, eye_y, 2, 2))
        elif bug["type"] == "speeder":
            body = (255, 200, 0)
            wing = 2 if frame == 0 else -1
            pygame.draw.polygon(
                surface, body,
                [(bx, by - 9), (bx - 10, by + 6 + wing), (bx - 4, by + 4), (bx + 4, by + 4), (bx + 10, by + 6 + wing)],
            )
            pygame.draw.circle(surface, shade(body, 0.6), (bx, by + 2), 3)
            pygame.draw.circle(surface, (255, 255, 255), (bx, by - 1), 2)
        elif bug["type"] == "elite":
            body = (0, 255, 180)
            pygame.draw.line(surface, body, (bx - 6, by - 8), (bx - 10, by - 12 - frame * 2), 1)
            pygame.draw.line(surface, body, (bx + 6, by - 8), (bx + 10, by - 12 - frame * 2), 1)
            pygame.draw.polygon(
                surface, body,
                [(bx, by - 10), (bx - 12, by + 4), (bx + 12, by + 4)],
            )
            pygame.draw.polygon(surface, shade(body, 0.6), [(bx, by + 4), (bx - 12, by + 4), (bx - 8, by + 9), (bx + 8, by + 9)])
            pygame.draw.rect(surface, (255, 255, 255), (bx - 3, by - 2, 6, 4))
        elif bug["type"] == "cyber_lord":
            body = (255, 20, 220)
            pygame.draw.rect(surface, shade(body, 0.5), (bx - 14, by - 6, 28, 18), border_radius=5)
            pygame.draw.rect(surface, body, (bx - 14, by - 12, 28, 18), border_radius=5)
            crown = by - 14 - frame * 2
            pygame.draw.line(surface, body, (bx - 8, crown + 2), (bx - 6, crown), 2)
            pygame.draw.line(surface, body, (bx, crown + 1), (bx, crown - 2), 2)
            pygame.draw.line(surface, body, (bx + 8, crown + 2), (bx + 6, crown), 2)
            pygame.draw.rect(surface, (255, 255, 255), (bx - 8, by - 6, 6, 6))
            pygame.draw.rect(surface, (255, 255, 255), (bx + 2, by - 6, 6, 6))
        else:  # tank
            body = (180, 50, 240)
            pygame.draw.rect(surface, body, (bx - 12, by - 10, 24, 20), border_radius=4)
            pygame.draw.rect(surface, shade(body, 0.6), (bx - 12, by + 4, 24, 6), border_radius=2)
            pygame.draw.line(surface, body, (bx - 12, by - 10), (bx - 16, by - 14 - frame), 2)
            pygame.draw.line(surface, body, (bx + 12, by - 10), (bx + 16, by - 14 - frame), 2)
            pygame.draw.rect(surface, (255, 255, 255), (bx - 6, by - 5, 4, 4))
            pygame.draw.rect(surface, (255, 255, 255), (bx + 2, by - 5, 4, 4))

    def _draw_ufo(self, surface: pygame.Surface) -> None:
        """
        Draws the mystery UFO crossing the top.

        :param surface: The surface to draw on.
        """
        if self.ufo is None:
            return
        x, y = int(self.ufo["x"]), int(UFO_Y)
        blink = (pygame.time.get_ticks() // 120) % 2
        color = (255, 215, 0) if blink else (255, 170, 0)
        pygame.draw.ellipse(surface, color, (x - 14, y - 5, 28, 10))
        pygame.draw.ellipse(surface, (255, 255, 180), (x - 6, y - 9, 12, 7))
        pygame.draw.circle(surface, (255, 80, 80), (x - 8, y), 2)
        pygame.draw.circle(surface, (255, 80, 80), (x, y + 1), 2)
        pygame.draw.circle(surface, (255, 80, 80), (x + 8, y), 2)

    def _draw_hud(self, surface: pygame.Surface) -> None:
        """
        Draws the wave badge, the ship-icon lives and the score line.

        :param surface: The surface to draw on.
        """
        for i in range(self.lives):
            lx = 10 + i * 16
            pygame.draw.polygon(surface, (0, 255, 220), [(lx + 5, 6), (lx, 16), (lx + 10, 16)])
        hud_txt = self.font.render(f"WAVE {self.wave}", True, (255, 215, 0))
        surface.blit(hud_txt, (160 - hud_txt.get_width() // 2, 5))

    def render(self, surface: pygame.Surface) -> None:
        surface.fill((4, 10, 16))

        self._draw_rain(surface)

        for p in self.particles:
            pygame.draw.circle(surface, p["color"], (int(p["x"]), int(p["y"])), 2)

        for bk in self.bunkers:
            col = (
                (0, 180, 100)
                if bk["hp"] >= 3
                else ((180, 180, 0) if bk["hp"] == 2 else (180, 50, 50))
            )
            pygame.draw.rect(surface, col, bk["rect"], border_radius=2)
            pygame.draw.rect(surface, (20, 40, 25), bk["rect"], 1, border_radius=2)

        for col in self.bullets:
            # Tracer: bright head with a fading tail.
            pygame.draw.line(surface, (0, 120, 130), (int(col["x"]), int(col["y"]) + 14), (int(col["x"]), int(col["y"])), 2)
            pygame.draw.rect(
                surface,
                (0, 255, 255),
                (int(col["x"]) - 1, int(col["y"]), 3, 8),
                border_radius=1,
            )

        for eb in self.enemy_bullets:
            pygame.draw.line(surface, (120, 20, 40), (int(eb["x"]), int(eb["y"]) - 8), (int(eb["x"]), int(eb["y"])), 2)
            pygame.draw.rect(
                surface,
                (255, 50, 80),
                (int(eb["x"]) - 1, int(eb["y"]), 3, 8),
                border_radius=1,
            )

        self._draw_ufo(surface)

        for bug in self.bugs:
            self._draw_bug(surface, bug)

        px, py = int(self.px), 215
        visible = self.invulnerable_timer <= 0 or (pygame.time.get_ticks() // 100) % 2 == 0
        if visible:
            pygame.draw.polygon(
                surface,
                (0, 140, 120),
                [(px, py - 13), (px - 13, py + 12), (px + 13, py + 12)],
            )
            pygame.draw.polygon(
                surface,
                (0, 255, 220),
                [(px, py - 11), (px - 10, py + 10), (px + 10, py + 10)],
            )
            pygame.draw.rect(surface, (255, 100, 220), (px - 3, py + 2, 6, 8))
            pygame.draw.line(surface, (255, 255, 255), (px, py - 15), (px, py - 8), 2)
            if self.invulnerable_timer > 0:
                pygame.draw.circle(surface, (120, 220, 255), (px, py - 2), 20, 1)

        self._draw_hud(surface)

        if self.rest_timer > 0:
            rest_txt = self.title_font.render(
                f"PREPARE FOR WAVE {self.wave}...", True, (255, 215, 0)
            )
            surface.blit(rest_txt, (160 - rest_txt.get_width() // 2, 110))

        if self.game_over:
            go = self.title_font.render("SYSTEM BREACH", True, (255, 50, 80))
            surface.blit(go, (160 - go.get_width() // 2, 100))

        self.render_ui(surface)
