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

ROW_COLORS = [(255, 46, 166), (255, 106, 0), (255, 230, 0), (61, 255, 122), (0, 229, 255), (138, 92, 255)]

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
    """Mirror of index.html physics in 960x600 game coords, paddle auto-tracked."""

    def __init__(self, seed=7):
        self.rng = random.Random(seed)
        self.score = 0
        self.lives = 3
        self.level = 1
        self.pw, self.ph = 120, 14
        self.px = 480 - 60
        self.py = 600 - 42
        self.stars = [(self.rng.uniform(0, 960), self.rng.uniform(0, 600), self.rng.uniform(.4, 2), self.rng.uniform(0, 6.28)) for _ in range(90)]
        self.particles = []
        self.trail = []      # recent ball positions, oldest first, for the motion trail
        self.popups = []     # floating "+10" score labels: [x, y, life, text]
        self.make_bricks()
        self.reset_ball()

    def make_bricks(self):
        self.bricks = []
        left = (960 - (12 * (70 + 6) - 6)) / 2
        for r in range(6):
            for c in range(12):
                self.bricks.append([left + c * 76, 70 + r * 28, True, ROW_COLORS[r]])

    def reset_ball(self):
        self.bx = self.px + self.pw / 2
        self.by = self.py - 10
        self.bvx = self.bvy = 0.0
        self.stuck = True
        self.stuck_t = 0.0
        self.trail = []

    def launch(self):
        speed = 4.6 + self.level * .5
        ang = -math.pi / 2 + self.rng.uniform(-.25, .25)
        self.bvx, self.bvy = math.cos(ang) * speed, math.sin(ang) * speed
        self.stuck = False

    def burst(self, x, y, color, n):
        for _ in range(n):
            a = self.rng.uniform(0, 6.28)
            s = self.rng.uniform(.6, 4)
            self.particles.append([x, y, math.cos(a) * s, math.sin(a) * s - 1, 1.0, color, self.rng.uniform(1.4, 4.4)])

    def step(self, dt):
        # paddle tracks the ball with a human-like lag, aiming for varied angles
        target = self.bx - self.pw / 2 + math.sin(self.score * .7) * 18
        self.px += (target - self.px) * .30
        self.px = max(0, min(960 - self.pw, self.px))
        if self.stuck:
            self.bx = self.px + self.pw / 2
            self.by = self.py - 10
            self.stuck_t += dt
            if self.stuck_t > .8:
                self.launch()
        else:
            self.bx += self.bvx
            self.by += self.bvy
            if self.bx < 8:
                self.bx, self.bvx = 8, -self.bvx
            if self.bx > 952:
                self.bx, self.bvx = 952, -self.bvx
            if self.by < 8:
                self.by, self.bvy = 8, -self.bvy
            if self.bvy > 0 and self.by + 8 >= self.py and self.by + 8 <= self.py + self.ph + 6 \
                    and self.px - 8 <= self.bx <= self.px + self.pw + 8:
                hit = (self.bx - (self.px + self.pw / 2)) / (self.pw / 2)
                speed = math.hypot(self.bvx, self.bvy) * 1.012
                ang = -math.pi / 2 + hit * 1.05
                self.bvx, self.bvy = math.cos(ang) * speed, math.sin(ang) * speed
                self.by = self.py - 9
                self.burst(self.bx, self.py, CYAN, 5)
            for b in self.bricks:
                if not b[2]:
                    continue
                if self.bx + 8 > b[0] and self.bx - 8 < b[0] + 70 and self.by + 8 > b[1] and self.by - 8 < b[1] + 22:
                    b[2] = False
                    self.score += 10
                    self.burst(b[0] + 35, b[1] + 11, b[3], 14)
                    self.popups.append([b[0] + 35, b[1], 1.0, "+10"])
                    ol, orr = self.bx + 8 - b[0], b[0] + 70 - (self.bx - 8)
                    ot, ob = self.by + 8 - b[1], b[1] + 22 - (self.by - 8)
                    if min(ol, orr) < min(ot, ob):
                        self.bvx *= -1
                    else:
                        self.bvy *= -1
                    break
            if all(not b[2] for b in self.bricks):
                self.level += 1
                self.make_bricks()
                self.reset_ball()
            if self.by - 8 > 600:
                self.lives -= 1
                self.burst(self.bx, 596, PINK, 18)
                if self.lives <= 0:
                    self.lives = 3
                    self.score = 0
                    self.level = 1
                    self.make_bricks()
                self.reset_ball()
        for p in self.particles:
            p[0] += p[2]
            p[1] += p[3]
            p[3] += .06
            p[4] -= .022
        self.particles = [p for p in self.particles if p[4] > 0]
        # motion trail: remember where the ball has been (cleared while stuck)
        if not self.stuck:
            self.trail.append((self.bx, self.by))
            del self.trail[:-14]
        # score popups drift up and fade out
        for pop in self.popups:
            pop[1] -= .9
            pop[2] -= .02
        self.popups = [pop for pop in self.popups if pop[2] > 0]


