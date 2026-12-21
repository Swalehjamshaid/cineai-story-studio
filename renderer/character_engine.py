from PIL import ImageDraw

def draw_character(image, x, y, color=(65,105,180), scale=1.0):
    d=ImageDraw.Draw(image,'RGBA'); r=int(34*scale); w=int(88*scale); h=int(175*scale)
    d.ellipse((x-r,y-r,x+r,y+r),fill=(235,190,150,255),outline=(25,25,25,255),width=3)
    d.rounded_rectangle((x-w//2,y+r-4,x+w//2,y+r+h),radius=16,fill=(*color,255),outline=(20,20,20,255),width=3)
