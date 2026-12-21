"""Fetch original competition dataset without changing provided IDs."""
import io,urllib.request,zipfile
from pathlib import Path
URL='https://d2ufls9ug2ki79.cloudfront.net/uploaded/1797832421911-twiggy_genie_v1.zip'
root=Path(__file__).resolve().parents[1]/'data'
root.mkdir(exist_ok=True)
with urllib.request.urlopen(URL,timeout=60) as res,zipfile.ZipFile(io.BytesIO(res.read())) as z:
    for name in ['README.md','dishes.json','restaurants.json','intents.json','dishes.csv','restaurants.csv']:
        rel='twiggy_genie_v1/'+name
        p=root/rel;p.parent.mkdir(exist_ok=True);p.write_bytes(z.read(rel))
print('Dataset ready.')
