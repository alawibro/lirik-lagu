#!/usr/bin/env python3
"""
lirik_1menit_hp.py
Visualisasi lirik berdurasi 60 detik untuk layar HP berdiri (1080x1920).

Gaya: latar hitam, hati berlapis yang berdenyut mengikuti tempo,
percikan kembang api warna-warni, dan lirik rata kiri dengan baris aktif
yang terang dan baris sebelumnya yang redup.

Kontrol:
  SPACE       jeda / lanjut
  R           ulang dari 00:00
  LEFT/RIGHT  geser OFFSET -0.2 s / +0.2 s (langsung saat preview)
  H           tampilkan / sembunyikan HUD (matikan sebelum merekam)
  ESC         keluar

Jalankan:  python3 -I lirik_1menit_hp.py
Audio:     letakkan lagu.mp3 / lagu.ogg / lagu.wav di folder yang sama.
           Tanpa file audio, timer tetap berjalan (silent) untuk uji tampilan.
"""

import bisect
import math
import os
import random
import sys

import pygame

# ---------------------------------------------------------------------------
# 1. Kalibrasi waktu, audio & tempo
# ---------------------------------------------------------------------------
START_TIME = 60.0           # 60.0s = menit 01:00 (awal hook "Owh adek sayang...")
DURATION = 60.0             # klip berakhir di START_TIME + DURATION (video = 60 dtk)
OFFSET = 0.0                # geser waktu lirik (detik); + = lirik lebih awal
SPEED_FACTOR = 1.0          # pengali timeline lirik (1.0 = normal)
BPM = 130.0                 # tempo lagu (perkiraan ~130-131 BPM dari audio referensi)
RANDOM_SEED = 2026          # seed kembang api, supaya hasil render bisa diulang

AUDIO_CANDIDATES = ["lagu.mp3", "lagu.ogg", "lagu.wav"]

# ---------------------------------------------------------------------------
# 2. Resolusi, gaya & area aman HP
# ---------------------------------------------------------------------------
WIDTH, HEIGHT = 1080, 1920  # HP berdiri 9:16
# WIDTH, HEIGHT = 720, 1280 # opsi cepat untuk preview
FPS = 60
BG_COLOR = (0, 0, 0)
PREVIEW_SCALE = 0.5         # tampilan jendela; 1.0 untuk ukuran penuh

S = WIDTH / 1080.0          # faktor skala terhadap desain 1080 px

SAFE_TOP = int(HEIGHT * 0.12)     # hindari status bar / overlay atas
SAFE_BOTTOM = int(HEIGHT * 0.14)  # hindari kolom balasan / caption bawah
SAFE_SIDE = int(WIDTH * 0.08)

FONT_NAMES = "arialblack,arial,helvetica,dejavusans"
LYRIC_SIZE = int(96 * S)     # baris aktif
PREV_SIZE = int(60 * S)      # baris sebelumnya
HUD_SIZE = int(30 * S)
LYRIC_X = SAFE_SIDE
LYRIC_Y = int(HEIGHT * 0.56) # garis dasar baris aktif
LYRIC_MAX_W = int(WIDTH * 0.62)
LINE_GAP = int(24 * S)       # jarak antara baris sebelumnya dan aktif
SLIDE_PX = int(40 * S)       # jarak geser saat baris berganti
SLIDE_TIME = 0.25            # detik animasi pergantian baris

HEART_CX = int(WIDTH * 0.64)
HEART_CY = int(HEIGHT * 0.34)
HEART_SCALE = 19.0 * S       # ~30% lebar layar
HEART_LAYERS = 6
HEART_LINE_W = max(2, int(2 * S))

PALETTE = [
    (255, 255, 255),
    (120, 190, 255),   # biru muda
    (255, 230, 140),   # kuning hangat
    (255, 120, 170),   # pink
]
TEXT_ACTIVE = (255, 255, 255)
TEXT_PREV = (150, 150, 150)

GRAVITY = 260.0 * S
MAX_SPARKS = 350             # batas partikel agar FPS stabil

