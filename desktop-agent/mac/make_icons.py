#!/usr/bin/env python3
"""Make the Mac app's icons from the Palverse robot (brand-src/palverse-logo-transparent.png). Build-time only (needs Pillow + iconutil):
  AppIcon.icns     the app icon: the robot on the navy Palverse tile, macOS icon grid (824 px body in 1024, rounded corners, soft shadow)
  MenuIcon.png/@2x the menu-bar icon: a one-colour robot (template image: macOS colours it for light and dark menu bars)
Run it again only when the logo changes; build_app.sh uses the committed results.
"""
import subprocess, tempfile
from pathlib import Path
from PIL import Image, ImageDraw, ImageFilter

HERE = Path(__file__).resolve().parent
SRC = HERE.parents[1] / 'brand-src' / 'palverse-logo-transparent.png'
NAVY_TOP, NAVY_BOTTOM = (22, 44, 110), (9, 22, 66)


def robot():
    im = Image.open(SRC).convert('RGBA')
    a = im.getchannel('A').point(lambda v: 255 if v > 128 else 0)  # drop the soft fringe and stray specks
    im.putalpha(a)
    return im.crop(a.getbbox())


def app_icon(r):
    S, body, rad = 1024, 824, 185
    off = (S - body) // 2
    out = Image.new('RGBA', (S, S), (0, 0, 0, 0))
    mask = Image.new('L', (S, S), 0); ImageDraw.Draw(mask).rounded_rectangle([off, off, off + body, off + body], rad, fill=255)
    shadow = Image.new('RGBA', (S, S), (0, 0, 0, 0)); shadow.putalpha(mask.point(lambda v: v * 90 // 255))
    out.alpha_composite(shadow.filter(ImageFilter.GaussianBlur(14)), (0, 10))
    grad = Image.new('RGBA', (S, S))
    for y in range(S):
        t = y / S
        grad.paste(tuple(int(NAVY_TOP[i] + (NAVY_BOTTOM[i] - NAVY_TOP[i]) * t) for i in range(3)) + (255,), (0, y, S, y + 1))
    tile = Image.new('RGBA', (S, S), (0, 0, 0, 0)); tile.paste(grad, (0, 0), mask)
    out.alpha_composite(tile)
    w = int(body * 0.74); h = int(r.height * w / r.width)
    if h > body * 0.8: h = int(body * 0.8); w = int(r.width * h / r.height)
    rr = r.resize((w, h), Image.LANCZOS)
    out.alpha_composite(rr, ((S - w) // 2 + int(body * 0.01), off + (body - h) // 2 + int(body * 0.03)))
    return out


def menu_icon(r, px):
    """Template image: opaque where the robot is, holes for the visor (dark), the eyes stay opaque."""
    px_ = r.load(); m = Image.new('L', r.size, 0); mp = m.load()
    for y in range(r.height):
        for x in range(r.width):
            R, G, B, A = px_[x, y]
            if A and not (R < 90 and G < 110 and B < 190 and B > R + 40): mp[x, y] = 255  # navy visor -> transparent
    m = m.filter(ImageFilter.MaxFilter(3))
    h = px; w = round(r.width * h / r.height)
    m = m.resize((w, h), Image.LANCZOS)
    out = Image.new('RGBA', (w, h), (0, 0, 0, 0)); out.putalpha(m)
    return out


def main():
    r = robot()
    big = app_icon(r)
    with tempfile.TemporaryDirectory() as t:
        d = Path(t) / 'AppIcon.iconset'; d.mkdir()
        for s in (16, 32, 128, 256, 512):
            big.resize((s, s), Image.LANCZOS).save(d / f'icon_{s}x{s}.png')
            big.resize((s * 2, s * 2), Image.LANCZOS).save(d / f'icon_{s}x{s}@2x.png')
        subprocess.run(['iconutil', '-c', 'icns', str(d), '-o', str(HERE / 'AppIcon.icns')], check=True)
    big.save(HERE / 'AppIcon-1024.png')
    menu_icon(r, 18).save(HERE / 'MenuIcon.png'); menu_icon(r, 36).save(HERE / 'MenuIcon@2x.png')
    print('AppIcon.icns, AppIcon-1024.png, MenuIcon.png, MenuIcon@2x.png')


if __name__ == '__main__':
    main()
