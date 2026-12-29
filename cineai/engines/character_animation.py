"""Fast, self-contained 2D character animation for CPU-only Railway deployments.

This creates illustrated, articulated characters with per-frame body/limb motion.
It is not photorealistic AI video or skeletal 3D animation.
"""
from __future__ import annotations
import math, os, shutil, subprocess, tempfile, time
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
from cineai.engines.audio import create_narration, detect_script_language
from cineai.duration import validate_video_duration


def _font(size: int, bold: bool = False):
    candidates = ["/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"]
    for path in candidates:
        try: return ImageFont.truetype(path, size)
        except OSError: pass
    return ImageFont.load_default()


def _background(scene: dict, index: int, width: int, height: int) -> Image.Image:
    """Build a clean cinematic landscape plate without the old placeholder actor."""
    import hashlib
    seed=f"{scene.get('visual_prompt','')}-{index}".encode('utf-8')
    digest=hashlib.sha256(seed).digest()
    top=(int(18+digest[0]%20),int(42+digest[1]%35),int(54+digest[2]%45))
    bottom=(int(78+digest[3]%45),int(105+digest[4]%45),int(74+digest[5]%40))
    im=Image.new('RGB',(width,height)); px=im.load()
    for y in range(height):
        t=y/max(1,height-1); c=tuple(int(top[k]*(1-t)+bottom[k]*t) for k in range(3))
        for x in range(width): px[x,y]=c
    d=ImageDraw.Draw(im,'RGBA')
    d.ellipse((int(width*.76),int(height*.10),int(width*.88),int(height*.34)),fill=(255,222,157,225))
    d.polygon([(0,int(height*.70)),(int(width*.16),int(height*.42)),(int(width*.32),int(height*.70)),(int(width*.52),int(height*.39)),(int(width*.73),int(height*.70)),(int(width*.88),int(height*.48)),(width,int(height*.68)),(width,height),(0,height)],fill=(30,48,63,255))
    d.polygon([(0,int(height*.82)),(int(width*.23),int(height*.62)),(int(width*.43),int(height*.82)),(int(width*.68),int(height*.60)),(width,int(height*.79)),(width,height),(0,height)],fill=(12,24,38,255))
    # A few distant trees/buildings add depth without expensive assets.
    for j in range(7):
        x=int(width*(.06+j*.145)); y=int(height*(.70+(j%2)*.035)); r=int(height*.035)
        d.polygon([(x,y-r*2),(x-r,y),(x+r,y)],fill=(13,37,37,220))
    return im


def _character(draw, x, ground, scale, phase, palette, name, action, facing=1):
    """Draw a full-body illustrated actor with animated arms, legs, and head."""
    skin, shirt, pants, accent = palette
    s = scale
    bob = math.sin(phase * 2.0) * 3*s
    head_r = 19*s
    torso_top = ground - 112*s + bob
    cx = x
    # Soft contact shadow
    draw.ellipse((cx-33*s, ground-5*s, cx+33*s, ground+5*s), fill=(0,0,0,75))
    # Legs: alternating walk cycle
    stride = math.sin(phase) * 18*s
    hip_y = ground - 48*s + bob
    knee_y = ground - 25*s
    for side in (-1, 1):
        hip_x = cx + side*10*s
        swing = stride * side
        knee_x = hip_x + swing*.55
        foot_x = hip_x + swing
        draw.line((hip_x, hip_y, knee_x, knee_y, foot_x, ground-3*s), fill=pants, width=max(4,int(10*s)), joint="curve")
        draw.ellipse((foot_x-8*s,ground-9*s,foot_x+10*s,ground), fill=(29,28,34,255))
    # Torso and neck
    draw.rounded_rectangle((cx-23*s,torso_top,cx+23*s,ground-47*s), radius=10*s, fill=shirt, outline=(24,27,36,255), width=max(1,int(2*s)))
    draw.rounded_rectangle((cx-7*s,torso_top-9*s,cx+7*s,torso_top+9*s), radius=4*s, fill=skin)
    # Arms swing opposite to legs; action cue adds a raised arm
    arm_swing = math.sin(phase+math.pi) * 20*s
    for side in (-1,1):
        shoulder=(cx+side*19*s,torso_top+12*s)
        if action in ("wave","fight","point") and side == facing:
            elbow=(cx+side*37*s,torso_top-22*s)
            hand=(cx+side*48*s,torso_top-42*s if action != "fight" else torso_top-12*s)
        else:
            elbow=(cx+side*(29*s+arm_swing*.35),torso_top+43*s)
            hand=(cx+side*(27*s+arm_swing),torso_top+72*s)
        draw.line((*shoulder,*elbow,*hand), fill=skin, width=max(4,int(9*s)), joint="curve")
        draw.ellipse((hand[0]-5*s,hand[1]-5*s,hand[0]+5*s,hand[1]+5*s),fill=skin)
    # Head, ears, hair, face
    head_y=torso_top-head_r+3*s
    draw.ellipse((cx-head_r,head_y-head_r,cx+head_r,head_y+head_r), fill=skin, outline=(34,27,25,255), width=max(1,int(2*s)))
    draw.pieslice((cx-head_r-1*s,head_y-head_r-3*s,cx+head_r+1*s,head_y+head_r*.55),180,355,fill=accent)
    eye_y=head_y-1*s
    draw.ellipse((cx-7*s,eye_y-2*s,cx-3*s,eye_y+3*s),fill=(20,23,31,255))
    draw.ellipse((cx+3*s,eye_y-2*s,cx+7*s,eye_y+3*s),fill=(20,23,31,255))
    draw.arc((cx-7*s,head_y+3*s,cx+8*s,head_y+13*s),5,165,fill=(90,35,35,255),width=max(1,int(2*s)))
    if name:
        f=_font(max(9,int(11*s)),True); box=draw.textbbox((0,0),name,font=f); tw=box[2]-box[0]
        draw.rounded_rectangle((cx-tw/2-5*s,ground+8*s,cx+tw/2+5*s,ground+25*s),radius=5*s,fill=(5,8,16,150))
        draw.text((cx-tw/2,ground+8*s),name,font=f,fill=(255,255,255,235))


