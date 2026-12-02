# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Yu-muimi
# passkey-vault-kit-V2 — https://github.com/Yu-muimi （ライセンスの全文は LICENSE）
"""README の「使い方の流れ」の図を作る：docs/images の実際の画面を矢印でつないだ画像（日本語版と英語版）

developed by Yu-muimi (https://github.com/Yu-muimi)

    python tools/make_flow_images.py

画面の写真（docs/images/*.png、375x812）を撮り直したら、これを流し直す。Pillow と日本語の字体が要る
（Windows の BIZ UDゴシック・Yu Gothic・メイリオ、macOS のヒラギノ、Linux の Noto Sans CJK のどれか。
見つからないときは環境変数 FLOW_FONT・FLOW_FONT_BOLD に字体のファイルを入れる。英語版は Segoe UI などの英語の字体を先に使う）。
"""
import os

from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
IMG = os.path.join(HERE, "..", "docs", "images")

BG = (15, 17, 22)          # 図の背景（画面の --bg-2）
CARD = (21, 24, 31)        # 画面の枠の外の帯
LINE = (44, 49, 61)
TEXT = (238, 240, 244)
SUB = (139, 145, 157)
TEAL = (25, 195, 189)

SHOT_W, SHOT_H = 300, 650  # 図の中の画面の大きさ（375x812 を縮める）
GAP = 190                  # 画面と画面のあいだ（矢印と説明を置く）
PAD = 48

FONTS_REG = [os.environ.get("FLOW_FONT", ""), "C:/Windows/Fonts/BIZ-UDGothicR.ttc", "C:/Windows/Fonts/YuGothM.ttc",
             "C:/Windows/Fonts/meiryo.ttc", "/System/Library/Fonts/ヒラギノ角ゴシック W4.ttc",
             "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"]
FONTS_BOLD = [os.environ.get("FLOW_FONT_BOLD", ""), "C:/Windows/Fonts/BIZ-UDGothicB.ttc", "C:/Windows/Fonts/YuGothB.ttc",
              "C:/Windows/Fonts/meiryob.ttc", "/System/Library/Fonts/ヒラギノ角ゴシック W6.ttc",
              "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc"]


FONTS_EN_REG = [os.environ.get("FLOW_FONT_EN", ""), "C:/Windows/Fonts/segoeui.ttf", "/System/Library/Fonts/Helvetica.ttc",
                "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"] + FONTS_REG
FONTS_EN_BOLD = [os.environ.get("FLOW_FONT_EN_BOLD", ""), "C:/Windows/Fonts/seguisb.ttf", "/System/Library/Fonts/Helvetica.ttc",
                 "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"] + FONTS_BOLD


def font(paths, size):
    for p in paths:
        if p and os.path.exists(p):
            return ImageFont.truetype(p, size)
    raise SystemExit("日本語の字体が見つかりません。FLOW_FONT・FLOW_FONT_BOLD に字体のファイルを入れてください")


