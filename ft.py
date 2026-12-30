# fontTools instancer / subsetter: the result must draw and lay out like the original at the same place
import sys,random,time,json,collections,glob,os,io,logging,warnings
import unicodedata as ud, uharfbuzz as hb
from fontTools.ttLib import TTFont
from fontTools.varLib import instancer
from fontTools import subset
logging.disable(logging.CRITICAL); warnings.simplefilter('ignore')
seed,secs=int(sys.argv[1]),float(sys.argv[2]); R=random.Random(seed); t0=time.time()
fs=sorted(glob.glob('fonts/*.ttf')); R.shuffle(fs)
class Pen:
    def __init__(s): s.v=[]
    def moveTo(s,p): s.v.append(('M',p))
    def lineTo(s,p): s.v.append(('L',p))
    def qCurveTo(s,*p): s.v.append(('Q',*p))
    def curveTo(s,*p): s.v.append(('C',*p))
    def closePath(s): s.v.append(('Z',))
    def endPath(s): s.v.append(('E',))
def outline(f,g): p=Pen(); f.draw_glyph_with_pen(g,p); return p.v
def odiff(a,b):
    if [(x[0],len(x)) for x in a]!=[(x[0],len(x)) for x in b]: return 1e6
    return max([0]+[max(abs(p[0]-q[0]),abs(p[1]-q[1])) for x,y in zip(a,b) for p,q in zip(x[1:],y[1:])])
def shape(f,t,feat):
    b=hb.Buffer(); b.add_str(t); b.guess_segment_properties(); hb.shape(f,b,feat); return [(i.codepoint,i.cluster,p.x_advance,p.y_advance,p.x_offset,p.y_offset) for i,p in zip(b.glyph_infos,b.glyph_positions)]
bad=collections.OrderedDict(); n=0
def rep(k,sz,*a):
    b=bad.setdefault(k,[0,'',10**9]); b[0]+=1
    if sz<b[2]: b[1],b[2]=' | '.join(map(str,a)),sz
def rnd(lo,hi): return lo if lo==hi else min(hi,max(lo,R.choice((lo,hi,round(R.uniform(lo,hi),R.choice((0,0,2)))))))
k=0
while time.time()-t0<secs:
    p=fs[k%len(fs)]; k+=1; f=os.path.basename(p); data=open(p,'rb').read()
    try: t=TTFont(io.BytesIO(data)); ax=[(a.axisTag,a.minValue,a.defaultValue,a.maxValue) for a in t['fvar'].axes]
    except Exception as e: continue
    un=[c for c in t.getBestCmap() if ud.normalize('NFD',chr(c))==chr(c) and not ud.combining(chr(c)) and ud.category(chr(c)) not in('Cf','Mn','Mc','Cc','Co')]
    if len(un)<5: continue
    s=R.randrange(len(un)); cps=sorted(set(un[s:s+25])|{c for c in (65,86,84,111,102,105,32) if c in un})
    o=subset.Options(); o.layout_features=['*']; o.retain_gids=True; o.notdef_outline=True; o.layout_scripts=['*']; S=subset.Subsetter(o); S.populate(unicodes=cps)
    try: S.subset(t); b=io.BytesIO(); t.save(b); sd=b.getvalue()
    except Exception as e: rep('SUBSET EXC '+repr(e)[:90],1,f,cps[:3]); continue
    A=hb.Font(hb.Face(data)); up=A.face.upem/1000
    for _ in range(3):
        if time.time()-t0>secs: break
        lim={}; L={}
        for tag,lo,d,hi in ax:
            r=R.random()
            if r<.4: L[tag]=v=rnd(lo,hi); lim[tag]=(v,v)
            elif r<.85:
                x,y=sorted((rnd(lo,hi),rnd(lo,hi)))
                if x==y: L[tag]=x; lim[tag]=(x,x)
                else: L[tag]=(x,rnd(x,y),y); lim[tag]=(x,y)
            else: lim[tag]=(lo,hi)
        desc=' '.join(f'{a}={b}' for a,b in L.items()); opt=R.random()<.6; n+=1
        try: q=instancer.instantiateVariableFont(TTFont(io.BytesIO(sd)),dict(L),optimize=opt); b=io.BytesIO(); q.save(b); B=hb.Font(hb.Face(b.getvalue()))
        except Exception as e: rep('INST EXC '+repr(e)[:110],len(desc),f,desc,cps[:3]); continue
        gl=q.getGlyphOrder(); nog=[]
        for _ in range(4):
            loc={a:rnd(*lim[a]) for a in lim}; A.set_variations(loc); B.set_variations({a:v for a,v in loc.items() if lim[a][0]!=lim[a][1]}); ls=' '.join(f'{a}={v}' for a,v in loc.items())
            txt=''.join(chr(R.choice(cps)) for _ in range(R.randint(2,8))); ft=R.choice(({},{},{'smcp':True},{'ss01':True},{'onum':True},{'frac':True},{'case':True}))
            x,y=shape(A,txt,ft),shape(B,txt,ft)
            if [i[:2] for i in x]!=[i[:2] for i in y]: rep('glyphs '+f,len(txt)+len(desc),desc,'at',ls,ascii(txt),ft,x,y); continue
            w=max(abs(a-c) for i,j in zip(x,y) for a,c in zip(i[2:],j[2:]))
            if w>3*up+1: rep('positions '+f,len(txt)+len(desc),w,desc,'at',ls,ascii(txt),ft,x,y)
            for g in {i[0] for i in x}:
                e=odiff(outline(A,g),outline(B,g))
                if e>(3 if len(ax)<4 else 12)*up+1: rep('outline '+f,len(desc)+len(ls),e,desc,'at',ls,'opt',opt,'glyph',g,A.get_glyph_name(g))
            for M in ('X_HEIGHT','CAP_HEIGHT','UNDERLINE_OFFSET','STRIKEOUT_OFFSET','HORIZONTAL_ASCENDER','HORIZONTAL_DESCENDER'):
                M=getattr(hb.OTMetricsTag,M); u,v=A.get_metric_position(M),B.get_metric_position(M)
                if u is not None and v is not None and abs(u-v)>2*up+1: rep(f'metric {M.name} '+f,len(desc),desc,ls,u,v)
print(json.dumps(dict(n=n,bad=bad)))