# ---------------------------------------------------------------------------
# 3. Segmen 60 detik: intensitas efek per bagian
#    (mulai, selesai, nama, kembang api per detik, amplitudo denyut, kecepatan percikan)
# ---------------------------------------------------------------------------
SEGMENTS = [
    (0.0, 10.0, "pembuka", 0.6, 0.02, 0.8),   # 00:00 - 00:10
    (10.0, 25.0, "verse", 1.5, 0.04, 1.0),    # 00:10 - 00:25
    (25.0, 45.0, "hook", 3.0, 0.07, 1.1),     # 00:25 - 00:45
    (45.0, 55.0, "drop", 6.0, 0.10, 1.3),     # 00:45 - 00:55
    (55.0, 60.0, "outro", 0.8, 0.02, 0.8),    # 00:55 - 01:00
]

# ---------------------------------------------------------------------------
# 4. Lirik 60 detik: (detik dari awal klip, teks)
#    Tiap baris pendek (2-4 kata) agar cepat terbaca di layar HP.
#    Urutan waktu harus naik dan berada di rentang 0.0 sampai < 60.0.
# ---------------------------------------------------------------------------
LYRICS_60S = [
    # 00:00-00:10  Pembuka & pemanasan
    (0.0, "Owh adek sayang"),
    (2.2, "adik pinggang goyang"),
    (4.6, "Teken ke kata"),
    (7.2, "ingat tak bayang-bayang"),

    # 00:10-00:25  Verse / goyang awal
    (10.0, "Jangan pakai malu"),
    (12.6, "keluar jurus"),
    (15.2, "Turun naik oleng terus"),
    (18.2, "biar adek goyang mulus"),
    (21.2, "Owh adek sayang"),

    # 00:25-00:45  Hook / bagian utama
    (25.0, "Adik pinggang goyang"),
    (27.8, "Ingat tak bayang-bayang"),
    (30.6, "Jangan pakai malu"),
    (33.4, "Keluar jurus"),
    (36.2, "Turun naik oleng terus"),
    (39.2, "Biar adek goyang mulus"),
    (42.0, "Goyang terus sayang"),

    # 00:45-00:55  Drop / klimaks remix
    (45.0, "Turun naik oleng terus"),
    (47.2, "Biar goyang mulus"),
    (49.4, "Party party party"),
    (51.6, "Goyang terus"),
    (53.5, "Tangkis dang"),

    # 00:55-01:00  Outro
    (55.2, "Goyang mulus"),
    (57.6, "Sampai jumpa"),
]

LYRIC_TIMES = [t for t, _ in LYRICS_60S]



LYRICS_FILE = "lirik.txt"


def parse_time(s):
    s = s.strip()
    if ":" in s:
        m, sec = s.split(":", 1)
        return int(m) * 60 + float(sec)
    return float(s)


def load_lyrics_file(path=LYRICS_FILE):
    """Ganti LYRICS_60S dengan isi file teks jika file itu ada."""
    if not os.path.exists(path):
        return False
    items = []
    with open(path, encoding="utf-8") as f:
        for line_no, raw in enumerate(f, 1):
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            if "|" not in line:
                sys.exit(f"{path} baris {line_no}: format harus 'mm:ss.s | teks'")
            t_str, text = line.split("|", 1)
            try:
                items.append((parse_time(t_str), text.strip()))
            except ValueError:
                sys.exit(f"{path} baris {line_no}: waktu tidak valid '{t_str.strip()}'")
    LYRICS_60S[:] = items
    LYRIC_TIMES[:] = [t for t, _ in items]
    print(f"[lirik] memuat {len(items)} baris dari {path}")
    return True


def validate_lyrics():
    """Pastikan waktu lirik naik dan berada di rentang 0 sampai < 60 detik."""
    for i, (t, _) in enumerate(LYRICS_60S):
        if not (0.0 <= t < 60.0):
            sys.exit(f"Lirik #{i} punya waktu di luar 0-60 detik: {t}")
        if i and t <= LYRICS_60S[i - 1][0]:
            sys.exit(f"Waktu lirik harus naik: #{i} ({t}) <= #{i - 1}")


