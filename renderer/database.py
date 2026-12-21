import os
from sqlalchemy import create_engine,text

def initialize():
    url=os.getenv('DATABASE_URL')
    if not url: return
    if url.startswith('postgres://'): url=url.replace('postgres://','postgresql://',1)
    engine=create_engine(url,pool_pre_ping=True,pool_size=2,max_overflow=2)
    with engine.begin() as c:
        c.execute(text('''CREATE TABLE IF NOT EXISTS cineai_render_jobs (id BIGSERIAL PRIMARY KEY,title TEXT NOT NULL,status TEXT NOT NULL,output_path TEXT,error TEXT,created_at TIMESTAMPTZ DEFAULT NOW(),updated_at TIMESTAMPTZ DEFAULT NOW())'''))

def record(title,status,path=None,error=None):
    url=os.getenv('DATABASE_URL')
    if not url: return
    if url.startswith('postgres://'): url=url.replace('postgres://','postgresql://',1)
    engine=create_engine(url,pool_pre_ping=True,pool_size=1,max_overflow=1)
    with engine.begin() as c:
        c.execute(text('INSERT INTO cineai_render_jobs(title,status,output_path,error) VALUES (:t,:s,:p,:e)'),{'t':title,'s':status,'p':path,'e':error})
    engine.dispose()
