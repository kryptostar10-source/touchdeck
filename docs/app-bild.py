import cairocffi as cairo, math, sys
S=1024
def rrect(c,x,y,w,h,r):
    c.new_sub_path(); c.arc(x+w-r,y+r,r,-math.pi/2,0); c.arc(x+w-r,y+h-r,r,0,math.pi/2)
    c.arc(x+r,y+h-r,r,math.pi/2,math.pi); c.arc(x+r,y+r,r,math.pi,1.5*math.pi); c.close_path()
def hexc(h,a=1):
    h=h.lstrip('#'); return (int(h[0:2],16)/255,int(h[2:4],16)/255,int(h[4:6],16)/255,a)
def draw(c, S, ripple=1.0, tiles_in=1.0):
    m=S*0.06; R=S*0.22
    # Hintergrund
    rrect(c,m,m,S-2*m,S-2*m,R); c.save(); c.clip()
    g=cairo.LinearGradient(0,m,S,S-m); g.add_color_stop_rgba(0,*hexc('#141a33')); g.add_color_stop_rgba(1,*hexc('#0a0d1c'))
    c.set_source(g); c.paint()
    for (cx,cy,col,rad,a) in ((0.25,0.85,'#14b8a6',0.6,0.35),(0.85,0.15,'#8b5cf6',0.55,0.35)):
        rg=cairo.RadialGradient(S*cx,S*cy,0,S*cx,S*cy,S*rad); rg.add_color_stop_rgba(0,*hexc(col,a)); rg.add_color_stop_rgba(1,*hexc(col,0))
        c.set_source(rg); c.paint()
    # Kacheln 2x2
    pad=S*0.2; gap=S*0.065; tw=(S-2*pad-gap)/2; tr=tw*0.24
    cols=[('#2dd4bf','#0891b2'),('#a78bfa','#6366f1'),('#fbbf24','#f97316'),('#a3e635','#16a34a')]
    for i,(c1,c2) in enumerate(cols):
        x=pad+(i%2)*(tw+gap); y=pad+(i//2)*(tw+gap)
        k=max(0,min(1,tiles_in*4-i*0.6)); 
        if k<=0: continue
        sc=0.6+0.4*(1-(1-k)**3); cx,cy=x+tw/2,y+tw/2; w=tw*sc
        xx,yy=cx-w/2,cy-w/2
        # Schatten
        c.save(); rrect(c,xx,yy+S*0.018,w,w,tr*sc); c.set_source_rgba(0,0,0,0.35*k); c.fill(); c.restore()
        lg=cairo.LinearGradient(xx,yy,xx+w,yy+w); lg.add_color_stop_rgba(0,*hexc(c1,k)); lg.add_color_stop_rgba(1,*hexc(c2,k))
        rrect(c,xx,yy,w,w,tr*sc); c.set_source(lg); c.fill()
        # Glanz oben
        c.save(); rrect(c,xx,yy,w,w,tr*sc); c.clip()
        gl=cairo.LinearGradient(0,yy,0,yy+w*0.55); gl.add_color_stop_rgba(0,1,1,1,0.38*k); gl.add_color_stop_rgba(1,1,1,1,0)
        c.set_source(gl); c.rectangle(xx,yy,w,w*0.55); c.fill(); c.restore()
        rrect(c,xx+1.5,yy+1.5,w-3,w-3,tr*sc); c.set_source_rgba(1,1,1,0.18*k); c.set_line_width(S*0.004); c.stroke()
    # Fingertipp auf der grünen Kachel
    if ripple>0:
        x=pad+(tw+gap); y=pad+(tw+gap); fx,fy=x+tw*0.55,y+tw*0.55
        for j,(rr,a) in enumerate(((0.36,0.30),(0.25,0.55))):
            c.arc(fx,fy,tw*rr*ripple,0,2*math.pi); c.set_source_rgba(1,1,1,a*ripple); c.set_line_width(S*0.012); c.stroke()
        c.arc(fx,fy,tw*0.12,0,2*math.pi); c.set_source_rgba(1,1,1,0.95*ripple); c.fill()
    c.restore()
    # Rand
    rrect(c,m+1,m+1,S-2*m-2,S-2*m-2,R); c.set_source_rgba(1,1,1,0.08); c.set_line_width(S*0.004); c.stroke()
if __name__=="__main__":
    surf=cairo.ImageSurface(cairo.FORMAT_ARGB32,S,S); c=cairo.Context(surf); draw(c,S); surf.write_to_png("icon1024.png")
    from PIL import Image
    im=Image.open("icon1024.png"); 
    for n in (512,256,128,64): im.resize((n,n),Image.LANCZOS).save(f"icon{n}.png")
    print("ok")