def segment_at(t):
    """Kembalikan tuple segmen yang memuat waktu t (detik klip)."""
    for seg in SEGMENTS:
        if seg[0] <= t < seg[1]:
            return seg
    return SEGMENTS[-1]


def ease_out_cubic(x):
    x = max(0.0, min(1.0, x))
    return 1.0 - (1.0 - x) ** 3


# ---------------------------------------------------------------------------
# 5. Geometri hati & kembang api
# ---------------------------------------------------------------------------
def heart_points(cx, cy, scale, n=220):
    """Kurva hati parametrik (sumbu y ke atas, dikonversi ke layar)."""
    pts = []
    for i in range(n):
        a = 2.0 * math.pi * i / n
        x = 16.0 * math.sin(a) ** 3
        y = 13.0 * math.cos(a) - 5.0 * math.cos(2 * a) - 2.0 * math.cos(3 * a) - math.cos(4 * a)
        pts.append((cx + x * scale, cy - y * scale))
    return pts


class Spark:
    __slots__ = ("x", "y", "vx", "vy", "life", "max_life", "color", "size")

    def __init__(self, x, y, vx, vy, life, color, size):
        self.x, self.y = x, y
        self.vx, self.vy = vx, vy
        self.life = life
        self.max_life = life
        self.color = color
        self.size = size

    def update(self, dt):
        self.vy += GRAVITY * dt
        self.vx *= 0.985
        self.x += self.vx * dt
        self.y += self.vy * dt
        self.life -= dt
        return self.life > 0


def load_font(size, bold=True):
    # SysFont mencoba nama-nama tadi; kalau tidak ada, pygame memakai font bawaan.
    return pygame.font.SysFont(FONT_NAMES, size, bold=bold)


def wrap_text(text, font, max_w):
    words = text.split()
    lines, cur = [], ""
    for w in words:
        cand = f"{cur} {w}".strip()
        if not cur or font.size(cand)[0] <= max_w:
            cur = cand
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines or [""]


def blit_block(surface, lines, font, x, top, color, alpha):
    """Gambar blok baris teks rata kiri, kembalikan tinggi total."""
    y = top
    line_h = font.get_linesize()
    for line in lines:
        img = font.render(line, True, color)
        img.set_alpha(alpha)
        surface.blit(img, (x, y))
        y += line_h
    return y - top




