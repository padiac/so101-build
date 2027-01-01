"""The lid lies crooked on the open box: both hands push the two corners that stick out left and right, and it turns and drops in (P24; the owner's idea: like the T block).

    python tools/llm/square.py LID BOX [fore] [do]      corners back-left, back-right, front-right, front-left as head pixels: "[[452,294],[684,214],[810,411],[546,531]]"

Worked the first time, 2026-12-31: 12 degrees crooked, flush afterwards. No gripping: gripped, carried and put down with one hand the lid never fitted in an evening.
Each hand takes the corner of its side that sticks out; they must be opposite ones, else the lid would only slide. Where a corner is already flush the hand stands at the wall and is what the lid turns against. The corners are still marked by eye (null: hidden).
BOX = straight: LID is the closed (or open) box itself, and it is turned parallel to the cart the same way, pushed low on its walls.
fore: the lid is straight but too far back: the right hand pushes it toward the cart, the left one stands at the box's front.
"""
import sys,json;
import eyes,hand,head,table,arm_server as A,numpy as np
from scipy.optimize import least_squares
im,z=eyes.shots();N,x,y,O=eyes.plane(z)
CF={"left":head.match("cart_arm"),"right":{**head.match("cart_arm_2"),"turn":-89.}};Z={"left":-2.73,"right":-5.61};RB={"left":"cart_arm","right":"cart_arm_2"}
ray=lambda px,h:least_squares(lambda k:eyes.lens((O+k[0]*x+k[1]*y+h*N)[None])[0]-px,[0,40]).x
lid=json.loads(sys.argv[1]);whole_box=sys.argv[2]=="straight";box=None if whole_box else json.loads(sys.argv[2]);LOW,MORE=(2.5,.4) if whole_box else (4.6,.7);plan={};WAYS={"turn":{"left":(0,3),"right":(1,2)},"fore":{"left":(3,2),"right":(0,1)}};how="fore" if "fore" in sys.argv else "turn"
def whole(Q):                                              # corners that cannot be seen follow from two beside each other
    i=next(k for k in range(4) if Q[k] is not None and Q[(k+1)%4] is not None);e=Q[(i+1)%4]-Q[i];e=e/np.hypot(*e);v=np.array([e[1],-e[0]]);Q=list(Q)      # corners run clockwise seen from above
    return [Q[i],Q[(i+1)%4],Q[(i+1)%4]+15*v,Q[i]+15*v][-i%4:]+[Q[i],Q[(i+1)%4],Q[(i+1)%4]+15*v,Q[i]+15*v][:-i%4] if None in [None if q is None else 1 for q in Q] else Q
for arm,side in WAYS[how].items():       # the two corners on that side; the one that sticks out more is pushed
    at=lambda px,h:np.array(head.to_arm(least_squares(lambda k:eyes.lens((O+k[0]*x+k[1]*y+h*N)[None])[0]-px,[0,40]).x,CF[arm]))
    
    if whole_box:                                          # the box itself is to lie parallel to the picture, its middle where it is
        q=np.array([ray(p,5.1) for p in lid]);m=q.mean(0);f=np.sign(q[0,1]-q[3,1]);L=[np.array(head.to_arm(k,CF[arm])) for k in q];B=[np.array(head.to_arm(m+7.5*np.array(k),CF[arm])) for k in((-1,f),(1,f),(1,-f),(-1,-f))]
    else: L=[at(p,6.1) for p in lid];B=whole([None if p is None else at(p,5.1) for p in box])
    a,b=side;e=(B[b]-B[a])/np.hypot(*(B[b]-B[a]));n=np.array([-e[1],e[0]]);n=n if (sum(B)/4-B[a])@n>0 else -n
    i,j=sorted(side,key=lambda k:(L[k]-B[a])@n);corner=("back" if i<2 else "front")
    c=(L[j]-L[i])/np.hypot(*(L[j]-L[i]));p=L[i]+(2. if how=='turn' else 7.5)*c;out=(B[a]-p)@n;e0=np.degrees(np.arctan2(e[1],e[0]))
    for w in(0,180,20,200,-20,160,45,225,-45,135,90,-90):
        yaw=(e0+w+180)%360-180;r=[A.ik_fast(*(p+d*n),Z[arm]+h,yaw,(0,6,12)) for d,h in((-2.5,11),(-2.5,LOW),(out,LOW))]
        if all(q[0] is not None and -144<q[0][4]<(-1 if arm=="right" else 8) for q in r):break
    else: print(arm,"cannot reach",p.round(1));sys.exit()
    plan[arm]=p,n,out,yaw,corner;print(arm,corner,"corner, at",p.round(1),"way",n.round(2),"sticks out",out.round(2),"yaw",round(yaw),"roll",[round(float(q[0][4])) for q in r],"lean",[q[1] for q in r])
if how=='turn' and (min(v[2] for v in plan.values())<-.6 or sum(v[2] for v in plan.values())<.5 or len(pushed:={v[4] for v in plan.values()})<2):print('not two opposite corners sticking out: this would not turn it');sys.exit()
if "do" not in sys.argv:sys.exit()
def use(a):hand.arm.ARM=a;table.use(RB[a])
def go(a,d,h,s,k=0):
    use(a);p,n,_,yaw,_=plan[a];q=p+d*n;r=hand.cmd(f"tip x={q[0]:.2f} y={q[1]:.2f} z={Z[a]+h:.2f} yaw={yaw:.1f} speed={s} trims={k}");return round(float((np.array(r["tip_cm"][:2])-p)@n),2)
try:
    for a in plan:use(a);hand.leave(11);hand.cmd("grip pos=2");go(a,-2.5,11,45)
    for a in plan:go(a,-2.5,LOW,30,1)
    for a in plan:go(a,-.7,LOW,20)
    for t in np.linspace(0,1,max(7,int(max(v[2] for v in plan.values())/.35)+2)):print([go(a,-.5+t*(plan[a][2]+MORE),LOW,20,2*int(t==1)) for a in plan],flush=True)
    for a in plan:use(a);(hand.PICS/f"push_{a}.jpg").write_bytes(hand.frame("wrist"))
except hand.Stop as k:print("STOP",k)
for a in plan:
    go(a,-1.5,LOW,25);go(a,-2.5,12,40)
use("left");hand.cmd(f"tip x=12 y=18 z={Z['left']+12:.2f} yaw=100 speed=40 trims=0")
