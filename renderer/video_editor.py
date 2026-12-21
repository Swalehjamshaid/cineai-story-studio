from pathlib import Path
import subprocess

def run(cmd, timeout=900):
    subprocess.run(cmd,check=True,capture_output=True,text=True,timeout=timeout)

def render_image_clip(image_path, output_path, duration=5, fps=24):
    vf="scale=1280:720:force_original_aspect_ratio=increase,crop=1280:720,zoompan=z='min(zoom+0.0007,1.06)':d=1:s=1280x720:fps=24,format=yuv420p"
    run(['ffmpeg','-y','-loop','1','-i',str(image_path),'-vf',vf,'-t',str(duration),'-r',str(fps),'-c:v','libx264','-preset','ultrafast','-crf','27','-pix_fmt','yuv420p','-an',str(output_path)],timeout=max(180,duration*45))
    return Path(output_path)

def concatenate(clips, output):
    listing=Path(output).parent/'concat.txt'; listing.write_text(''.join("file '"+str(p.resolve()).replace("'","'\\''")+"'\n" for p in clips))
    run(['ffmpeg','-y','-f','concat','-safe','0','-i',str(listing),'-c','copy','-movflags','+faststart',str(output)])
    return Path(output)

def add_audio(video,audio,output):
    run(['ffmpeg','-y','-i',str(video),'-i',str(audio),'-map','0:v:0','-map','1:a:0','-c:v','copy','-c:a','aac','-shortest','-movflags','+faststart',str(output)])
    return Path(output)
