
import math
import random
import time

try:
    import tkinter as tk
except ImportError:  # lets the geometry be tested without a display
    tk = None

# ------------------------------------------------------------------ settings
W, H = 900, 900            # window size in pixels
SCALE = 185.0              # pixels per world unit
FOCAL = 4.2                # perspective strength
FPS = 30
BG = "#030201"
FONT = "Consolas"          # falls back to a default monospace font if missing
PHRASE = "let-it-bloom-lily-"
DUST_CHARS = "lilyletitbloom1"

COL_SP = 0.046             # spacing between letters across a petal
ROW_SP = 0.070             # spacing between letters along a petal
HALO = True                # soft dark-red glow behind the letters
HALO_EVERY = 2             # one halo for every N-th petal letter
FONT_SIZES = (6, 7, 8)     # far / mid / near letters
HALO_R = 8                 # glow disc radius in pixels
N_DUST = 90

ASM_T0, ASM_SPAN, ASM_TRAVEL = 1.7, 2.3, 1.5   # gathering phase
BLOOM_T0, BLOOM_DUR = 5.6, 12.2                # blooming phase
DUST_T0 = 9.0
YAW0, YAW_RATE = 0.4, 0.30

# petal spine: angle from vertical goes a -> a + b*u along the petal
BUD = dict(a=0.50, b=-0.95, L=1.70, W=0.17)
OPEN = dict(a=0.75, b=1.10, L=2.00, W=0.52)
CUP = 1.4                  # how much petal edges curl inwards
R0 = 0.05                  # petals start a hair away from the axis

RED = (214, 24, 14)
DEEP = (168, 10, 8)
ORANGE = (255, 128, 24)
YEL = (255, 222, 58)
PALE = (255, 236, 140)


# ------------------------------------------------------------------- helpers
def lerp(a, b, t):
    return a + (b - a) * t


def clamp(x, lo=0.0, hi=1.0):
    return lo if x < lo else hi if x > hi else x


def smooth(x):
    x = clamp(x)
    return x * x * (3 - 2 * x)


def ease_out(x):
    x = clamp(x)
    return 1 - (1 - x) ** 3


def mix(c1, c2, t):
    t = clamp(t)
    return (c1[0] + (c2[0] - c1[0]) * t,
            c1[1] + (c2[1] - c1[1]) * t,
            c1[2] + (c2[2] - c1[2]) * t)


def scale_rgb(c, f):
    return (c[0] * f, c[1] * f, c[2] * f)


def petal_width(u, exp):
    return max(0.0, math.sin(math.pi * u ** 0.75)) ** exp


def petal_rgb(u, v, rng):
    c = RED
    c = mix(c, DEEP, 0.35 * smooth((u - 0.2) / 0.4) * (1 - abs(v)))
    streak = math.exp(-(v / 0.22) ** 2) * (1 - u) ** 0.6          # bright midrib
    c = mix(c, ORANGE, 0.85 * streak)
    c = mix(c, YEL, 0.9 * smooth(1 - u / 0.22) * (0.5 + 0.5 * math.exp(-(v / 0.5) ** 2)))
    c = mix(c, YEL, smooth((u - 0.80) / 0.20) * 0.95)              # yellow tips
    return scale_rgb(c, rng.uniform(0.90, 1.08))


# --------------------------------------------------------------------- model
class Petal:
    def __init__(self, k, rng, char_start):
        self.phi = k * math.pi / 3 + rng.uniform(-0.05, 0.05)
        self.outer = (k % 2 == 0)
        self.delay = rng.uniform(0.0, 0.18) + (0.0 if self.outer else 0.10)
        self.lscale = rng.uniform(0.94, 1.06) * (1.0 if self.outer else 0.93)
        self.wscale = 0.88 if self.outer else 1.08
        self.da = (0.10 if self.outer else -0.12) + rng.uniform(-0.08, 0.08)
        self.db = (0.20 if self.outer else -0.20) + rng.uniform(-0.10, 0.10)
        self.exp = 0.95 if self.outer else 0.70
        self.rows = []     # (u, [(v, char, base_rgb, halo)])
        n_rows = max(8, int(OPEN["L"] / ROW_SP))
        ci = char_start
        for i in range(n_rows):
            u = (i + 0.5) / n_rows
            wopen = OPEN["W"] * self.wscale * petal_width(u, self.exp)
            n_cols = max(1, int(round(2 * wopen / COL_SP)))
            cols = []
            for j in range(n_cols):
                v = (j + 0.5) / n_cols * 2 - 1
                cols.append((v, PHRASE[ci % len(PHRASE)], petal_rgb(u, v, rng),
                             HALO and (ci % HALO_EVERY == 0)))
                ci += 1
            self.rows.append((u, cols))
        self.next_char = ci


