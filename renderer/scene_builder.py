from PIL import Image, ImageDraw, ImageFont
import hashlib
W,H=1280,720

def font(size):
    for p in ['/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf','/usr/share/fonts/truetype/liberation2/LiberationSans-Regular.ttf']:
        try: return ImageFont.truetype(p,size)
        except OSError: pass
    return ImageFont.load_default()

def build_scene_image(scene, style, index):
    prompt=str(scene.get('visual_prompt') or scene.get('description') or scene.get('title') or 'Cinematic landscape')
    digest=hashlib.sha256((prompt+style+str(index)).encode()).digest(); c=tuple(35+x%150 for x in digest[:3])
    im=Image.new('RGB',(W,H)); pix=im.load()
    for y in range(H):
        t=y/H; col=tuple(int((v//2)*(1-t)+(min(255,v+55))*t) for v in c)
        for x in range(W): pix[x,y]=col
    d=ImageDraw.Draw(im,'RGBA')
    d.ellipse((930,75,1100,245),fill=(255,220,145,225))
    d.polygon([(0,480),(180,300),(360,480),(570,275),(850,490),(1050,330),(1280,480),(1280,720),(0,720)],fill=(18,28,48,205))
    d.polygon([(0,570),(240,430),(470,570),(760,410),(1010,570),(1280,440),(1280,720),(0,720)],fill=(8,18,32,230))
    cx=640+(index*83%220)-110
    d.ellipse((cx-40,350,cx+40,430),fill=(35,28,34,255)); d.rounded_rectangle((cx-55,420,cx+55,650),radius=30,fill=(25,30,48,255))
    title=str(scene.get('title',f'Scene {index+1}'))[:65]; desc=str(scene.get('description',''))[:110]
    d.rounded_rectangle((45,40,900,180),radius=20,fill=(0,0,0,125)); d.text((75,60),title,font=font(40),fill='white'); d.text((75,120),desc,font=font(22),fill=(235,235,240))
    return im
