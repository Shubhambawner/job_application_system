import urllib.request
import json

targets = json.loads(urllib.request.urlopen('http://127.0.0.1:9223/json/list').read().decode())
for t in targets:
    if t.get('type') == 'page':
        print(f"URL: {t.get('url')} | Title: {t.get('title')}")
