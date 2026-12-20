# -*- coding: utf-8 -*-
"""生成 key.ico（键盘按键 + 连按箭头的图标）。"""
from PIL import Image, ImageDraw

S = 1024
img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
d = ImageDraw.Draw(img)

BLUE = (26, 95, 180, 255)
DARK = (17, 66, 128, 255)
WHITE = (255, 255, 255, 255)

# 蓝色圆角底板
d.rounded_rectangle((16, 16, S - 16, S - 16), radius=210, fill=BLUE)
d.rounded_rectangle((16, 16, S - 16, S - 16), radius=210, outline=DARK, width=14)

# 键帽
d.rounded_rectangle((196, 250, 828, 662), radius=96, fill=DARK)
d.rounded_rectangle((196, 226, 828, 630), radius=96, fill=WHITE)
d.rounded_rectangle((196, 226, 828, 630), radius=96, outline=(200, 208, 220, 255), width=8)

# 键帽上的双箭头（连按）
def chevron(cx, cy, w, h, thick):
    pts = [(cx - w // 2, cy - h // 2), (cx + w // 2, cy), (cx - w // 2, cy + h // 2)]
    d.line(pts, fill=BLUE, width=thick, joint="curve")

chevron(450, 428, 150, 210, 74)
chevron(640, 428, 150, 210, 74)

img = img.resize((256, 256), Image.LANCZOS)
img.save("key.ico", sizes=[(256, 256), (128, 128), (64, 64), (48, 48), (32, 32), (16, 16)])
print("key.ico ok")