def draw_game(g, t, overlay=None):
    img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img, "RGBA")
    # title + HUD
    d.text((W // 2, 66), "NEON BREAKOUT", font=font(FONT, 54), fill=CYAN, anchor="mm")
    hud = f"SCORE {g.score}      LIVES {g.lives}      LEVEL {g.level}"
    d.text((W // 2, 128), hud, font=font(FONT, 34), fill=(159, 216, 255), anchor="mm")
    # playfield: game coords 960x600 scaled x1.55, centered
    S = 1.55
    ox, oy = (W - 960 * S) / 2, 170
    d.rounded_rectangle([ox - 6, oy - 6, ox + 960 * S + 6, oy + 600 * S + 6], 16, outline=(27, 42, 107), width=3, fill=(8, 10, 30, 255))
    for (sx, sy, sr, tw) in g.stars:
        a = int(90 + 70 * math.sin(t * 1.4 + tw))
        d.ellipse([ox + sx * S - sr, oy + sy * S - sr, ox + sx * S + sr, oy + sy * S + sr], fill=(191, 233, 255, a))
    for b in g.bricks:
        if not b[2]:
            continue
        x, y = ox + b[0] * S, oy + b[1] * S
        d.rounded_rectangle([x - 4, y - 4, x + 70 * S + 4, y + 22 * S + 4], 8, fill=b[3] + (60,))
        d.rounded_rectangle([x, y, x + 70 * S, y + 22 * S], 7, fill=b[3] + (255,))
        d.rounded_rectangle([x + 4, y + 4, x + 70 * S - 4, y + 11], 4, fill=(255, 255, 255, 90))
    px, py = ox + g.px * S, oy + g.py * S
    d.rounded_rectangle([px - 5, py - 5, px + g.pw * S + 5, py + g.ph * S + 5], 10, fill=CYAN + (70,))
    d.rounded_rectangle([px, py, px + g.pw * S, py + g.ph * S], 9, fill=CYAN + (255,))
    bx, by = ox + g.bx * S, oy + g.by * S
    # motion trail: oldest positions faintest and smallest
    for i, (tx, ty) in enumerate(g.trail):
        frac = (i + 1) / len(g.trail)
        r = 3 + 9 * frac
        d.ellipse([ox + tx * S - r, oy + ty * S - r, ox + tx * S + r, oy + ty * S + r],
                  fill=(170, 230, 255, int(110 * frac)))
    # layered glow around the ball
    d.ellipse([bx - 32, by - 32, bx + 32, by + 32], fill=(255, 255, 255, 26))
    d.ellipse([bx - 24, by - 24, bx + 24, by + 24], fill=(255, 255, 255, 44))
    d.ellipse([bx - 18, by - 18, bx + 18, by + 18], fill=(255, 255, 255, 70))
    d.ellipse([bx - 12, by - 12, bx + 12, by + 12], fill=(255, 255, 255, 255))
    for p in g.particles:
        x, y = ox + p[0] * S, oy + p[1] * S
        r = p[6] * S
        d.ellipse([x - r, y - r, x + r, y + r], fill=p[5] + (int(255 * max(p[4], 0)),))
    f_pop = font(FONT, 30)
    for pop in g.popups:
        d.text((ox + pop[0] * S, oy + pop[1] * S), pop[3], font=f_pop,
               fill=YELLOW + (int(255 * max(pop[2], 0)),), anchor="mm")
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
