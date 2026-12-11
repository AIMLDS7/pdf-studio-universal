from PIL import Image, ImageDraw, ImageFilter
import sys, os
S=1024
def lerp(a,b,t): return tuple(int(a[i]+(b[i]-a[i])*t) for i in range(3))
def make(S=1024):
    img=Image.new("RGBA",(S,S),(0,0,0,0))
    # rounded gradient tile
    grad=Image.new("RGBA",(S,S))
    gd=ImageDraw.Draw(grad)
    top,bot=(30,64,175),(14,116,144)
    for y in range(S):
        gd.line([(0,y),(S,y)],fill=lerp(top,bot,y/S)+(255,))
    mask=Image.new("L",(S,S),0)
    r=int(S*0.035); ImageDraw.Draw(mask).rounded_rectangle([r,r,S-r,S-r],radius=int(S*0.2),fill=255)
    img.paste(grad,(0,0),mask)
    d=ImageDraw.Draw(img)
    # document
    L,T,R,B=int(S*0.27),int(S*0.19),int(S*0.73),int(S*0.81)
    f=int(S*0.13)
    shadow=Image.new("RGBA",(S,S),(0,0,0,0))
    ImageDraw.Draw(shadow).polygon([(L+14,T+22),(R-f+14,T+22),(R+14,T+f+22),(R+14,B+22),(L+14,B+22)],fill=(0,0,0,90))
    shadow=shadow.filter(ImageFilter.GaussianBlur(S*0.02))
    img.alpha_composite(shadow); d=ImageDraw.Draw(img)
    d.polygon([(L,T),(R-f,T),(R,T+f),(R,B),(L,B)],fill=(255,255,255,255))
    d.polygon([(R-f,T),(R-f,T+f),(R,T+f)],fill=(191,219,254,255))
    # text lines
    x0=L+int(S*0.06); lw=int(S*0.034)
    ys=[T+int(S*0.20),T+int(S*0.27),T+int(S*0.34),T+int(S*0.48),T+int(S*0.55)]
    ws=[0.30,0.34,0.22,0.34,0.26]
    for y,w in zip(ys,ws):
        d.rounded_rectangle([x0,y,x0+int(S*w),y+lw],radius=lw//2,fill=(148,163,184,255))
    # redaction bar
    y=T+int(S*0.41); d.rectangle([x0,y-4,x0+int(S*0.28),y+lw+4],fill=(17,24,39,255))
    # PDF tag
    tx,ty=L-int(S*0.05),T+int(S*0.06)
    d.rounded_rectangle([tx,ty,tx+int(S*0.22),ty+int(S*0.11)],radius=int(S*0.02),fill=(239,68,68,255))
    # corner crop brackets
    c=(251,191,36,255); w=int(S*0.028); k=int(S*0.09); m=int(S*0.045)
    for (cx,cy,sx,sy) in [(L-m,T-m,1,1),(R+m,T-m,-1,1),(L-m,B+m,1,-1),(R+m,B+m,-1,-1)]:
        d.line([(cx,cy),(cx+sx*k,cy)],fill=c,width=w); d.line([(cx,cy),(cx,cy+sy*k)],fill=c,width=w)
        d.ellipse([cx-w//2,cy-w//2,cx+w//2,cy+w//2],fill=c)
    return img
big=make(S)
# PDF letters on tag, drawn as simple strokes for crispness (no font dependency)
from PIL import ImageFont
d=ImageDraw.Draw(big)
try:
    font=ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",int(S*0.075))
except Exception:
    font=ImageFont.load_default()
L,T=int(S*0.27),int(S*0.19); tx,ty=L-int(S*0.05),T+int(S*0.06)
d.text((tx+int(S*0.11),ty+int(S*0.055)),"PDF",font=font,fill="white",anchor="mm")
out=sys.argv[1]; os.makedirs(out,exist_ok=True)
big.save(f"{out}/AppIcon-1024.png")
def sq(n): return big.resize((n,n),Image.LANCZOS)
sizes={"Square44x44Logo.png":44,"SmallTile.png":71,"Square150x150Logo.png":150,"Square310x310Logo.png":310,"StoreLogo.png":50,"AppIcon-512.png":512}
for name,n in sizes.items(): sq(n).save(f"{out}/{name}")
wide=Image.new("RGBA",(310,150),(0,0,0,0)); ic=sq(120); wide.alpha_composite(ic,(95,15)); wide.save(f"{out}/Wide310x150Logo.png")
sq(300).save(f"{out}/StoreLogo-300x300.png")
box=Image.new("RGBA",(1080,1080),(0,0,0,0)); box.alpha_composite(big.resize((1080,1080),Image.LANCZOS)); box.save(f"{out}/BoxArt-1080x1080.png")
big.save(f"{out}/app.ico",sizes=[(16,16),(24,24),(32,32),(48,48),(64,64),(128,128),(256,256)])
print("done")