def _action_for(text: str) -> str:
    t=text.lower()
    if any(k in t for k in ("fight","battle","attack","sword","warrior","لڑائی","جنگ")): return "fight"
    if any(k in t for k in ("wave","hello","goodbye","سلام")): return "wave"
    if any(k in t for k in ("point","show","look","discover","دیکھ")): return "point"
    return "walk"


def render_character_movie(story: dict, output_path: str|Path, duration_seconds: int=60,
                           style: str="Cinematic storybook", language: str="en",
                           width: int=640, height: int=360, fps: int=8,
                           progress_callback=None) -> Path:
    ffmpeg=shutil.which(os.getenv("FFMPEG_PATH","ffmpeg"))
    if not ffmpeg: raise RuntimeError("FFmpeg executable was not found.")
    scenes=story.get("scenes") or []
    if not scenes: raise ValueError("The screenplay contains no scenes.")
    duration_seconds=validate_video_duration(duration_seconds); fps=max(6,min(int(fps),12))
    width=max(480,min(int(width),960)); height=max(270,min(int(height),540))
    output=Path(output_path).resolve(); output.parent.mkdir(parents=True,exist_ok=True)
    base,rem=divmod(duration_seconds,len(scenes)); durations=[base+(i<rem) for i in range(len(scenes))]
    total=duration_seconds*fps; started=time.monotonic(); done=0
    print(f"[CINEAI CHAR] start duration={duration_seconds}s scenes={len(scenes)} {width}x{height}@{fps}",flush=True)
    with tempfile.TemporaryDirectory(prefix="cineai-character-") as td:
        td=Path(td); silent=td/"silent.mp4"
        cmd=[ffmpeg,"-hide_banner","-loglevel","error","-y","-f","rawvideo","-pix_fmt","rgb24","-s",f"{width}x{height}","-r",str(fps),"-i","-","-an","-c:v","libx264","-preset","ultrafast","-crf","20","-threads",str(max(1,min(os.cpu_count() or 2,4))),"-pix_fmt","yuv420p","-movflags","+faststart",str(silent)]
        proc=subprocess.Popen(cmd,stdin=subprocess.PIPE,stderr=subprocess.PIPE)
        try:
            for si,(scene,secs) in enumerate(zip(scenes,durations)):
                bg=_background(scene,si,width,height)
                # Remove the old simplistic foreground figure; characters are redrawn with articulated anatomy.
                frames=secs*fps; action=_action_for(" ".join(str(scene.get(k,"")) for k in ("title","description","visual_prompt","action")))
                title=str(scene.get("title") or f"Scene {si+1}")[:54]
                for fi in range(frames):
                    t=(done+fi)/max(1,total-1); phase=fi/max(1,fps)*2*math.pi
                    frame=bg.copy(); d=ImageDraw.Draw(frame,"RGBA")
                    # Cinematic depth overlay and lower-third scene title
                    d.rectangle((0,int(height*.83),width,height),fill=(3,7,15,125))
                    d.text((int(width*.035),int(height*.86)),title,font=_font(max(13,int(height*.035)),True),fill=(255,255,255,245))
                    # Two distinct actors with stable costume colors and continuous motion.
                    ground=int(height*.83); center=width*.50
                    _character(d,center-width*.13+math.sin(phase*.35)*width*.035,ground,.82,phase,((190,135,105,255),(48,105,174,255),(35,39,55,255),(45,35,28,255)),"Hero",action,1)
                    if any(k in (str(scene.get("description","")).lower()+str(scene.get("visual_prompt","")).lower()) for k in ("enemy","villain","enemy","fight","battle","warrior","attacker")) or len(scenes)>1:
                        _character(d,center+width*.15+math.sin(phase*.35+1)*width*.025,ground,.78,phase+math.pi,((170,116,91,255),(145,57,62,255),(38,34,42,255),(30,22,22,255)),"Rival", "fight" if action=="fight" else "walk",-1)
                    proc.stdin.write(frame.tobytes())
                done+=frames
                if progress_callback: progress_callback(si+1,len(scenes),f"Animating characters · scene {si+1}/{len(scenes)}")
            proc.stdin.close(); err=proc.stderr.read().decode("utf-8",errors="replace") if proc.stderr else ""; code=proc.wait(timeout=600)
            if code: raise RuntimeError(err[-3000:] or "FFmpeg character render failed")
        except Exception:
            if proc.poll() is None: proc.kill()
            raise
        narration=" ".join(str(s.get("narration","")).strip() for s in scenes if s.get("narration"))
        voice=td/"voice.wav"
        if narration and create_narration(narration,voice,detect_script_language(narration,language)):
            subprocess.run([ffmpeg,"-hide_banner","-loglevel","error","-y","-i",str(silent),"-i",str(voice),"-map","0:v:0","-map","1:a:0","-c:v","copy","-c:a","aac","-b:a","128k","-af","apad","-t",str(duration_seconds),"-movflags","+faststart",str(output)],check=True,capture_output=True,timeout=300)
        else: shutil.copyfile(silent,output)
    if not output.exists() or output.stat().st_size<1500: raise RuntimeError("Character renderer did not produce a valid MP4")
    print(f"[CINEAI CHAR] complete bytes={output.stat().st_size} elapsed={time.monotonic()-started:.1f}s",flush=True)
    return output
