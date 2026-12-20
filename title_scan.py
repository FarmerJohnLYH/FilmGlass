"""Local, bounded opening scan. No frame or OCR cache on disk."""

from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
import os
import math
import re
import subprocess as sp
import threading
import numpy as np

WIDTH, HEIGHT = 384, 216
FPS = 2
LIMIT = 180
CJK = r"[\u3400-\u9fff]"
KANA = r"[ぁ-ヿ]"
NOISE = re.compile(
    r"水印|出品|制作|製作|发布|字幕组|映像会社|映像制作|無断|禁止|警告|著作|严禁|翻译|版权|有料|提供|发行|配信|発行|广告|社区|下载|片头曲|[a-z]{3,}|\d{3,}|[|@#<>_=]",
    re.I,
)


@dataclass(frozen=True)
class Shot:
    score: float
    times: tuple
    high_contrast: bool


@dataclass(frozen=True)
class Reading:
    text: str
    confidence: int
    language: str
    time: float


@dataclass(frozen=True)
class Match:
    original: str
    chinese: str
    times: tuple


def signature(image):
    """Use the central field to suppress borders, corner logos and lower thirds."""
    area = image[22:180, 42:-42].astype(np.int16)
    dark = (area < 43).mean()
    light = (area > 208).mean()
    contrast = np.abs(np.diff(area, axis=1)) > 68
    edges = contrast.mean()
    # A text row has multiple transitions. Skip blank fades and lone borders.
    rows = (contrast.sum(axis=1) >= 4).sum()
    if rows < 5 or edges < 0.002 or edges > 0.25:
        return area, 0, False
    flat = max(dark, light)
    strength = min(edges / 0.014, 1) * min(rows / 32, 1)
    return area, float(strength * (1 + 3 * flat**3)), bool(flat > 0.72)


