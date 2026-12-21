import os, json, requests, streamlit as st
from groq import Groq

st.set_page_config(page_title='CineAI Story Studio', page_icon='🎬', layout='wide')
st.title('🎬 CineAI Story Studio')
st.caption('CPU-based illustrated animation and MP4 production on Railway')
GROQ_KEY=os.getenv('GROQ_API_KEY',''); MODEL=os.getenv('GROQ_MODEL','llama-3.3-70b-versatile')
WORKER=os.getenv('VIDEO_WORKER_URL','').rstrip('/'); TOKEN=os.getenv('VIDEO_WORKER_TOKEN','')

def screenplay(idea, count, style):
    if not GROQ_KEY: raise RuntimeError('Set GROQ_API_KEY in Railway Variables.')
    client=Groq(api_key=GROQ_KEY)
    system='Return only JSON: {"title":"...","style":"...","scenes":[{"title":"...","description":"...","visual_prompt":"...","narration":"...","duration":5,"mood":"..."}]}. Return exactly the requested number of concise, visually distinct scenes.'
    r=client.chat.completions.create(model=MODEL,temperature=.7,response_format={'type':'json_object'},messages=[{'role':'system','content':system},{'role':'user','content':f'Idea: {idea}\nScenes: {count}\nStyle: {style}'}])
    data=json.loads(r.choices[0].message.content)
    if len(data.get('scenes',[])) != count: raise RuntimeError('The model did not return the requested number of scenes. Please retry.')
    return data

with st.sidebar:
    st.header('Movie settings'); n=st.slider('Scenes',1,8,3); style=st.selectbox('Style',['Cinematic motion-comic','Fantasy storybook','Anime-inspired illustration','Noir graphic novel','Children storybook']); seconds=st.slider('Seconds per scene',3,8,5)
idea=st.text_area('Your movie idea',placeholder='A young explorer discovers a hidden city beneath the desert...')
a,b=st.columns(2)
if a.button('✨ Generate screenplay',type='primary',use_container_width=True):
    try:
        with st.spinner('Writing screenplay...'): st.session_state['story']=screenplay(idea,n,style)
        st.success('Screenplay created.')
    except Exception as e: st.error(str(e))
if 'story' in st.session_state:
    st.subheader(st.session_state['story'].get('title','Your story'))
    edited=st.text_area('Review or edit screenplay JSON',json.dumps(st.session_state['story'],indent=2),height=320)
    try: data=json.loads(edited)
    except Exception: data=None; st.error('Screenplay JSON is invalid.')
    if b.button('🎬 Render MP4',use_container_width=True):
        if not WORKER: st.error('Set VIDEO_WORKER_URL in Railway Variables.')
        elif not data: st.error('Fix screenplay JSON first.')
        else:
            try:
                headers={'X-Worker-Token':TOKEN} if TOKEN else {}
                with st.spinner('Rendering on Railway CPU worker. This may take several minutes...'):
                    resp=requests.post(WORKER+'/render',json={'title':data.get('title','CineAI Movie'),'style':data.get('style',style),'scenes':data.get('scenes',[]),'scene_duration':seconds},headers=headers,timeout=(20,1800))
                    resp.raise_for_status(); video=resp.content
                st.success('Movie rendered successfully.'); st.video(video); st.download_button('Download MP4',video,'cineai_movie.mp4','video/mp4')
            except requests.RequestException as e: st.error(f'Worker request failed: {e}')
else: st.info('Enter an idea and generate a screenplay to begin.')