class LirikVisual:
    def __init__(self, seed=RANDOM_SEED):
        self.seed = seed
        self.font_active = load_font(LYRIC_SIZE)
        self.font_prev = load_font(PREV_SIZE)
        self.font_hud = load_font(HUD_SIZE, bold=False)
        self.overlay = pygame.Surface((WIDTH, HEIGHT))
        self.overlay.fill(BG_COLOR)
        self.reset()

    def reset(self):
        self.rng = random.Random(self.seed)
        self.t = 0.0                # detik dari awal klip
        self.sparks = []
        self.spawn_acc = 0.0
        self.line_idx = -1
        self.line_changed_at = -1.0
        self.done = False
        self.paused = False
        self.hud = True


   
    def lyric_time(self):
        return (self.t + OFFSET) * SPEED_FACTOR

    def current_line_index(self):
        return bisect.bisect_right(LYRIC_TIMES, self.lyric_time()) - 1

    def update(self, dt):
        if self.done:
            return
        self.t += dt
        if self.t >= DURATION:
            self.t = DURATION
            self.done = True
            return

        idx = self.current_line_index()
        if idx != self.line_idx:
            self.line_idx = idx
            self.line_changed_at = self.t

        
        seg = segment_at(self.t)
        self.spawn_acc += seg[3] * dt
        while self.spawn_acc >= 1.0:
            self.spawn_acc -= 1.0
            if len(self.sparks) < MAX_SPARKS:
                self._burst(seg)

        self.sparks = [s for s in self.sparks if s.update(dt)]

    def _burst(self, seg):
        rng = self.rng
        x = rng.uniform(SAFE_SIDE, WIDTH - SAFE_SIDE)
        y = rng.uniform(SAFE_TOP, HEIGHT * 0.45)
        color = rng.choice(PALETTE)
        count = 28 if seg[2] != "drop" else 36
        speed_k = seg[5]
        for _ in range(count):
            if len(self.sparks) >= MAX_SPARKS:
                break
            ang = rng.uniform(0, 2 * math.pi)
            spd = rng.uniform(120, 420) * S * speed_k
            self.sparks.append(Spark(
                x, y,
                math.cos(ang) * spd, math.sin(ang) * spd,
                rng.uniform(0.7, 1.3),
                color,
                max(2, int(round(rng.uniform(2, 4) * S))),
            ))

    def global_fade(self):
        """Fade-in 0,5 dtk di awal dan fade-out 5 dtk menjelang 60 dtk."""
        fade_in = min(1.0, self.t / 0.5)
        fade_out = 1.0 if self.t < 55.0 else max(0.0, (60.0 - self.t) / 5.0)
        return min(fade_in, fade_out)

    # --- gambar -------------------------------------------------------------
    def draw(self, surf):
        surf.fill(BG_COLOR)
        seg = segment_at(min(self.t, 59.999))
        self._draw_heart(surf, seg)
        self._draw_sparks(surf)
        self._draw_lyrics(surf)
        if self.hud:
            self._draw_hud(surf)

        fade = self.global_fade()
        if fade < 1.0:
            self.overlay.set_alpha(int((1.0 - fade) * 255))
            surf.blit(self.overlay, (0, 0))

    def _draw_heart(self, surf, seg):
        beat_phase = (self.t * BPM / 60.0) % 1.0
        pulse = 1.0 + seg[4] * (1.0 - beat_phase) ** 3   # denyut tiap ketukan
        base = HEART_SCALE * pulse
        for k in range(HEART_LAYERS):
            s = base * (1.0 - k * 0.13)
            # sedikit goyangan halus supaya garis terasa hidup
            wobble = 1.5 * S * math.sin(self.t * 2.0 + k)
            b = max(90, 255 - k * 28)
            col = (b, b, b)
            pts = heart_points(HEART_CX + wobble, HEART_CY, s)
            pygame.draw.lines(surf, col, True, pts, HEART_LINE_W)
            if k < 2:  # garis ganda pada dua lapis luar
                pts2 = heart_points(HEART_CX + wobble, HEART_CY, s * 0.985)
                pygame.draw.lines(surf, col, True, pts2, 1)

    def _draw_sparks(self, surf):
        for sp in self.sparks:
            a = max(0.0, min(1.0, sp.life / (sp.max_life * 0.6)))
            c = (int(sp.color[0] * a), int(sp.color[1] * a), int(sp.color[2] * a))
            r = max(1, int(sp.size * (0.5 + 0.5 * a)))
            pygame.draw.circle(surf, c, (int(sp.x), int(sp.y)), r)

    def _draw_lyrics(self, surf):
        idx = self.line_idx
        if idx < 0 or not LYRICS_60S[idx][1].strip():
            return
        anim = ease_out_cubic((self.t - self.line_changed_at) / SLIDE_TIME)

        # Baris aktif: masuk dari bawah dan menjadi terang
        active_lines = wrap_text(LYRICS_60S[idx][1], self.font_active, LYRIC_MAX_W)
        active_y = LYRIC_Y + (1.0 - anim) * SLIDE_PX
        blit_block(surf, active_lines, self.font_active, LYRIC_X, active_y,
                   TEXT_ACTIVE, int(255 * anim))

        # Baris sebelumnya: naik dan meredup, tidak menumpuk
        if idx >= 1:
            prev_lines = wrap_text(LYRICS_60S[idx - 1][1], self.font_prev, LYRIC_MAX_W)
            prev_h = len(prev_lines) * self.font_prev.get_linesize()
            prev_bottom = LYRIC_Y - LINE_GAP - (1.0 - anim) * SLIDE_PX
            prev_top = prev_bottom - prev_h
            blit_block(surf, prev_lines, self.font_prev, LYRIC_X, prev_top,
                       TEXT_PREV, int(120 + 60 * anim))

    def _draw_hud(self, surf):
        seg = segment_at(min(self.t, 59.999))
        lines = [
            f"t={self.t:05.2f}s  seg={seg[2]}  OFFSET={OFFSET:+.2f}s",
            "SPACE jeda | R ulang | <- -> offset | H hud | ESC keluar",
        ]
        y = SAFE_TOP // 2
        for line in lines:
            img = self.font_hud.render(line, True, (200, 200, 200))
            surf.blit(img, (SAFE_SIDE, y))
            y += self.font_hud.get_linesize()


