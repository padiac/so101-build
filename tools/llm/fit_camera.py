r"""Fit top-camera pixel -> tip position from the recordings; the arm does not move.

Each recorded grasp gives a pair: where the cube was in the image just before,
and where forward kinematics puts the tip when the gripper has closed on it.
Grasps that closed on nothing (gripper reading under 12) are dropped. Held-out
error on 2026-12-15: median 0.7 cm, 90th percentile 1.1 cm.

    .venv-win\Scripts\python.exe tools\llm\fit_camera.py     # writes top_to_base.npy
"""
import sys,glob,os,numpy as np,pandas as pd,av,cv2
R=os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0,R+"/tools/kinematics")
from so101_kinematics import RobotKinematics
from check_fk_on_data import grasp_frames
kin=RobotKinematics(); D=R+"/datasets/take_all_out/so101_emptybowl"
df=pd.concat([pd.read_parquet(f,columns=["episode_index","observation.state","action"]) for f in sorted(glob.glob(D+"/data/*/*.parquet"))])
em=pd.concat([pd.read_parquet(f) for f in sorted(glob.glob(D+"/meta/episodes/*/*.parquet"))]).set_index("episode_index")
K="videos/observation.images.top/"
COL={"red":[(0,8),(172,180)],"yellow":[(15,32)],"green":[(62,92)],"blue":[(102,122)],"purple":[(123,150)]}
def blobs(im):
    h=cv2.cvtColor(im,cv2.COLOR_BGR2HSV); out={}
    for c,rs in COL.items():
        m=np.zeros(h.shape[:2],np.uint8)
        for a,b in rs: m|=cv2.inRange(h,(a,90,60),(b,255,255))
        m=cv2.morphologyEx(m,cv2.MORPH_OPEN,np.ones((3,3)))
        m[:75]=0; m[:,:110]=0
        n,l,st,ce=cv2.connectedComponentsWithStats(m)
        if n>1:
            i=1+st[1:,4].argmax()
            if st[i,4]>250: out[c]=(*ce[i],st[i,4])
    return out
def frame(ep,k):
    r=em.loc[ep]; p=f"{D}/videos/observation.images.top/chunk-{int(r[K+'chunk_index']):03d}/file-{int(r[K+'file_index']):03d}.mp4"
    t=r[K+"from_timestamp"]+k/30
    with av.open(p) as c:
        s=c.streams.video[0]; c.seek(int(t/s.time_base),stream=s)
        for f in c.decode(s):
            if f.time>=t-0.017: return f.to_ndarray(format="bgr24")
inb=lambda b: 215<b[0]<450 and 122<b[1]<345
G=[];P=[]
for ep,e in df.groupby("episode_index"):
    if ep in(11,133) or ep%2: continue
    st=np.stack(e["observation.state"]); ac=np.stack(e["action"]); g=grasp_frames(ac[:,5])
    rel=[]
    for i in g:
        j=i+10
        while j<len(ac) and ac[j,5]<22: j+=1
        rel.append(min(j,len(ac)-1))
    prev=blobs(frame(ep,0))
    for i,r in zip(g,rel):
        fr=frame(ep,min(r+12,len(ac)-1))
        if fr is None: continue
        now=blobs(fr)
        gone=[c for c in prev if inb(prev[c]) and (c in now and not inb(now[c]))]
        if len(gone)==1:
            c=gone[0]; j=min(i+10,len(st)-1)
            G.append(dict(ep=ep,c=c,px=prev[c][:2],area=prev[c][2],q=st[j],tip=kin.forward_kinematics(st[j,:5])[:3,3],T=kin.forward_kinematics(st[j,:5]),open=ac[max(0,i-15):i,5].max(),relq=st[r],reltip=kin.forward_kinematics(st[r,:5])[:3,3]))
        for c in now: prev[c]=now[c]
px=np.array([g["px"] for g in G]); tip=np.array([g["tip"] for g in G])*100; q=np.array([g["q"] for g in G])
ok=(tip[:,2]<3)&(q[:,5]>12); A,B=px[ok],tip[ok,:2]
H,m=cv2.findHomography(A,B,cv2.RANSAC,1.5); m=m.ravel()>0; A,B=A[m],B[m]
ap=lambda H,p:(lambda t:t[:,:2]/t[:,2:])(np.c_[p,np.ones(len(p))]@H.T)
rng=np.random.default_rng(0); E=[]
for _ in range(50):
    i=rng.permutation(len(A)); n=int(.8*len(A)); h,_=cv2.findHomography(A[i[:n]],B[i[:n]],0); E+=list(np.linalg.norm(ap(h,A[i[n:]])-B[i[n:]],axis=1))
print(f"{len(G)} pairs, {ok.sum()} held, {m.sum()} consistent; held-out error median {np.median(E):.2f} cm, 90% {np.percentile(E,90):.2f} cm")
H,_=cv2.findHomography(A,B,0); np.save(R+"/tools/llm/top_to_base.npy",H)