# 流れ：(画面のファイル, 画面の下の名前) と、矢印の上の説明（画面の数 - 1 個）
FLOWS = {
    "start": {
        "ja": ("はじめての設定（最初の管理者）", [("setup.png", "1. 初期設定コードと\nユーザー名を入れる"), ("recovery-code-admin.png", "2. ユーザーIDと\n復旧コードを控える"), ("signed-in.png", "3. ログイン完了\n（管理者のメニュー）")],
               ["パスキーを作る", "最後の4文字で\n確かめる"]),
        "en": ("First-time setup (the first admin)", [("setup.png", "1. Enter the setup code\nand a user name"), ("recovery-code-admin.png", "2. Write down the user ID\nand recovery code"), ("signed-in.png", "3. Signed in\n(admin menu)")],
               ["Create a passkey", "Confirm the last\nfour characters"]),
    },
    "signup": {
        "ja": ("新規登録（一般のアカウント）", [("signin.png", "1. ログイン画面"), ("register.png", "2. ユーザー名を決める"), ("recovery-code.png", "3. ユーザーIDと\n復旧コードを控える"), ("signed-in-member.png", "4. ログイン完了")],
               ["「新規登録」", "パスキーを作る", "確かめる"]),
        "en": ("Sign-up (a regular account)", [("signin.png", "1. Sign-in page"), ("register.png", "2. Choose a user name"), ("recovery-code.png", "3. Write down the user ID\nand recovery code"), ("signed-in-member.png", "4. Signed in")],
               ["\"Sign up\"", "Create a passkey", "Confirm"]),
    },
    "recover": {
        "ja": ("パスキーをすべてなくしたとき（復旧）", [("recover.png", "1. ユーザーIDと\n復旧コードを入れる"), ("recover-new-passkey.png", "2. 15分だけの復旧モード"), ("recovery-code-new.png", "3. 新しい復旧コードを控える\n（前のコードは使えない）"), ("signed-in-member.png", "4. ログイン完了\n（ほかの端末はログアウト）")],
                ["確かめる\n（作業証明つき）", "新しい\nパスキーを作る", "確かめる"]),
        "en": ("Lost every passkey (recovery)", [("recover.png", "1. Enter the user ID\nand recovery code"), ("recover-new-passkey.png", "2. 15-minute recovery mode"), ("recovery-code-new.png", "3. Write down the new code\n(the old one stops working)"), ("signed-in-member.png", "4. Signed in\n(other devices signed out)")],
                ["Verify\n(with proof of work)", "Create a\nnew passkey", "Confirm"]),
    },
}


def rounded(im, radius):
    mask = Image.new("L", im.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, im.size[0] - 1, im.size[1] - 1], radius=radius, fill=255)
    out = Image.new("RGB", im.size, BG)
    out.paste(im, (0, 0), mask)
    return out, mask


def text_center(draw, x, y, s, f, fill, spacing=6):
    w = max(draw.textlength(line, font=f) for line in s.split("\n"))
    draw.multiline_text((x - w / 2, y), s, font=f, fill=fill, align="center", spacing=spacing)


def arrow(draw, x0, x1, y):
    draw.line([(x0, y), (x1 - 14, y)], fill=TEAL, width=5)
    draw.polygon([(x1, y), (x1 - 20, y - 12), (x1 - 20, y + 12)], fill=TEAL)


def make(name, lang):
    title, shots, labels = FLOWS[name][lang]
    reg, bold = (FONTS_EN_REG, FONTS_EN_BOLD) if lang == "en" else (FONTS_REG, FONTS_BOLD)
    f_title, f_cap, f_arrow = font(bold, 34), font(bold, 22), font(reg, 19)
    n = len(shots)
    width = PAD * 2 + n * SHOT_W + (n - 1) * GAP
    top = PAD + 70
    height = top + SHOT_H + 110 + PAD
    im = Image.new("RGB", (width, height), BG)
    d = ImageDraw.Draw(im)
    d.ellipse([PAD, PAD + 10, PAD + 18, PAD + 28], fill=TEAL)
    d.text((PAD + 32, PAD), title, font=f_title, fill=TEXT)
    for i, (file, caption) in enumerate(shots):
        x = PAD + i * (SHOT_W + GAP)
        shot = Image.open(os.path.join(IMG, file)).convert("RGB").resize((SHOT_W, SHOT_H), Image.LANCZOS)
        shot, mask = rounded(shot, 24)
        im.paste(shot, (x, top), mask)
        d.rounded_rectangle([x, top, x + SHOT_W - 1, top + SHOT_H - 1], radius=24, outline=LINE, width=2)
        text_center(d, x + SHOT_W / 2, top + SHOT_H + 22, caption, f_cap, TEXT)
        if i < n - 1:
            ax0, ax1, ay = x + SHOT_W + 16, x + SHOT_W + GAP - 16, top + SHOT_H / 2
            arrow(d, ax0, ax1, ay)
            lab = labels[i]
            lines = lab.count("\n") + 1
            text_center(d, (ax0 + ax1) / 2, ay - 26 - lines * 26, lab, f_arrow, SUB)
    out = os.path.join(IMG, f"flow-{name}-{lang}.png")
    im.save(out, optimize=True)
    return out, im.size


def main():
    for name in FLOWS:
        for lang in ("ja", "en"):
            out, size = make(name, lang)
            print("ok:", os.path.basename(out), size)


if __name__ == "__main__":
    main()
