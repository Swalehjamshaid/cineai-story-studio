import os,uuid,tempfile
from pathlib import Path
from fastapi import FastAPI,Header,HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel,Field
from renderer.scene_builder import build_scene_image
from renderer.video_editor import render_image_clip,concatenate,add_audio
from renderer.audio_engine import create_narration
from renderer.database import initialize,record

app=FastAPI(title='CineAI CPU Render Worker',version='1.0.0')
OUT=Path(os.getenv('VIDEO_OUTPUT_DIR','/data/videos')); OUT.mkdir(parents=True,exist_ok=True)
TOKEN=os.getenv('VIDEO_WORKER_TOKEN','')
class Scene(BaseModel):
    title:str='Scene'; description:str=''; visual_prompt:str=''; narration:str=''; duration:int=Field(default=5,ge=2,le=12); mood:str='cinematic'
class Request(BaseModel):
    title:str='CineAI Movie'; style:str='Cinematic motion-comic'; scenes:list[Scene]=Field(min_length=1,max_length=8); scene_duration:int=Field(default=5,ge=2,le=12); narration_language:str='en'
@app.on_event('startup')
def startup(): initialize()
@app.get('/health')
def health(): return {'status':'online','engine':'pillow-ffmpeg-cpu'}
@app.post('/render')
def render(req:Request,x_worker_token:str|None=Header(default=None)):
    if TOKEN and x_worker_token!=TOKEN: raise HTTPException(401,'Invalid worker token')
    job=str(uuid.uuid4()); work=Path(tempfile.mkdtemp(prefix='cineai-')); clips=[]; final=OUT/f'{job}.mp4'
    try:
        record(req.title,'processing')
        for i,s in enumerate(req.scenes):
            data=s.model_dump(); data['duration']=data.get('duration') or req.scene_duration
            image=build_scene_image(data,req.style,i); ip=work/f'scene_{i}.png'; image.save(ip)
            cp=work/f'scene_{i}.mp4'; render_image_clip(ip,cp,data['duration']); clips.append(cp)
        silent=work/'silent.mp4'; concatenate(clips,silent)
        narration=' '.join(s.narration.strip() for s in req.scenes if s.narration.strip()); audio=work/'voice.mp3'
        if narration and create_narration(narration,audio,req.narration_language): add_audio(silent,audio,final)
        else: final.write_bytes(silent.read_bytes())
        record(req.title,'completed',str(final))
        return FileResponse(final,media_type='video/mp4',filename='cineai_movie.mp4')
    except Exception as e:
        record(req.title,'failed',error=str(e)[:1500]); raise HTTPException(500,f'Render failed: {e}')
