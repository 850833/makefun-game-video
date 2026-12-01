#!/usr/bin/env python3
"""Render the bounty video frames: prompt -> agent working -> the game running.

Draws every frame with PIL at 1920x1080 / 30fps into frames/, then the caller
encodes with ffmpeg and lays make.fun's referral end card over the last seconds.
The gameplay scene is a faithful simulation of index.html's Neon Breakout
(same geometry, colors and physics), with the paddle driven by a simple tracker.
"""
import math
import os
import random
from collections import deque
from dataclasses import dataclass, field

from PIL import Image, ImageDraw, ImageFont

W, H, FPS = 1920, 1080, 30
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "frames")
os.makedirs(OUT, exist_ok=True)

FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
FONT_R = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
FONT_M = os.path.join(os.path.dirname(os.path.abspath(__file__)), "JetBrainsMono-Bold.ttf")

BG = (5, 5, 16)
INK = (232, 246, 255)
DIM = (111, 135, 184)
CYAN = (0, 229, 255)
PINK = (255, 46, 166)
YELLOW = (255, 230, 0)
GRID = (18, 28, 74)          # faint background grid lines
GRID_STEP = 48               # grid spacing in game coords
BANNER_TIME = 1.1            # seconds the LEVEL banner stays on screen
SHARD_LIFE = 0.9             # seconds a brick shard survives

ROW_COLORS = [(255, 46, 166), (255, 106, 0), (255, 230, 0), (61, 255, 122), (0, 229, 255), (138, 92, 255)]

# game-space geometry (960x600), shared by the simulation and the renderer
GW, GH = 960, 600
BALL_R = 8
BRICK_W, BRICK_H, BRICK_GAP = 70, 22, 6
BRICK_ROWS, BRICK_COLS = 6, 12
BRICK_TOP = 70


@dataclass
class Ball:
    x: float
    y: float
    vx: float = 0.0
    vy: float = 0.0
    stuck: bool = True
    stuck_t: float = 0.0


@dataclass
class Brick:
    x: float
    y: float
    color: tuple
    alive: bool = True

    @property
    def cx(self):
        return self.x + BRICK_W / 2

    @property
    def cy(self):
        return self.y + BRICK_H / 2


@dataclass
class Particle:
    """A round spark: position, velocity, remaining life 1..0, radius."""
    x: float
    y: float
    vx: float
    vy: float
    life: float
    color: tuple
    r: float


@dataclass
class Shard:
    """A rectangular splinter of a broken brick, tumbling as it falls."""
    x: float
    y: float
    vx: float
    vy: float
    angle: float
    spin: float
    w: float
    h: float
    color: tuple
    life: float = SHARD_LIFE


@dataclass
class Popup:
    x: float
    y: float
    text: str
    life: float = 1.0


@dataclass
class TrailPoint:
    x: float
    y: float
    age: float = 0.0   # seconds since the ball was here


@dataclass
class Paddle:
    w: float = 120
    h: float = 14
    x: float = GW / 2 - 60
    y: float = GH - 42

    @property
    def cx(self):
        return self.x + self.w / 2

PROMPT = (
    "Build a tiny browser game in one self-contained HTML file: a neon Breakout "
    "with glowing bricks in six colors, particle bursts when a brick breaks, a "
    "mouse-controlled paddle with angle control, score, three lives and levels. "
    "Make it beautiful: dark space background, twinkling stars, glow everywhere. "
    "No libraries, no assets — everything inline."
)

CODE_LINES = [
    "const cv = document.getElementById(\"game\");",
    "const ROW_COLORS = [\"#ff2ea6\", \"#ff6a00\", \"#ffe600\",",
    "                    \"#3dff7a\", \"#00e5ff\", \"#8a5cff\"];",
    "function makeBricks() {",
    "  for (let r = 0; r < 6; r++)",
    "    for (let c = 0; c < 12; c++)",
    "      bricks.push({ x: ..., y: ..., alive: true });",
    "}",
    "function burst(x, y, color, n) { /* particles */ }",
    "// paddle bounce with english:",
    "const ang = -Math.PI / 2 + hit * 1.05;",
    "ball.vx = Math.cos(ang) * speed;",
    "ball.vy = Math.sin(ang) * speed;",
    "ctx.shadowColor = b.color; ctx.shadowBlur = 14;",
    "requestAnimationFrame(loop);",
    "// game ready — opening it now",
]