class Stamen:
    def __init__(self, phi, rscale, yscale, n_fil, n_anther, pistil=False):
        self.phi, self.rscale, self.yscale = phi, rscale, yscale
        self.pistil = pistil
        self.n_fil, self.n_anther = n_fil, n_anther


class Scene:
    def __init__(self, seed=7):
        rng = random.Random(seed)
        self.petals = []
        ci = rng.randrange(len(PHRASE))
        for k in range(6):
            p = Petal(k, rng, ci)
            ci = p.next_char
            self.petals.append(p)

        self.stamens = []
        for k in range(6):
            self.stamens.append(Stamen(k * math.pi / 3 + math.pi / 6 + rng.uniform(-.2, .2),
                                       rng.uniform(0.55, 1.0), rng.uniform(0.86, 1.06), 16, 9))
        self.stamens.append(Stamen(0.0, 0.2, 1.0, 22, 6, pistil=True))

        # assign a char to every stamen particle
        self.stamen_chars = []
        for s in self.stamens:
            n = s.n_fil + s.n_anther
            self.stamen_chars.append([PHRASE[(ci + i) % len(PHRASE)] for i in range(n)])
            ci += n

        # count body particles (petals + stamens)
        n = sum(len(cols) for p in self.petals for _, cols in p.rows)
        n += sum(s.n_fil + s.n_anther for s in self.stamens)
        self.n_body = n
        self.appear = [ASM_T0 + ASM_SPAN * rng.random() ** 0.5 for _ in range(n)]
        self.cloud = [(rng.gauss(0, 0.17), 0.9 + rng.gauss(0, 0.17), rng.gauss(0, 0.17))
                      for _ in range(n)]
        self.jit = [rng.uniform(0.9, 1.08) for _ in range(n)]
        self._dust_cache = {}

    # ------------------------------------------------------------ one frame
    def frame(self, t):
        raw = clamp((t - BLOOM_T0) / BLOOM_DUR)
        b_g = smooth(raw)
        yaw = YAW0 + YAW_RATE * t
        pitch = lerp(0.10, 0.62, b_g)
        cam_y = lerp(0.85, 0.45, b_g)
        cy, sy = math.cos(yaw), math.sin(yaw)
        cp, sp = math.cos(pitch), math.sin(pitch)
        cx0, cy0 = W / 2, H / 2 + 20

        def project(wx, wy, wz):
            x1 = wx * cy + wz * sy
            z1 = -wx * sy + wz * cy
            y1 = wy - cam_y
            y2 = y1 * cp - z1 * sp
            z2 = y1 * sp + z1 * cp
            k = SCALE * FOCAL / (FOCAL - z2)
            return cx0 + x1 * k, cy0 - y2 * k, z2, k

        body = [None] * self.n_body
        idx = 0

        def assemble(i):
            """0..1 progress of letter i gathering; None if not born yet."""
            if t < self.appear[i]:
                return None
            return ease_out((t - self.appear[i]) / ASM_TRAVEL)

        def bucket(k):
            r = k / SCALE
            return 0 if r < 0.93 else (2 if r > 1.07 else 1)

        # ---- petals
        for p in self.petals:
            local = smooth(clamp((raw - p.delay) / (1 - p.delay)))
            sway = 0.025 * math.sin(t * 1.3 + p.phi * 2) * smooth((raw - 0.7) / 0.3)
            a = lerp(BUD["a"], OPEN["a"], local) + p.da * local + sway
            bb = lerp(BUD["b"], OPEN["b"], local) + p.db * local
            if abs(bb) < 1e-3:
                bb = 1e-3
            L = lerp(BUD["L"], OPEN["L"], local) * p.lscale
            Wd = lerp(BUD["W"], OPEN["W"], local) * p.wscale
            cphi, sphi = math.cos(p.phi), math.sin(p.phi)
            ca, sa = math.cos(a), math.sin(a)
            for u, cols in p.rows:
                th = a + bb * u
                cth, sth = math.cos(th), math.sin(th)
                R = R0 + L * (ca - cth) / bb
                Y = L * (sth - sa) / bb
                nr, ny = -cth, sth
                w = Wd * petal_width(u, p.exp)
                # surface normal -> camera space for shading
                nxw, nzw = nr * cphi, nr * sphi
                nx1 = nxw * cy + nzw * sy
                nz1 = -nxw * sy + nzw * cy
                nz2 = ny * sp + nz1 * cp
                facing = abs(nz2)
                for v, ch, base, halo in cols:
                    e = assemble(idx)
                    if e is None:
                        idx += 1
                        continue
                    s_ = v * w
                    off = CUP * s_ * s_
                    r = R + nr * off
                    wy = Y + ny * off
                    wx = r * cphi - s_ * sphi
                    wz = r * sphi + s_ * cphi
                    if e < 1.0:
                        c = self.cloud[idx]
                        wx, wy, wz = (c[0] + (wx - c[0]) * e, c[1] + (wy - c[1]) * e,
                                      c[2] + (wz - c[2]) * e)
                    sx, sy_, z2, k = project(wx, wy, wz)
                    shade = (0.55 + 0.45 * facing) * (0.78 + 0.22 * clamp((z2 + 2) / 4))
                    col = scale_rgb(mix(YEL, base, e), shade)
                    glow = halo and e >= 1.0
                    body[idx] = (sx, sy_, ch, col, bucket(k), glow,
                                 scale_rgb(col, 0.45) if glow else None)
                    idx += 1

        # ---- stamens and pistil
        for s, chars in zip(self.stamens, self.stamen_chars):
            local = smooth(clamp((raw - 0.10) / 0.90))
            vis = smooth(local / 0.35)
            if s.pistil:
                r_end = lerp(0.03, 0.16, local)
                y_end = lerp(1.20, 1.70, local)
            else:
                r_end = lerp(0.04, 0.70, local) * s.rscale
                y_end = lerp(1.15, 1.50, local) * s.yscale
            p0 = (0.03, 0.05)
            p1 = (r_end * 0.10, y_end * 0.65)
            p2 = (r_end, y_end)
            cphi, sphi = math.cos(s.phi), math.sin(s.phi)
            n = s.n_fil + s.n_anther
            for j in range(n):
                if j < s.n_fil:
                    q = (j + 0.5) / s.n_fil * 0.9
                    col0 = PALE
                else:
                    q = 0.90 + 0.18 * (j - s.n_fil) / max(1, s.n_anther - 1)
                    col0 = ORANGE if not s.pistil else YEL
                    col0 = mix(YEL, col0, 0.5)
                e = assemble(idx)
                if e is None or vis < 0.05:
                    idx += 1
                    continue
                m = 1 - q
                r = m * m * p0[0] + 2 * m * q * p1[0] + q * q * p2[0]
                wy = m * m * p0[1] + 2 * m * q * p1[1] + q * q * p2[1]
                wx, wz = r * cphi, r * sphi
                if e < 1.0:
                    c = self.cloud[idx]
                    wx, wy, wz = (c[0] + (wx - c[0]) * e, c[1] + (wy - c[1]) * e,
                                  c[2] + (wz - c[2]) * e)
                sx, sy_, z2, k = project(wx, wy, wz)
                shade = (0.8 + 0.2 * clamp((z2 + 2) / 4)) * vis
                col = scale_rgb(mix(YEL, col0, e), shade)
                body[idx] = (sx, sy_, chars[j], col, bucket(k), False, None)
                idx += 1

        # ---- floating dust
        dust = [None] * N_DUST
        if t > DUST_T0:
            fade_in = smooth((t - DUST_T0) / 3.0)
            for j in range(N_DUST):
                period = 3.5 + (j * 0.37) % 2.0
                phase = (j * 1.713) % period
                age_t = t - phase
                cyc = int(age_t // period)
                age = age_t - cyc * period
                key = (j, cyc)
                d = self._dust_cache.get(key)
                if d is None:
                    r2 = random.Random(j * 7919 + cyc * 104729)
                    ang = r2.uniform(0, 2 * math.pi)
                    rad = 0.7 * math.sqrt(r2.random())
                    d = (ang, rad, r2.uniform(1.0, 1.5), r2.uniform(0.10, 0.22),
                         r2.uniform(0, 6.28), DUST_CHARS[r2.randrange(len(DUST_CHARS))],
                         r2.random() < fade_in)
                    if len(self._dust_cache) > 4000:
                        self._dust_cache.clear()
                    self._dust_cache[key] = d
                ang, rad, y0, vy, ph, ch, alive = d
                if not alive:
                    continue
                life = clamp(age / period)
                wy = y0 + vy * age
                wx = rad * math.cos(ang) + 0.10 * math.sin(age * 1.1 + ph)
                wz = rad * math.sin(ang) + 0.10 * math.cos(age * 0.9 + ph)
                sx, sy_, z2, k = project(wx, wy, wz)
                f = math.sin(math.pi * life) ** 0.7 * (0.8 + 0.2 * clamp((z2 + 2) / 4))
                col = scale_rgb(mix((200, 150, 25), PALE, 1 - life), f)
                dust[j] = (sx, sy_, ch, col, bucket(k))
        return body, dust


# ---------------------------------------------------------------------- view
def to_hex(c):
    r = int(clamp(c[0], 0, 255)) & 0xF8
    g = int(clamp(c[1], 0, 255)) & 0xF8
    b = int(clamp(c[2], 0, 255)) & 0xF8
    return "#%02x%02x%02x" % (r, g, b)


class App:
    def __init__(self):
        self.scene = Scene()
        self.root = tk.Tk()
        self.root.title("lilie_bloom.py")
        self.root.geometry(f"{W}x{H}")
        self.root.configure(bg=BG)
        self.cv = tk.Canvas(self.root, width=W, height=H, bg=BG, highlightthickness=0)
        self.cv.pack(fill="both", expand=True)
        self.fonts = [(FONT, s, "bold") for s in FONT_SIZES]

        n = self.scene.n_body
        # halos first so they sit underneath the letters
        self.halo_ids = {}
        self.halo_col = {}
        self.body_ids = []
        self.body_col = [None] * n
        self.body_fnt = [-1] * n
        self.dust_ids = []
        self.dust_col = [None] * N_DUST
        self.dust_fnt = [-1] * N_DUST
        self._flags = self._halo_flags()
        for i in range(n):
            if self._flags[i]:
                self.halo_ids[i] = self.cv.create_oval(-50, -50, -40, -40, fill=BG,
                                                       outline="")
                self.halo_col[i] = None
        for i in range(n):
            self.body_ids.append(self.cv.create_text(-50, -50, text=" ", fill=BG,
                                                     font=self.fonts[1]))
        for j in range(N_DUST):
            self.dust_ids.append(self.cv.create_text(-50, -50, text=" ", fill=BG,
                                                     font=self.fonts[1]))
        self.chars_set = [False] * n
        self.t0 = time.time()
        self.paused_at = None
        self.root.bind("<space>", self.toggle_pause)
        self.root.bind("r", self.restart)
        self.root.bind("<Escape>", lambda e: self.root.destroy())
        self.root.bind("q", lambda e: self.root.destroy())
        self.tick()

    def _halo_flags(self):
        flags = [False] * self.scene.n_body
        i = 0
        for p in self.scene.petals:
            for _, cols in p.rows:
                for c in cols:
                    flags[i] = bool(c[3])
                    i += 1
        return flags

    def toggle_pause(self, _=None):
        if self.paused_at is None:
            self.paused_at = time.time()
        else:
            self.t0 += time.time() - self.paused_at
            self.paused_at = None

    def restart(self, _=None):
        self.t0 = time.time()
        self.paused_at = None

    def tick(self):
        start = time.time()
        if self.paused_at is None:
            self.draw(start - self.t0)
        spent = (time.time() - start) * 1000
        self.root.after(max(1, int(1000 / FPS - spent)), self.tick)

    def draw(self, t):
        cv = self.cv
        body, dust = self.scene.frame(t)
        for i, rec in enumerate(body):
            bid = self.body_ids[i]
            hid = self.halo_ids.get(i)
            if rec is None:
                cv.coords(bid, -50, -50)
                if hid:
                    cv.coords(hid, -50, -50, -40, -40)
                continue
            x, y, ch, col, fb, halo, hcol = rec
            cv.coords(bid, x, y)
            if not self.chars_set[i]:
                cv.itemconfigure(bid, text=ch)
                self.chars_set[i] = True
            hx = to_hex(col)
            if hx != self.body_col[i]:
                cv.itemconfigure(bid, fill=hx)
                self.body_col[i] = hx
            if fb != self.body_fnt[i]:
                cv.itemconfigure(bid, font=self.fonts[fb])
                self.body_fnt[i] = fb
            if hid:
                if hcol:
                    cv.coords(hid, x - HALO_R, y - HALO_R, x + HALO_R, y + HALO_R)
                    hh = to_hex(hcol)
                    if hh != self.halo_col[i]:
                        cv.itemconfigure(hid, fill=hh)
                        self.halo_col[i] = hh
                else:
                    cv.coords(hid, -50, -50, -40, -40)
        for j, rec in enumerate(dust):
            did = self.dust_ids[j]
            if rec is None:
                cv.coords(did, -50, -50)
                continue
            x, y, ch, col, fb = rec
            cv.coords(did, x, y)
            cv.itemconfigure(did, text=ch)
            hx = to_hex(col)
            if hx != self.dust_col[j]:
                cv.itemconfigure(did, fill=hx)
                self.dust_col[j] = hx
            if fb != self.dust_fnt[j]:
                cv.itemconfigure(did, font=self.fonts[fb])
                self.dust_fnt[j] = fb


def main():
    if tk is None:
        raise SystemExit("tkinter is not installed (on Linux: sudo apt install python3-tk)")
    App().root.mainloop()


if __name__ == "__main__":
    main()
