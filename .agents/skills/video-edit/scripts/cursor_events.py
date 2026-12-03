import subprocess, sys, json, numpy as np
src=sys.argv[1]; out=sys.argv[2]
FPS=8; W,H=480,227   # 1/4 of 1920x908 app area
cmd=['ffmpeg','-v','error','-i',src,'-vf',f'crop=1920:908:0:128,fps={FPS},scale={W}:{H}:flags=area,format=gray','-f','rawvideo','-']
p=subprocess.Popen(cmd,stdout=subprocess.PIPE)
prev=None; rows=[]; i=0
sz=W*H
while True:
    b=p.stdout.read(sz)
    if len(b)<sz: break
    f=np.frombuffer(b,np.uint8).reshape(H,W).astype(np.int16)
    if prev is not None:
        m=np.abs(f-prev)>40
        n=int(m.sum())
        if n>0:
            ys,xs=np.nonzero(m)
            bb=[int(xs.min()*4),int(ys.min()*4),int(xs.max()*4),int(ys.max()*4)]
            cx,cy=int(xs.mean()*4),int(ys.mean()*4)
        else:
            bb=None;cx=cy=None
        rows.append(dict(t=round(i/FPS,3),n=n,cx=cx,cy=cy,bb=bb))
    prev=f; i+=1
json.dump(rows,open(out,'w'))
print(len(rows))