def rank(frames):
    shots = []
    group = []
    prev = None

    def finish():
        if len(group) < 3:
            return
        # Sample multiple distinct points away from fades and transitions.
        start, end = group[0][0], group[-1][0]
        span = end - start
        times = tuple(round(start + span * x, 2) for x in (0.35, 0.18, 0.66))
        quality = sum(x[1] for x in group) / len(group)
        stable = sum(x[2] for x in group) / len(group)
        score = quality * (1 + min(2, span / 3)) / (1 + stable * 0.4)
        shots.append(Shot(score, times, group[len(group) // 2][3]))

    for i, image in enumerate(frames):
        area, strength, flat = signature(image)
        motion = float(np.abs(area - prev).mean()) if prev is not None else 255
        prev = area
        if (
            not strength
            or motion > 8
            or (
                group
                and (
                    flat != group[-1][3]
                    or abs(strength - group[-1][1]) > 0.35 * group[-1][1]
                    or i / FPS - group[0][0] > 15
                )
            )
        ):
            finish()
            group = []
        if strength:
            group.append((i / FPS, strength, min(8, motion) if group else 0, flat))
    finish()
    return sorted(shots, key=lambda s: -s.score)[:5]


def scan(ffmpeg, path, duration, stop):
    limit = min(LIMIT, duration)
    cmd = [
        ffmpeg,
        "-nostdin",
        "-v",
        "error",
        "-protocol_whitelist",
        "file",
        "-threads",
        "4",
        "-i",
        str(path),
        "-t",
        str(limit),
        "-map",
        "0:V:0",
        "-an",
        "-sn",
        "-vf",
        f"fps={FPS},scale={WIDTH}:{HEIGHT}:flags=area,format=gray",
        "-f",
        "rawvideo",
        "-",
    ]
    with sp.Popen(
        cmd, stdout=sp.PIPE, stderr=sp.DEVNULL, creationflags=sp.CREATE_NO_WINDOW
    ) as proc:

        def frames():
            for _ in range(math.ceil(limit * FPS)):
                if stop.is_set():
                    break
                buf = proc.stdout.read(WIDTH * HEIGHT)
                if len(buf) != WIDTH * HEIGHT:
                    break
                yield np.frombuffer(buf, dtype=np.uint8).reshape(HEIGHT, WIDTH)

        timer = threading.Timer(60, proc.kill)
        timer.daemon = True
        timer.start()
        try:
            return rank(frames())
        finally:
            timer.cancel()
            if proc.poll() is None:
                proc.kill()


def full_frame(run, p, t):
    data = run(
        "ffmpeg",
        "-v",
        "error",
        "-protocol_whitelist",
        "file",
        "-threads",
        "4",
        "-ss",
        str(t),
        "-i",
        str(p),
        "-map",
        "0:V:0",
        "-frames:v",
        "1",
        "-an",
        "-sn",
        "-vf",
        "scale=w='min(iw,2560)':h='min(ih,1600)':force_original_aspect_ratio=decrease",
        "-pix_fmt",
        "gray",
        "-f",
        "image2pipe",
        "-c:v",
        "pgm",
        "-",
    )
    if not data.startswith(b"P5\n"):
        return
    _, wh, depth, buf = data.split(b"\n", 3)
    w, h = map(int, wh.split())
    if depth == b"255" and len(buf) == w * h:
        return np.frombuffer(buf, dtype=np.uint8).reshape(h, w)


def spans(mask, gap):
    active = np.flatnonzero(mask)
    for segment in np.split(active, np.where(np.diff(active) > gap)[0] + 1):
        if len(segment) > 2:
            yield int(segment[0]), int(segment[-1]) + 1


def regions(img):
    """Segment contrasting rows and columns in reading order, using relative sizes."""
    h, w = img.shape
    if min(w, h) < 180:
        return
    if np.median(img[::8, ::8]) > 130:
        img = 255 - img
    ink = img > 58
    margin = w // 6
    left, right = w // 4, w * 3 // 4
    upper = int(0.79 * h)
    # Dominant vertical line, without narrow secondary credits or corner logos.
    core = ink[h // 9 : upper, left:right]
    columns = []
    for a, b in spans(core.sum(0) > max(3, h // 95), max(2, w // 540)):
        a += left
        b += left
        pixels = ink[h // 10 : int(0.81 * h), a:b]
        y = np.flatnonzero(pixels.sum(1) > 1)
        if not len(y):
            continue
        tall = y[-1] - y[0] + 1
        if (
            tall > max(0.18 * h, (b - a) * 3)
            and b - a > h / 70
            and len(y) > 0.32 * tall
        ):
            columns.append((b - a, a, b))
    if columns:
        _, a, b = max(columns)
        pad = max(1, w // 600)
        yield "jpn_vert", img[h // 10 : int(0.806 * h), a - pad : b + pad]
    # Wide lines can be horizontal originals or title translations.
    bands = []
    for a, b in spans(
        ink[:, margin:-margin].sum(1) > max(4, w // 450), max(2, h // 250)
    ):
        hh = b - a
        if not 0.022 * h < hh < 0.21 * h or a < 0.08 * h or b > 0.97 * h:
            continue
        if columns and a < 0.72 * h:
            continue
        blocks = list(spans(ink[a:b].sum(0) > 1, hh))
        if not blocks:
            continue
        x0, x1 = max(blocks, key=lambda r: r[1] - r[0])
        if x1 - x0 < 3 * hh or abs((x0 + x1) / 2 - w / 2) > 0.2 * w:
            continue
        if ink[a:b, x0:x1].mean() > 0.60:
            continue
        bands.append((a, b, x0, x1))
    if columns:
        bands = bands[:1]
    else:
        bands = sorted(bands, key=lambda r: r[0] - r[1])[:2]
    for a, b, x0, x1 in bands:
        pad = max(1, (b - a) // 20)
        line = img[a - pad : b + pad, max(0, x0 - hh) : min(w, x1 + hh)]
        yield "chi_sim", line
        if not columns:
            yield "jpn", line


def clean_title(text):
    s = re.sub(r"\s+", "", text).strip(
        '《》〈〉「」『』[]【】()（）"“”·、。,.，:：!！…-—|'
    )
    if not 4 <= len(s) <= 65 or NOISE.search(s):
        return ""
    if len(re.findall(CJK + "|" + KANA, s)) < max(4, 0.75 * len(s)):
        return ""
    return s


class Reader:
    def __init__(self, directory):
        self.folder = Path(directory)
        self.apis = {}

    def engine(self, lang):
        import tesserocr

        if lang not in self.apis:
            # On Windows the native library opens narrow paths in the active code page.
            directory = str(self.folder)
            if os.name == "nt":
                try:
                    native = directory.encode("mbcs", errors="strict")
                    if native.decode("mbcs") == directory:
                        directory = native
                except UnicodeError:
                    pass
            self.apis[lang] = tesserocr.PyTessBaseAPI(path=directory, lang=lang, oem=1)
        return self.apis[lang]

    def close(self):
        for api in self.apis.values():
            api.End()
        self.apis.clear()

    def read(self, im, t):
        for lang, area in regions(im):
            api = self.engine(lang)
            if lang == "jpn_vert":
                area = np.minimum(area.astype(np.int16) * 3, 255).astype(np.uint8)
            img = np.ascontiguousarray(np.pad(255 - area, 12, constant_values=255))
            h, w = img.shape
            api.SetPageSegMode(5 if lang == "jpn_vert" else 7)
            api.SetImageBytes(img.tobytes(), w, h, 1, w)
            text = clean_title(api.GetUTF8Text())
            conf = api.MeanTextConf()
            api.Clear()
            if not text:
                continue
            if lang == "chi_sim" and (
                re.search(KANA, text) or len(re.findall(CJK, text)) < 4
            ):
                continue
            if lang != "chi_sim" and not re.search(KANA, text):
                continue
            yield Reading(text, conf, lang, t)


def consensus(readings):
    # Count independent frames, never two preprocessing passes on the same image.
    groups = defaultdict(dict)
    for item in readings:
        if item.confidence >= 76:
            groups[item.language, item.text][item.time] = item.confidence
    stable = [
        (lang, s, values) for (lang, s), values in groups.items() if len(values) >= 2
    ]
    stable.sort(key=lambda x: (len(x[2]), sum(x[2].values()) / len(x[2])), reverse=True)
    for lang, original, values in stable:
        if lang == "chi_sim":
            continue
        for code, chinese, other in stable:
            both = sorted(set(values) & set(other))
            if (
                code == "chi_sim"
                and len(both) >= 2
                and original != chinese
                and (lang == "jpn_vert" or len(set(original) & set(chinese)) >= 2)
            ):
                return Match(original, chinese, tuple(both))
        return Match(original, "", tuple(sorted(values)))


def recognize(shots, reader, run, p, stop):
    fallback = None
    for shot in shots[:3]:
        if not shot.high_contrast and shot.score < 1.4:
            continue
        evidence = []
        for t in shot.times:
            if stop.is_set():
                return
            im = full_frame(run, p, t)
            if im is None:
                continue
            evidence.extend(reader.read(im, t))
            result = consensus(evidence)
            if result and result.chinese:
                return result
        if not fallback:
            fallback = consensus(evidence)
    return fallback