# ---------------------------------------------------------------------------
# 7. Audio
# ---------------------------------------------------------------------------
def init_audio():
    try:
        pygame.mixer.init()
    except pygame.error as e:
        print(f"[audio] mixer tidak tersedia: {e}")
        return False
    for path in AUDIO_CANDIDATES:
        if os.path.exists(path):
            try:
                pygame.mixer.music.load(path)
                print(f"[audio] memuat {path}")
                return True
            except pygame.error as e:
                print(f"[audio] gagal memuat {path}: {e}")
    print("[audio] file lagu tidak ditemukan; berjalan tanpa suara.")
    return False


def play_audio(from_sec):
    try:
        pygame.mixer.music.play(start=from_sec)
    except Exception as e:  # format tertentu tidak mendukung start=
        print(f"[audio] start={from_sec}s tidak didukung ({e}).")
        print("        Potong dulu: ffmpeg -ss <START> -t 60 -i lagu.mp3 lagu_clip.mp3")
        pygame.mixer.music.play()


# ---------------------------------------------------------------------------
# 8. Loop utama
# ---------------------------------------------------------------------------
def main():
    global OFFSET
    load_lyrics_file()
    validate_lyrics()
    pygame.init()
    has_audio = init_audio()

    window_size = (int(WIDTH * PREVIEW_SCALE), int(HEIGHT * PREVIEW_SCALE))
    screen = pygame.display.set_mode(window_size)
    pygame.display.set_caption("Lirik 1 menit - HP")
    canvas = pygame.Surface((WIDTH, HEIGHT))
    clock = pygame.time.Clock()

    vis = LirikVisual()

    def start_audio():
        if has_audio:
            play_audio(START_TIME)

    start_audio()
    running = True
    while running:
        dt = clock.tick(FPS) / 1000.0
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                running = False
            elif event.type == pygame.KEYDOWN:
                if event.key == pygame.K_ESCAPE:
                    running = False
                elif event.key == pygame.K_SPACE and not vis.done:
                    vis.paused = not vis.paused
                    if has_audio:
                        (pygame.mixer.music.pause if vis.paused else pygame.mixer.music.unpause)()
                elif event.key == pygame.K_r:
                    vis.reset()
                    start_audio()
                elif event.key == pygame.K_LEFT:
                    OFFSET -= 0.2
                elif event.key == pygame.K_RIGHT:
                    OFFSET += 0.2
                elif event.key == pygame.K_h:
                    vis.hud = not vis.hud

        if not vis.paused and not vis.done:
            vis.update(min(dt, 0.05))  # batasi lompatan saat frame tersendat
            if vis.done and has_audio:
                pygame.mixer.music.stop()
                print("Klip 60 detik selesai.")

        vis.draw(canvas)
        if PREVIEW_SCALE == 1.0:
            screen.blit(canvas, (0, 0))
        else:
            pygame.transform.smoothscale(canvas, window_size, screen)
        pygame.display.flip()

    print(f"OFFSET akhir = {OFFSET:+.2f} s  (masukkan ke variabel OFFSET di atas)")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        # Ctrl+C di terminal: keluar dengan rapi tanpa traceback
        print("\nDihentikan dengan Ctrl+C.")
    finally:
        pygame.quit()