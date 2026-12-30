import sys
from pathlib import Path
from datetime import timedelta
from urllib.parse import urlencode
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0, str(Path(__file__).resolve().parent))
from live_data import fetch_json, save_json, read_json
from live_config import DATA, now_ist

def fetch(offset):
    day=(now_ist().date()-timedelta(days=offset)).isoformat()
    path=DATA/'raw'/'daily_history'/f'{day}.json'
    try:
        raw=read_json(path)
        if raw is None:
            url='https://api.dharun.dev/v1/mandi?'+urlencode(dict(state='Karnataka',date=day,limit=1000))
            raw=fetch_json(url)
            raw['_retrieved_at']=now_ist().isoformat()
            raw['_source_url']=url
            save_json(path,raw)
        print(day,len(raw.get('data',[])),raw.get('meta',{}).get('total'),flush=True)
    except Exception as exc:
        print(day,type(exc).__name__,str(exc),flush=True)

with ThreadPoolExecutor(max_workers=3) as pool:
    list(pool.map(fetch,range(30)))
