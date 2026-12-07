"""Fetch/extract Ubuntu's compiler privately; never install host packages."""
import gzip,hashlib,json,subprocess,urllib.request
from pathlib import Path
HERE=Path(__file__).resolve().parent
DEST=Path('/tmp/alphasmart-ubuntu-ci');DEST.mkdir(exist_ok=True)
base='https://archive.ubuntu.com/ubuntu/'
indexes={}
for area in ['main','universe']:
    for pocket in ['noble','noble-updates']:
        url=base+f'dists/{pocket}/{area}/binary-amd64/Packages.gz'
        cached=DEST/(pocket+'-'+area+'.gz')
        if not cached.exists():cached.write_bytes(urllib.request.urlopen(url).read())
        data=gzip.decompress(cached.read_bytes()).decode()
        for item in data.split('\n\n'):
            d={}
            for l in item.splitlines():
                if ': 'in l and not l.startswith(' '):k,v=l.split(': ',1);d[k]=v
            if 'Package'in d:indexes[d['Package']]=d
names=['gcc-m68k-linux-gnu','gcc-13-m68k-linux-gnu','cpp-13-m68k-linux-gnu','libc6','libgmp10','libzstd1','libgcc-13-dev-m68k-cross','libc6-dev-m68k-cross','linux-libc-dev-m68k-cross','binutils-m68k-linux-gnu','libctf0','libctf-nobfd0','libsframe1']
records=[]
for name in names:
    d=indexes[name];path=DEST/Path(d['Filename']).name
    if not path.exists():path.write_bytes(urllib.request.urlopen('https://mirrors.edge.kernel.org/ubuntu/'+d['Filename']).read())
    assert hashlib.sha256(path.read_bytes()).hexdigest()==d['SHA256']
    subprocess.run(['dpkg-deb','-x',path,DEST/'root'],check=True)
    records.append({k:d[k]for k in ['Package','Version','Filename','SHA256']})
(HERE/'packages.json').write_text(json.dumps(records,indent=2)+'\n')
for endpoint in ['runs/44842982464','runs/44842982464/jobs','runs/44842982464/logs']:
    try:
        req=urllib.request.Request('https://api.github.com/repos/betawise/betawise/actions/'+endpoint,headers={'Accept':'application/vnd.github+json'})
        r=urllib.request.urlopen(req).read()
        (HERE/(endpoint.replace('/','-')+'.json')).write_bytes(r)
        print(endpoint,len(r))
    except Exception as e:print(endpoint,str(e))
print(DEST)