def font(path, size):
    return ImageFont.truetype(path, size)


def wrap(draw, text, fnt, max_w):
    words, lines, cur = text.split(), [], ""
    for wd in words:
        t = (cur + " " + wd).strip()
        if draw.textlength(t, font=fnt) <= max_w:
            cur = t
        else:
            lines.append(cur)
            cur = wd
    if cur:
        lines.append(cur)
    return lines


def scene_prompt(t):
    img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img)
    f_big = font(FONT, 92)
    f_mid = font(FONT_R, 42)
    f_small = font(FONT_R, 34)
    d.text((W // 2, 170), "ONE PROMPT", font=f_big, fill=PINK, anchor="mm")
    d.text((W // 2, 262), "an AI coding agent builds a game while you watch", font=f_small, fill=DIM, anchor="mm")
    # typewriter prompt box
    box = (260, 340, W - 260, 880)
    d.rounded_rectangle(box, 18, outline=(27, 42, 107), width=3, fill=(9, 12, 34))
    d.text((box[0] + 36, box[1] + 26), "> prompt", font=font(FONT_M, 30), fill=CYAN)
    shown = PROMPT[: int(len(PROMPT) * min(t / 4.2, 1.0))]
    lines = wrap(d, shown, f_mid, box[2] - box[0] - 80)
    y = box[1] + 92
    for ln in lines:
        d.text((box[0] + 40, y), ln, font=f_mid, fill=INK)
        y += 56
    if int(t * 2) % 2 == 0 and t < 4.4:
        last = lines[-1] if lines else ""
        cx = box[0] + 40 + d.textlength(last, font=f_mid) + 6
        d.rectangle([cx, y - 56 + 6, cx + 4, y - 56 + 46], fill=CYAN)
    return img


def scene_working(t):
    img = Image.new("RGB", (W, 1080), BG)
    d = ImageDraw.Draw(img)
    d.text((W // 2, 120), "THE AGENT IS BUILDING IT…", font=font(FONT, 64), fill=CYAN, anchor="mm")
    box = (200, 210, W - 200, 920)
    d.rounded_rectangle(box, 18, outline=(27, 42, 107), width=3, fill=(7, 9, 26))
    d.ellipse([box[0] + 26, box[1] + 22, box[0] + 46, box[1] + 42], fill=(255, 95, 86))
    d.ellipse([box[0] + 58, box[1] + 22, box[0] + 78, box[1] + 42], fill=(255, 189, 46))
    d.ellipse([box[0] + 90, box[1] + 22, box[0] + 110, box[1] + 42], fill=(39, 201, 63))
    d.text((box[0] + 140, box[1] + 18), "index.html — Neon Breakout", font=font(FONT_M, 28), fill=DIM)
    f_code = font(FONT_M, 31)
    n = min(int(t / 0.5) + 1, len(CODE_LINES))
    y = box[1] + 84
    for i in range(n):
        d.text((box[0] + 44, y), CODE_LINES[i], font=f_code, fill=(190, 233, 255))
        y += 44
    if int(t * 2) % 2 == 0:
        d.rectangle([box[0] + 44, y + 4, box[0] + 62, y + 38], fill=CYAN)
    return img


class Game:
    """Mirror of index.html physics in 960x600 game coords, paddle auto-tracked.

    State lives in the dataclasses above; this class only advances it. Effects
    beyond the browser game (shards, trail, level banner) exist purely so the
    rendered video looks alive.
    """

    def __init__(self, seed=7):
        self.rng = random.Random(seed)
        self.score = 0
        self.lives = 3
        self.level = 1
        self.paddle = Paddle()
        self.stars = [(self.rng.uniform(0, GW), self.rng.uniform(0, GH),
                       self.rng.uniform(.4, 2), self.rng.uniform(0, 6.28)) for _ in range(90)]
        self.particles = []          # list[Particle]
        self.shards = []             # list[Shard]
        self.popups = []             # list[Popup]
        self.trail = deque(maxlen=18)  # deque[TrailPoint], newest last
        self.banner_t = 0.0          # >0 while the LEVEL banner shows
        self.bricks = []
        self.ball = None
        self.make_bricks()
        self.reset_ball()

    # -- setup ------------------------------------------------------------
    def make_bricks(self):
        left = (GW - (BRICK_COLS * (BRICK_W + BRICK_GAP) - BRICK_GAP)) / 2
        self.bricks = [
            Brick(left + c * (BRICK_W + BRICK_GAP), BRICK_TOP + r * (BRICK_H + BRICK_GAP), ROW_COLORS[r])
            for r in range(BRICK_ROWS) for c in range(BRICK_COLS)
        ]

    def reset_ball(self):
        self.ball = Ball(self.paddle.cx, self.paddle.y - 10)
        self.trail.clear()

    def launch(self):
        speed = 4.6 + self.level * .5
        ang = -math.pi / 2 + self.rng.uniform(-.25, .25)
        self.ball.vx, self.ball.vy = math.cos(ang) * speed, math.sin(ang) * speed
        self.ball.stuck = False

    # -- effects ----------------------------------------------------------
    def burst(self, x, y, color, n):
        for _ in range(n):
            a = self.rng.uniform(0, 6.28)
            s = self.rng.uniform(.6, 4)
            self.particles.append(Particle(x, y, math.cos(a) * s, math.sin(a) * s - 1,
                                           1.0, color, self.rng.uniform(1.4, 4.4)))

    def shatter(self, brick):
        """Split a broken brick into a few tumbling rectangular shards."""
        cols = 3
        sw = BRICK_W / cols
        for i in range(cols):
            self.shards.append(Shard(
                x=brick.x + i * sw + sw / 2,
                y=brick.cy,
                vx=self.rng.uniform(-1.6, 1.6),
                vy=self.rng.uniform(-2.2, -.4),
                angle=self.rng.uniform(0, 6.28),
                spin=self.rng.uniform(-.35, .35),
                w=sw * self.rng.uniform(.7, 1.0),
                h=BRICK_H * self.rng.uniform(.5, .9),
                color=brick.color,
            ))

    # -- simulation -------------------------------------------------------
    def _track_paddle(self):
        """Follow the ball with a human-like lag, aiming for varied angles."""
        target = self.ball.x - self.paddle.w / 2 + math.sin(self.score * .7) * 18
        self.paddle.x += (target - self.paddle.x) * .30
        self.paddle.x = max(0, min(GW - self.paddle.w, self.paddle.x))

    def _move_ball(self):
        b = self.ball
        b.x += b.vx
        b.y += b.vy
        if b.x < BALL_R:
            b.x, b.vx = BALL_R, -b.vx
        if b.x > GW - BALL_R:
            b.x, b.vx = GW - BALL_R, -b.vx
        if b.y < BALL_R:
            b.y, b.vy = BALL_R, -b.vy

    def _paddle_bounce(self):
        b, p = self.ball, self.paddle
        if b.vy <= 0:
            return
        if not (b.y + BALL_R >= p.y and b.y + BALL_R <= p.y + p.h + 6
                and p.x - BALL_R <= b.x <= p.x + p.w + BALL_R):
            return
        hit = (b.x - p.cx) / (p.w / 2)
        speed = math.hypot(b.vx, b.vy) * 1.012
        ang = -math.pi / 2 + hit * 1.05
        b.vx, b.vy = math.cos(ang) * speed, math.sin(ang) * speed
        b.y = p.y - BALL_R - 1
        self.burst(b.x, p.y, CYAN, 5)

    def _brick_hit(self):
        b = self.ball
        for brick in self.bricks:
            if not brick.alive:
                continue
            if not (b.x + BALL_R > brick.x and b.x - BALL_R < brick.x + BRICK_W
                    and b.y + BALL_R > brick.y and b.y - BALL_R < brick.y + BRICK_H):
                continue
            brick.alive = False
            self.score += 10
            self.burst(brick.cx, brick.cy, brick.color, 12)
            self.shatter(brick)
            self.popups.append(Popup(brick.cx, brick.y, "+10"))
            # bounce off the shallower-penetration axis
            pen_x = min(b.x + BALL_R - brick.x, brick.x + BRICK_W - (b.x - BALL_R))
            pen_y = min(b.y + BALL_R - brick.y, brick.y + BRICK_H - (b.y - BALL_R))
            if pen_x < pen_y:
                b.vx *= -1
            else:
                b.vy *= -1
            return

    def _level_cleared(self):
        self.level += 1
        self.banner_t = BANNER_TIME
        self.make_bricks()
        self.reset_ball()

    def _ball_lost(self):
        self.lives -= 1
        self.burst(self.ball.x, GH - 4, PINK, 18)
        if self.lives <= 0:
            self.lives = 3
            self.score = 0
            self.level = 1
            self.make_bricks()
        self.reset_ball()

    def _age_effects(self, dt):
        for p in self.particles:
            p.x += p.vx
            p.y += p.vy
            p.vy += .06
            p.life -= .022
        self.particles = [p for p in self.particles if p.life > 0]
        for s in self.shards:
            s.x += s.vx
            s.y += s.vy
            s.vy += .18          # shards fall faster than sparks
            s.angle += s.spin
            s.life -= dt
        self.shards = [s for s in self.shards if s.life > 0 and s.y < GH + 30]
        for pop in self.popups:
            pop.y -= .9
            pop.life -= .02
        self.popups = [pop for pop in self.popups if pop.life > 0]
        for tp in self.trail:
            tp.age += dt
        while self.trail and self.trail[0].age > .45:
            self.trail.popleft()
        if self.banner_t > 0:
            self.banner_t -= dt

    def step(self, dt):
        self._track_paddle()
        b = self.ball
        if b.stuck:
            b.x = self.paddle.cx
            b.y = self.paddle.y - 10
            b.stuck_t += dt
            if b.stuck_t > .8:
                self.launch()
        else:
            self._move_ball()
            self._paddle_bounce()
            self._brick_hit()
            self.trail.append(TrailPoint(b.x, b.y))
            if all(not brick.alive for brick in self.bricks):
                self._level_cleared()
            elif b.y - BALL_R > GH:
                self._ball_lost()
        self._age_effects(dt)


class View:
    """Maps 960x600 game coords onto the 1920x1080 frame (scale x1.55)."""

    SCALE = 1.55

    def __init__(self):
        self.ox = (W - GW * self.SCALE) / 2
        self.oy = 170

    def x(self, gx):
        return self.ox + gx * self.SCALE

    def y(self, gy):
        return self.oy + gy * self.SCALE

    def s(self, v):
        return v * self.SCALE


def draw_background(d, view, stars, t):
    """Playfield panel, faint grid, and two parallax layers of stars."""
    d.rounded_rectangle([view.ox - 6, view.oy - 6, view.x(GW) + 6, view.y(GH) + 6], 16,
                        outline=(27, 42, 107), width=3, fill=(8, 10, 30, 255))
    for gx in range(0, GW + 1, GRID_STEP):
        d.line([view.x(gx), view.oy, view.x(gx), view.y(GH)], fill=GRID + (90,))
    for gy in range(0, GH + 1, GRID_STEP):
        d.line([view.ox, view.y(gy), view.x(GW), view.y(gy)], fill=GRID + (90,))
    for (sx, sy, sr, tw) in stars:
        # big stars twinkle slowly, small ones faster — reads as two depths
        a = int(90 + 70 * math.sin(t * (1.4 if sr > 1.2 else 2.3) + tw))
        d.ellipse([view.x(sx) - sr, view.y(sy) - sr, view.x(sx) + sr, view.y(sy) + sr],
                  fill=(191, 233, 255, a))


def draw_bricks(d, view, bricks):
    for b in bricks:
        if not b.alive:
            continue
        x, y = view.x(b.x), view.y(b.y)
        w, h = view.s(BRICK_W), view.s(BRICK_H)
        d.rounded_rectangle([x - 4, y - 4, x + w + 4, y + h + 4], 8, fill=b.color + (60,))
        d.rounded_rectangle([x, y, x + w, y + h], 7, fill=b.color + (255,))
        d.rounded_rectangle([x + 4, y + 4, x + w - 4, y + 11], 4, fill=(255, 255, 255, 90))


def draw_shards(d, view, shards):
    """Broken-brick splinters: rotated quads fading out as they fall."""
    for s in shards:
        cx, cy = view.x(s.x), view.y(s.y)
        hw, hh = view.s(s.w) / 2, view.s(s.h) / 2
        ca, sa = math.cos(s.angle), math.sin(s.angle)
        pts = [(cx + dx * ca - dy * sa, cy + dx * sa + dy * ca)
               for dx, dy in ((-hw, -hh), (hw, -hh), (hw, hh), (-hw, hh))]
        alpha = int(255 * max(s.life / SHARD_LIFE, 0))
        d.polygon(pts, fill=s.color + (alpha,))


def draw_paddle(d, view, paddle):
    px, py = view.x(paddle.x), view.y(paddle.y)
    w, h = view.s(paddle.w), view.s(paddle.h)
    d.rounded_rectangle([px - 5, py - 5, px + w + 5, py + h + 5], 10, fill=CYAN + (70,))
    d.rounded_rectangle([px, py, px + w, py + h], 9, fill=CYAN + (255,))


def draw_ball(d, view, ball, trail):
    """Ball with a tapered ribbon trail and an exponential-falloff glow.

    The trail is drawn as segments between consecutive remembered points;
    each segment's width and alpha decay with the age of its older end, so
    the ribbon thins and fades the further it is behind the ball.
    """
    pts = [(view.x(tp.x), view.y(tp.y), tp.age) for tp in trail]
    for (x1, y1, age), (x2, y2, _) in zip(pts, pts[1:]):
        k = max(0.0, 1.0 - age / .45)
        d.line([x1, y1, x2, y2], fill=(170, 230, 255, int(150 * k)), width=max(1, int(14 * k)))
    bx, by = view.x(ball.x), view.y(ball.y)
    for r, a in ((34, 22), (26, 40), (19, 68)):
        d.ellipse([bx - r, by - r, bx + r, by + r], fill=(255, 255, 255, a))
    d.ellipse([bx - 12, by - 12, bx + 12, by + 12], fill=(255, 255, 255, 255))


def draw_particles(d, view, particles):
    for p in particles:
        x, y = view.x(p.x), view.y(p.y)
        r = view.s(p.r)
        d.ellipse([x - r, y - r, x + r, y + r], fill=p.color + (int(255 * max(p.life, 0)),))


def draw_popups(d, view, popups):
    f_pop = font(FONT, 30)
    for pop in popups:
        d.text((view.x(pop.x), view.y(pop.y)), pop.text, font=f_pop,
               fill=YELLOW + (int(255 * max(pop.life, 0)),), anchor="mm")


def draw_hud(d, g):
    d.text((W // 2, 66), "NEON BREAKOUT", font=font(FONT, 54), fill=CYAN, anchor="mm")
    hud = f"SCORE {g.score}      LIVES {g.lives}      LEVEL {g.level}"
    d.text((W // 2, 128), hud, font=font(FONT, 34), fill=(159, 216, 255), anchor="mm")


def draw_banner(d, g):
    """LEVEL banner that scales in and fades out after a level is cleared."""
    if g.banner_t <= 0:
        return
    frac = g.banner_t / BANNER_TIME
    alpha = int(255 * min(1.0, frac * 2))          # fade out over the last half
    size = int(64 + 36 * (1 - frac))               # settle from large to normal
    d.text((W // 2, H // 2), f"LEVEL {g.level}", font=font(FONT, size),
           fill=YELLOW + (alpha,), anchor="mm")


def draw_game(g, t, overlay=None):
    img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img, "RGBA")
    view = View()
    draw_hud(d, g)
    draw_background(d, view, g.stars, t)
    draw_bricks(d, view, g.bricks)
    draw_shards(d, view, g.shards)
    draw_paddle(d, view, g.paddle)
    draw_ball(d, view, g.ball, g.trail)
    draw_particles(d, view, g.particles)
    draw_popups(d, view, g.popups)
    draw_banner(d, g)
    if overlay:
        d.rounded_rectangle([240, 880, W - 240, 1010], 16, fill=(5, 5, 16, 200), outline=(27, 42, 107), width=2)
        d.text((W // 2, 918), overlay[0], font=font(FONT, 40), fill=INK, anchor="mm")
        d.text((W // 2, 972), overlay[1], font=font(FONT, 36), fill=YELLOW, anchor="mm")
    return img


def main():
    total = 45.0
    n_frames = int(total * FPS)
    g = Game()
    for i in range(n_frames):
        t = i / FPS
        if t < 5:
            img = scene_prompt(t)
        elif t < 14:
            img = scene_working(t - 5)
        elif t < 40:
            g.step(1 / FPS)
            img = draw_game(g, t)
        else:
            g.step(1 / FPS)
            img = draw_game(g, t, overlay=("Built by my AI agent — from one prompt.", "Come build on make.fun"))
        img.save(os.path.join(OUT, f"f{i:05d}.png"))
        if i % 150 == 0:
            print(f"frame {i}/{n_frames}")
    print("done", n_frames)


if __name__ == "__main__":
    main()
