import urllib.request

req = urllib.request.Request(
    'http://127.0.0.1:9223/json/new?https://www.linkedin.com/feed/',
    method='PUT'
)
res = urllib.request.urlopen(req)
print("Opened new tab:", res.read().decode())
