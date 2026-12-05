#!/usr/bin/env python3
# 가짜 OpenAI: 첫 그림의 마젠타 아닌 곳을 초록빛으로 칠하고 가장자리에 가시를 더해 돌려준다
import sys, json, base64, io
from PIL import Image, ImageDraw
a = sys.argv; img = next(x.split("@",1)[1].split(";type=")[0] for x in a if x.startswith("image[]=@"))
size = next(x.split("=",1)[1] for x in a if x.startswith("size="))
g = Image.open(img).convert("RGB"); W,H = map(int,size.split("x")); g = g.resize((W,H))
px = g.load()
for y in range(H):
  for x in range(W):
    r,gg,b = px[x,y]
    if not (r>200 and b>200 and gg<60): px[x,y] = (min(255,r//2+40), min(255,gg//2+120), b//3)
ImageDraw.Draw(g).line([(10,10),(60,60)], fill=(255,0,255))
bio = io.BytesIO(); g.save(bio,"PNG")
print(json.dumps({"data":[{"b64_json": base64.b64encode(bio.getvalue()).decode()}]}))
