from __future__ import annotations
import hashlib, math, random
from PIL import Image, ImageDraw, ImageFont
from cineai.config import settings

def _font(size: int, bold: bool = False):
    paths = [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/liberation2/LiberationSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/liberation2/LiberationSans-Regular.ttf"
    ]
    for path in paths:
        try: return ImageFont.truetype(path, size)
        except OSError: pass
    return ImageFont.load_default()

def _palette(seed: str):
    digest = hashlib.sha256(seed.encode("utf-8")).digest()
    return tuple(38 + (v % 125) for v in digest[:3])

def _wrap(draw, text, font, max_width):
    words, lines, line = str(text).split(), [], ""
    for word in words:
        candidate = f"{line} {word}".strip()
        if draw.textbbox((0,0), candidate, font=font)[2] <= max_width:
            line = candidate
        else:
            if line: lines.append(line)
            line = word
    if line: lines.append(line)
    return lines[:3]

def create_scene_art(scene: dict, style: str, index: int, width: int | None = None, height: int | None = None) -> Image.Image:
    w, h = width or settings.render_width, height or settings.render_height
    seed = f"{scene.get('visual_prompt','')}-{style}-{index}"
    base = _palette(seed)
    image = Image.new("RGB", (w,h))
    px = image.load()
    for y in range(h):
        t = y / max(1,h-1)
        row = tuple(int((c*0.42)*(1-t) + min(255,c+55)*t) for c in base)
        for x in range(w): px[x,y] = row
    d = ImageDraw.Draw(image, "RGBA")
    # Atmospheric sky, sun/moon and distant layered terrain.
    d.ellipse((int(w*.74),int(h*.12),int(w*.86),int(h*.34)), fill=(255,224,166,225))
    d.polygon([(0,int(h*.69)),(int(w*.16),int(h*.43)),(int(w*.31),int(h*.68)),
               (int(w*.51),int(h*.40)),(int(w*.72),int(h*.69)),(int(w*.88),int(h*.48)),
               (w,int(h*.67)),(w,h),(0,h)], fill=(25,36,59,220))
    d.polygon([(0,int(h*.80)),(int(w*.23),int(h*.61)),(int(w*.43),int(h*.82)),
               (int(w*.68),int(h*.60)),(w,int(h*.78)),(w,h),(0,h)], fill=(9,18,34,240))
    # Foreground character silhouette with deterministic variation.
    digest = hashlib.sha256(seed.encode()).digest()
    cx = int(w*(.40 + digest[0]/255*.20)); cy = int(h*.70)
    coat = (digest[3], digest[4], digest[5], 255)
    head_r = int(h*.055)
    d.ellipse((cx-head_r,cy-int(h*.29)-head_r,cx+head_r,cy-int(h*.29)+head_r), fill=(222,177,142,255), outline=(20,20,25,255), width=max(2,w//500))
    d.rounded_rectangle((cx-int(w*.045),cy-int(h*.24),cx+int(w*.045),cy+int(h*.10)),
                        radius=int(w*.018), fill=coat, outline=(12,16,24,255), width=max(2,w//500))
    d.polygon([(cx-int(w*.045),cy+int(h*.08)),(cx-int(w*.11),h),(cx+int(w*.11),h),(cx+int(w*.045),cy+int(h*.08))], fill=(18,22,35,255))
    # Title panel and scene copy.
    panel = (int(w*.035),int(h*.055),int(w*.72),int(h*.265))
    d.rounded_rectangle(panel, radius=int(w*.018), fill=(5,9,18,155), outline=(255,255,255,55), width=2)
    title_font = _font(max(24,int(h*.055)), True)
    body_font = _font(max(15,int(h*.026)))
    d.text((int(w*.06),int(h*.085)), str(scene.get("title",f"Scene {index+1}"))[:65], font=title_font, fill=(255,255,255,255))
    lines = _wrap(d, scene.get("description",""), body_font, int(w*.62))
    for j,line in enumerate(lines):
        d.text((int(w*.06),int(h*(.17 + j*.045))), line, font=body_font, fill=(226,232,240,255))
    # Film-frame bars.
    d.rectangle((0,0,w,int(h*.018)), fill=(0,0,0,180))
    d.rectangle((0,int(h*.982),w,h), fill=(0,0,0,180))
    return image
