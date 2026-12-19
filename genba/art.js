// Original game artwork drawn on a low-resolution grid.

let seed=174;
function rand(){seed=(Math.imul(seed,1664525)+1013904223)>>>0;return seed/4294967296}
function scene(canvas=document.getElementById('city'),innerWidth=window.innerWidth,innerHeight=window.innerHeight){
 const C=canvas.getContext('2d');
 seed=1728;
 const W=canvas.width=Math.round(innerWidth/Math.max(1.65,Math.min(innerHeight/335,innerWidth/240))), H=canvas.height=Math.round(innerHeight*W/innerWidth);
 const floor=H*.83;
 const rect=(x,y,w,h,c)=>{C.fillStyle=c;C.fillRect(Math.round(x),Math.round(y),Math.ceil(w),Math.ceil(h))};
 function line(x,y,a,b,col,n=1){let l=Math.max(1,Math.abs(a-x),Math.abs(b-y));for(let i=0;i<=l;i++)rect(x+i*(a-x)/l,y+i*(b-y)/l,n,n,col)}
 function disk(x,y,r,col){for(let j=-r;j<=r;j++){let dx=Math.round(Math.sqrt(r*r-j*j));rect(x-dx,y+j,dx*2+1,1,col)}}
 function shine(x,y,s,col){rect(x-s,y,2*s+1,1,col);rect(x,y-s,1,2*s+1,col);if(s>2)rect(x-1,y-1,3,3,col)}
 const g=C.createLinearGradient(0,0,0,H);
 ['#111355','#222383','#3b3ab1','#6b56d4','#c075dc','#ff9fc0','#ffbf9d','#774fbc'].forEach((c,i)=>g.addColorStop([0,.24,.43,.57,.67,.735,.79,1][i],c));rect(0,0,W,H,g);
 for(let i=0;i<W*.52;i++){let x=rand()*W,y=rand()*floor*.8;rect(x,y,1,1,['#9197ec','#666cd0','#fff8d9','#c2b6fc'][i%4])}
 for(let i=0;i<W/25;i++){let x=rand()*W,y=(.08+rand()*.52)*H;shine(x,y,i%4===0?3:1,i%2?'#fff3b8':'#e0d8ff')}
 const mobile=W/H<1, moonX=W*(mobile?.085:.155),moonY=H*(mobile?.137:.204),mr=mobile?10:16;
 let halo=C.createRadialGradient(moonX,moonY,3,moonX,moonY,mr*3);
 halo.addColorStop(0,'#fff3b840');halo.addColorStop(1,'#fff3b800');rect(moonX-mr*3,moonY-mr*3,mr*6,mr*6,halo);
 for(let i=-mr;i<=mr;i++)for(let j=-mr;j<=mr;j++)if(i*i+j*j<=mr*mr&&(i-mr*.44)**2+(j+mr*.36)**2>(mr*.9)**2)rect(moonX+i,moonY+j,1,1,i+j>mr*.7?'#ffba70':'#fff3a1');
 shine(moonX+mr*.9,moonY-mr*.78,2,'#fff6be');
 function cloud(x,y,w,c1,c2){
  for(let i=0;i<7;i++){
   let z=x+w*i/7,ht=w*(.02+Math.sin(i*.5)*rand()*.09);
   rect(z,y-ht,w*.21,ht+1,c1);rect(z+2,y-ht-1,w*.12,1,c2)
  }
  rect(x-w*.12,y+2,w*.95,1,c1);rect(x+w*.91,y-2,w*.2,1,c2);
 }
 for(let i=0;i<22;i++){
  let y=(.37+rand()*.36)*H;cloud(rand()*W-W*.1,y,rand()*72+12,y>H*.6?'#be79db':'#6655ca',y>H*.6?'#ef99df':'#876cdc')
 }
 for(let i=0;i<4;i++){
  let x=(i<2?.02:.98)*W,y=H*.755,dx=(i<2?1:-1)*(i%2?.36:.13)*W;
  let grad=C.createLinearGradient(x,y,x+dx,H*.28);grad.addColorStop(0,'#fff3ef68');grad.addColorStop(1,'#99d7ff00');
  C.fillStyle=grad;C.beginPath();C.moveTo(x,y);C.lineTo(x+dx-19,H*.29);C.lineTo(x+dx+19,H*.29);C.fill()
 }
 function building(x,y,w,col,dim,lit){
  rect(x,y,w,floor-y+3,col);
  for(let i=2;i<w-1;i+=3)for(let j=y+3;j<floor;j+=4)if(rand()<.68)rect(x+i,j,rand()<.3?2:1,2,rand()>.75?lit:dim)
 }
 for(let x=0;x<W;){let w=5+rand()*11;building(x,floor-14-rand()*H*.097,w,'#7751ae','#9e76da','#ffc4ba');x+=w}
 const unit=Math.min(1.1,W/350,H/320);
 function tower(x,ht,w){
  let y=floor-ht;
  building(x,y,w,'#242576','#4056be','#fdb5bf');rect(x+3,y-4,w-6,4,'#27297e');rect(x+5,y-6,w-10,2,'#353793');
  rect(x+w/2,y-14,1,10,'#2c2d81');rect(x+w/2,y-14,1,1,'#ff94c5');
  rect(x,y,w,1,'#9cbaff');rect(x+1,y+2,1,ht-3,'#556ee0');rect(x+w-2,y+2,1,ht-3,'#4c56c7')
 }
 for(let x=0;x<W;){let w=9+rand()*13;building(x,floor-15-rand()*H*.123,w,'#403790','#5852c4','#ffc2ab');x+=w+rand()*3}
 // Landmark tower and waterfront hotels
 const tx=W*(mobile?.07:.135),top=floor-100*unit,tw=Math.floor(32*unit);
 tower(tx+tw*1.18,62*unit,Math.floor(tw*.48)); tower(tx+tw*1.78,52*unit,Math.floor(tw*.52));
 building(tx,top,tw,'#1d2369','#576ade','#ffdb9a');
 for(let d of [0,tw-5]){
  rect(tx+d,top-4,5,100*unit+4,'#242677');rect(tx+d+1,top-2,1,92*unit,'#8275d8');rect(tx+d,top-4,5,2,'#f6bac9');
  rect(tx+d+2,top-10,1,6,'#393586');rect(tx+d+2,top-10,1,1,'#ff91ad')
 }
 for(let j=5;j<100*unit;j+=6)rect(tx+5,top+j,tw-10,1,'#5d60bf');
 rect(tx+4,top,tw-8,2,'#ba9ceb');
 for(let i=0;i<7;i++)rect(tx+4-i,top+60*unit+i*5,1,5,'#373599');
 // Ferris wheel
 let fx=W*(mobile?.884:.835),fy=floor-58*unit,r=Math.round(45*unit);
 for(let d of [-1,1])line(fx,fy,fx+d*r*.53,floor,'#3a3688',3);
 for(let i=0;i<32;i++){
  let a=i*Math.PI/16,x=fx+r*Math.cos(a),y=fy+r*Math.sin(a);
  line(fx,fy,x,y,i%2?'#ae81d9':'#694cb8');
  for(let j of [1,.92,.32])line(fx+j*r*Math.cos(a),fy+j*r*Math.sin(a),fx+j*r*Math.cos(a+.19635),fy+j*r*Math.sin(a+.19635),j===1?'#45328b':'#ffd6ae');
 }
 for(let i=0;i<32;i++){
  let a=i*Math.PI/16,x=fx+r*Math.cos(a),y=fy+r*Math.sin(a);
  if(i%2===0){rect(x-2,y-2,5,5,'#393186');rect(x-1,y-1,3,2,['#ff95bb','#fff0a0','#86f6ff'][i%3])}else rect(x,y,1,1,'#ffeabc')
 }
 disk(fx,fy,5,'#553d9d');disk(fx,fy,3,'#ffd68c');disk(fx,fy,1,'#fff5c3');
 for(let x=0;x<W;){let w=9+rand()*13;building(x,floor-7-rand()*H*.092,w,'#1d2369','#4145a6','#ffc49a');x+=w+1}
 for(let x of [-4,W-14])tower(x,78*unit,18);
 rect(0,floor,W,H-floor,'#24247b');
 for(let i=0;i<W*1.6;i++)rect(rand()*W,floor+rand()*H*.145,rand()*8+1,1,['#614fc2','#e783d3','#716fec','#4248aa','#ffa6b8'][i%5]);
 // Concert silhouettes and luminous penlights
 for(let row=0;row<3;row++){
  const col=['#262373','#171552','#0a0b37'][row];
  for(let x=-5;x<W+10;x+=6+row*3+rand()*5){
   let y=H*(.89+.053*row)+rand()*7-Math.abs(x/W-.5)**3*H*.5,s=4+row*2;
   disk(x,y,s,col);rect(x-s-2,y+s-1,2*s+5,H-y+10,col);
   if(rand()<.75){
    let k=rand()>.5?1:-1,l=6+rand()*9+row*2,b=x+k*6,e=y-5;
    line(x,y+5,b,e,col,3);
    const light=['#ff62b5','#9c8cff','#3de3fd','#ffc450','#ff79ee','#51f7c5'][Math.floor(rand()*6)];
    let dx=(rand()-.5)*l;
    line(b,e,b+dx,e-l,light,row?3:2);line(b+1,e-1,b+1+dx,e-l+1,'#fffde4');rect(b,e,3,3,col)
   }
  }
 }
}
scene();let frame;window.addEventListener('resize',()=>{cancelAnimationFrame(frame);frame=requestAnimationFrame(()=>scene())});

