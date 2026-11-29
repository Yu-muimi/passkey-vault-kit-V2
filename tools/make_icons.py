# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Yu-muimi
# passkey-vault-kit-V2 — https://github.com/Yu-muimi （ライセンスの全文は LICENSE）
"""アプリのアイコンを作る（pkvault2/web/icons/ に書き出す）。絵柄はシンプルな平らな鍵（ティール）。

developed by Yu-muimi (https://github.com/Yu-muimi)

大きく描いてから縮める（なめらかにするため）。Pillow が要る。

    python tools/make_icons.py
"""
import os

from PIL import Image, ImageDraw

S = 2048
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "pkvault2", "web", "icons")
BG = (21, 24, 31)          # 濃紺（画面の --surface と同じ）
TEAL = (25, 195, 189)      # ティール（画面の --accent と同じ）


def key_mask(scale=1.0):
    """鍵の形（白）。輪＋軸＋歯2つ。斜め45度に傾ける"""
    m = Image.new("L", (S, S), 0)
    d = ImageDraw.Draw(m)
    c, u = S / 2, S / 2048 * scale
    # 輪（左）
    rx, ry, r_out, r_in = c - 360 * u, c, 330 * u, 150 * u
    d.ellipse([rx - r_out, ry - r_out, rx + r_out, ry + r_out], fill=255)
    d.ellipse([rx - r_in, ry - r_in, rx + r_in, ry + r_in], fill=0)
    # 軸（右へ）
    t = 110 * u
    d.rounded_rectangle([rx + r_out - 40 * u, ry - t, c + 640 * u, ry + t], radius=t * .5, fill=255)
    # 歯
    d.rounded_rectangle([c + 330 * u, ry + t - 20 * u, c + 450 * u, ry + 300 * u], radius=30 * u, fill=255)
    d.rounded_rectangle([c + 520 * u, ry + t - 20 * u, c + 640 * u, ry + 240 * u], radius=30 * u, fill=255)
    return m.rotate(45, resample=Image.BICUBIC, center=(c, c))


def make(maskable=False):
    """平らな絵：無地の濃紺の上に、無地のティールの鍵（グラデーション・光・影なし）"""
    img = Image.new("RGBA", (S, S), BG + (255,))
    key = Image.new("RGBA", (S, S), TEAL + (255,))
    img.paste(key, (0, 0), key_mask(0.78 if maskable else 1.0))  # マスクされる形（丸など）でも欠けないよう、少し小さく
    if not maskable:  # 角を丸める（マスクされるものはそのまま）
        rm = Image.new("L", (S, S), 0)
        ImageDraw.Draw(rm).rounded_rectangle([0, 0, S - 1, S - 1], radius=int(S * .225), fill=255)
        img.putalpha(rm)
    return img


def main():
    os.makedirs(OUT, exist_ok=True)
    base, mask = make(), make(maskable=True)
    for name, size, src in (("icon-512.png", 512, base), ("icon-192.png", 192, base), ("icon-96.png", 96, base),
                            ("favicon-32.png", 32, base), ("maskable-512.png", 512, mask), ("maskable-192.png", 192, mask)):
        src.resize((size, size), Image.LANCZOS).save(os.path.join(OUT, name), optimize=True)
    # iPhone・iPad のホーム画面用は四角のまま（角は端末が丸める）・透明なし
    mask.convert("RGB").resize((180, 180), Image.LANCZOS).save(os.path.join(OUT, "apple-touch-icon.png"), optimize=True)
    print("ok:", os.path.abspath(OUT))


if __name__ == "__main__":
    main()
