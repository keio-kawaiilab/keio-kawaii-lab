// Pixel art for Keio Kawalab, drawn on an integer grid.
const Art=(()=>{
const ink='#172555', white='#fff', gold='#ffdc40', blush='#ff558c';
function paint(w,h,draw) {
 const c=document.createElement('canvas');c.width=w;c.height=h;
 const ctx=c.getContext('2d'), round=Math.round;
 function r(x,y,w,h,color){ctx.fillStyle=color;ctx.fillRect(round(x),round(y),round(w),round(h))}
 function dot(x,y,c,n=1){r(x-(n>>1),y-(n>>1),n,n,c)}
 function line(x,y,u,v,c,n=1){const k=Math.ceil(Math.max(Math.abs(u-x),Math.abs(v-y),1));for(let j=0;j<=k;j++)dot(x+(u-x)*j/k,y+(v-y)*j/k,c,n)}
 function poly(p,f,b=null,n=1){
  const m=p.map(a=>a[1]);
  for(let y=Math.min(...m);y<=Math.max(...m);y++){
   const xs=[];
   p.forEach(([x1,y1],i)=>{const [x2,y2]=p[(i+1)%p.length];if((y1>y)!=(y2>y))xs.push(round(x1+(x2-x1)*(y-y1)/(y2-y1)))});
   xs.sort((a,b)=>a-b);
   for(let i=0;i<xs.length;i+=2)r(xs[i],y,xs[i+1]-xs[i]+1,1,f)
  }
  if(b)p.forEach((pt,i)=>line(...pt,...p[(i+1)%p.length],b,n))
 }
 function oval(x,y,a,b,f,stroke=0){for(let j=-b;j<=b;j++){let d=round(a*Math.sqrt(Math.max(0,1-j*j/b/b))),e=stroke&&Math.abs(j)<b-stroke?round((a-stroke)*Math.sqrt(1-j*j/(b-stroke)**2)):-1;if(e<0)r(x-d,y+j,2*d+1,1,f);else{r(x-d,y+j,d-e,1,f);r(x+e+1,y+j,d-e,1,f)}}}
 function tw(x,y,n,f=white,s=ink){for(let i=0;i<=n;i++){let t=Math.round(n*.38*(1-i/n)**3);for(let k of [-1,1]){r(x-t,y+i*k,t*2+1,1,f);r(x+i*k,y-t,1,t*2+1,f)}}}
 function heart(x,y,z=1,b=ink,f=blush){
 let pattern=['..###...###..','.#####.#####.','#.**********#','#.**.*******#','#.**.*******#','#.**********#','.#*********#.','..#*******#..','...#*****#...','....#***#....','.....#*#.....','......#......'];pattern.forEach((s,j)=>[...s].forEach((a,i)=>{if(a!=='.'||j>1&&i===1&&j<6||i===4&&j===4)r(x+z*i,y+z*j,z,z,a==='#'?b:j===1?f:a==='.'?white:j>6?'#ec417b':f)}))
 }
 function star(x,y,n,f=gold,b=ink,lw=2){
 const pts=[[0,-10],[2,-9],[4,-4],[10,-3],[10,0],[6,4],[6,10],[3,10],[0,8],[-4,10],[-7,9],[-6,4],[-10,0],[-10,-3],[-4,-4],[-1,-10]].map(([u,v])=>[round(x+u*n/10),round(y+v*n/10)]);poly(pts,f,b,lw)
 }
 draw({r,dot,line,poly,oval,tw,star,heart,ctx});return c
}
const star=paint(34,34,({star,r,line})=>{star(17,16,15);r(12,14,2,5,ink);r(20,14,2,5,ink);r(8,19,4,2,'#ff9563');r(22,19,4,2,'#ff9563');r(15,20,4,1,ink);line(15,7,17,4,white,2)})
const heart=paint(13,12,({heart})=>heart(0,0))
const box=paint(136,102,({poly:p,line:l,r,tw,t:unused,star,heart,oval})=>{
 const edge='#351e55',red='#dc3077',pink='#ff699f',light='#ffdae5';
 oval(68,95,41,4,'#a61a6a36')
 // carton
 p([[28,40],[76,48],[76,95],[28,84]],pink,edge,3);
 for(let i=0;i<4;i++)p([[31+i*11,44+i*2],[36+i*11,45+i*2],[36+i*11,85+i*2],[31+i*11,84+i*2]],'#ffadbf');
 p([[77,47],[108,37],[108,80],[76,95]],red,edge,3)
 for(let i=0;i<3;i++)p([[80+i*10,51-i*4],[84+i*10,50-i*4],[84+i*10,89-i*5],[80+i*10,91-i*5]],'#ff6594')
 p([[25,35],[77,44],[77,56],[25,46]],'#ff88ae',edge,3);l(28,39,74,47,white,2);l(28,44,74,52,red,2)
 p([[77,44],[111,30],[111,42],[77,56]],'#f54d88',edge,3);l(80,49,108,37,'#ffb2bc',2)
 p([[25,35],[58,24],[111,30],[77,46]],'#ffd7df',edge,3);p([[43,35],[62,28],[95,32],[75,41]],'#642354',edge,2)
 // cards
 p([[50,35],[39,17],[60,6],[76,38]],'#ffef84',edge,3);l(43,19,58,11,white,2);l(48,24,63,17,'#ffa536',3);
 p([[68,37],[74,10],[96,14],[89,33],[76,39]],'#6df6f1',edge,3);l(76,13,94,16,white,2);l(79,20,89,22,'#268dcc',2);l(77,24,85,26,'#268dcc',2);
 p([[54,36],[58,16],[80,20],[76,39]],'#fff9e9',edge,3);heart(60,22,1,red,'#ff6d9f')
 star(52,70,15,gold,edge,2);l(47,67,47,72,edge,2);l(56,68,56,73,edge,2);r(50,74,4,2,edge);r(43,72,3,2,'#ff8c62');r(57,73,3,2,'#ff8c62');l(50,62,52,59,white,2);
 tw(91,65,7,white);tw(100,70,3,'#fff7ac');r(32,78,2,3,white);
 tw(20,24,9,edge);tw(20,24,7,'#fff566');tw(7,49,4);tw(116,62,8);tw(83,5,3);star(113,15,7,'#fff660',edge,2);heart(9,67);l(122,35,127,31,'#337ce5',3);l(29,8,34,14,'#f33971',3);r(101,86,4,5,'#ed3875');l(120,79,124,83,'#ffd32a',4);l(57,3,57,0,white,2)
});
const disc=paint(136,102,({poly:p,line:l,r,dot,oval:o,tw,star,heart})=>{
 o(69,95,44,4,'#00567733')
 const c='#1b2c60',x=81,y=43;
 o(x,y+2,39,39,c);o(x,y,39,39,c);o(x,y,36,36,white)
 const rainbow=['#a3c5fe','#a5ebff','#b3ffff','#c5fff1','#fff4a8','#ffc8d1','#e2baff','#a598ee','#a9c4f8','#b5e6ff','#f4ffff','#ecddff','#ffaedd','#ffe0c8','#fffbb6','#b3fcff'];
 for(let u=-34;u<=34;u++)for(let v=-34;v<=34;v++){
 let d=Math.hypot(u,v),a=Math.atan2(v,u);if(d<=34){let i=Math.floor(16*(a/Math.PI+1.16))%16;dot(x+u,y+v,rainbow[i]);if(d<31&&(i==2||i==10))dot(x+u,y+v,white)}
 }
 o(x,y,32,32,'#7675dd88',1);o(x,y,14,14,c);o(x,y,13,13,white);o(x,y,11,11,'#86a6ea');o(x,y,8,8,c);o(x,y,6,6,'#64e6d7');tw(98,22,6);tw(105,30,3)
 // ticket
 p([[16,51],[74,36],[87,78],[28,94]],'#55a2ff',c,3)
 p([[15,46],[72,31],[85,74],[27,90]],'#fffef1',c,3)
 p([[18,48],[71,34],[74,44],[21,58]],'#1177d7');l(23,52,44,46,white,2);l(50,45,60,42,'#95fcf2',2);
 p([[24,62],[61,52],[66,70],[29,80]],'#bdcafa',c,2)
 p([[26,63],[36,60],[30,77]],white);p([[35,76],[43,59],[51,57],[43,74]],'#effaff');p([[48,73],[55,56],[58,55],[51,72]],white);l(32,79,64,70,'#789ce2')
 l(63,48,71,74,'#63a7de');r(70,54,4,5,'#f06c97');r(73,63,4,5,'#f06c97');l(32,84,51,79,'#23bbe5',2)
 // coin
 o(95,77,18,17,c);o(95,77,16,15,'#ff9336');o(95,74,18,17,c);o(95,74,16,15,'#ffda3a');o(95,74,13,12,'#f19320');o(95,75,12,11,'#ffca33');star(95,74,8,'#fffb88','#dd752b',1);l(82,69,88,63,'#ffffbc',2)
 tw(31,17,10,c);tw(31,17,8,'#ffeb44');tw(12,30,5);heart(14,8);tw(119,51,8);tw(53,14,4);l(119,19,124,13,'#f9468d',3);l(118,79,124,83,white,3);l(5,66,8,70,'#ffe446',4);r(14,84,4,5,'#ff6f96')
});
function scene(w,h,mobile){
 const border=h-Math.floor(h*.115);
 let seed=51990;const rand=()=>((seed=(seed*16807)%2147483647)/2147483647)
 return paint(w,h,({poly:p,line:l,r,tw,oval:o,dot,ctx})=>{
 const sky=ctx.createLinearGradient(0,0,0,border);
 sky.addColorStop(0,'#51bbff');sky.addColorStop(.52,'#95e0ff');sky.addColorStop(1,'#ffe7e4');r(0,0,w,h,sky)
 function cloud(x,y,s){
 function fill(a,b,c){for(const [u,v,n] of [[1,0,8],[11,-4,11],[20,-9,12],[31,-7,8],[36,-2,7],[45,0,5]]){o(x+a+Math.round(u*s),y+b+Math.round(v*s),Math.round(n*s),Math.max(1,Math.round(n*s)),c)}r(x+a,y+b-2*s,46*s,10*s,c)}
 fill(1,3,'#9fdbff');fill(0,0,'#d5f2ff');fill(0,-3,white);r(x-6*s,y+5*s,48*s,1,white);r(x+8*s,y+9*s,14*s,1,white)
 }
 cloud(-20,h*.14|0,mobile?.85:1.5);cloud(w-38,h*.21|0,1.6);
 if(!mobile){cloud(w*.18|0,h*.28|0,.74);cloud(w*.73|0,h*.08|0,.7);cloud(w*.86|0,h*.41|0,.87);cloud(w*.02|0,h*.48|0,1)}
 for(let x=-15;x<w;x+=35)cloud(x,border-17+Math.round(rand()*9),.65+rand()*.8)
 for(let j=0;j<w*.17;j++){let x=rand()*w,y=rand()*(border-20);tw(x,y,rand()>.82?2:1,'#ffffffab')}
 for(let x=0;x<w;){let a=4+Math.floor(rand()*11),b=4+Math.floor(rand()*23);r(x,border-b,a,b,'#95bee8');r(x+1,border-b-2,a-4,3,'#95bee8');x+=a+1}
 const base=border-2,B='#2667b2',M='#4e9ade',D='#245194',skyHi='#d9f4ff',s=mobile?.62:1
 const near=(x,b,a,f)=>{const y=base-b;r(x,y,a,b,B);r(x+1,y+1,a-2,b-1,f);r(x+1,y+1,2,b-1,skyHi);r(x+a-4,y+1,3,b-1,M);for(let i=4;i<a-4;i+=3)for(let j=y+3;j<base-1;j+=4)r(x+i,j,2,2,rand()<.23?'#fff9be':'#398ad1')}
 // Landmark Tower
 let x=Math.round(w*.079),y=base-Math.round(75*s);
 p([[x-13,base],[x-9,y+26],[x-9,y],[x+10,y],[x+10,y+26],[x+15,base]],'#80c5f7',B)
 r(x-7,y-3,15,4,B);r(x-6,y-2,5,2,white);r(x-6,y+2,4,base-y-2,'#caeeff');r(x+5,y+1,4,base-y-1,'#3976be');
 for(let j=y+4;j<base;j+=3){r(x-8,j,17,1,B);r(x-6,j,2,1,M)}
 r(x-2,y+3,2,base-y-4,'#5997d0');r(x-9,y+13,19,2,D);r(x-9,y+18,19,1,D)
 for(let j=0;j<3;j++){let a=x+15+j*13;near(a,Math.round((47-j*6)*s),12,'#bce5fd');r(a+4,base-Math.round((47-j*6)*s)-4,7,4,M)}
 // waterfront sail hotel
 x+=70;y=base-38;p([[x-14,base],[x-10,y+26],[x-5,y+14],[x+5,y+2],[x+10,y],[x+12,base]],white,M);
 for(let j=6;j<32;j+=3)r(x+6-j*.5,y+j,j*.5+4,1,'#82c6fc')
 // ferris wheel
 x=w-Math.round(Math.min(56,w*.1));let a=Math.round(32*s);y=base-a-6;
 o(x,y,a,a,'#f47899',2);o(x,y,a-4,a-4,white,1)
 for(let i=0;i<24;i++){let t=Math.PI*i/12,u=x+a*Math.sin(t),v=y+a*Math.cos(t);l(x,y,u,v,i%2?'#ffffff':'#eb86aa');r(u-1,v-1,3,3,['#ff638e','#ffbe3b','#479fe8'][i%3]);dot(u,v,white)}
 l(x-11,base,x,y,D,2);l(x+11,base,x,y,D,2);o(x,y,4,4,D);o(x,y,3,3,'#ffdee7');r(x-2,y-1,4,2,blush)
 for(let i=0;i<w;){let b=3+Math.floor(rand()*10),a=5+Math.floor(rand()*10);near(i,b,a,'#7fbeff');i+=a+1}
 // Red bricks and pier
 for(let a of [w-109,w-158]){r(a,base-11,44,11,'#cf7090');r(a-1,base-12,46,2,D);r(a-1,base-14,46,2,'#fa9a86');for(let i=1;i<43;i+=4){r(a+i,base-8,2,3,'#693d6b');r(a+i,base-4,2,3,'#ffdf92')}}
 r(0,base,w,2,D);r(0,border,w,h-border,'#329ce4');r(0,border,w,2,'#70dbff')
 for(let j=0;j<w;j++){let u=rand()*w,v=rand()**1.5*(h-border);r(u,border+v,1+rand()*7,1,['#84e9ff','#63d1fd','#5abffe','#166ede','#eeffff'][j%5])}
 // ship
 x=Math.round(w*.73);y=border+6;r(x,y-6,11,6,white);r(x+4,y-9,4,3,blush);r(x+2,y-5,7,2,B);p([[x-5,y],[x+15,y],[x+12,y+4],[x-2,y+4]],D);r(x-1,y+3,13,1,blush);r(x-15,y+4,14,1,white);
 for(let [u,v] of [[.14,.36],[.17,.32],[.88,.47],[.91,.45]]){const z=Math.round(u*w),t=Math.round(v*h);l(z-3,t,z,t+2,B);l(z,t+2,z+3,t,B)}
 })
}
return {box,disc,star,heart,scene,paint}
})();
Art.logo=Art.paint(334,64,({poly,line,r,star,tw,ctx})=>{
 const navy='#182658',white='#fff',yellow='#ffdc37';
 const masks=[
 ['.....###.....','.....###.....','.....###.....','.###########.','.###########.','.###########.','....###..###.','....###..###.','...###...###.','..####...###.','.####..#####.','####...#####.','.##....####..'],
 ['.###########.','.############','.############','.###......###','.###......###','.###.....###.','.###.....###.','.........###.','........####.','......#####..','....######...','...######....','...####......'],
 ['..#########..','..#########..','..#########..','.............','############.','#############','#############','.........###.','........####.','......#####..','...#######...','..#######....','..#####......'],
 ['.....###.##.##','.....###.##.##','.....###......','#############.','#############.','#############.','.....###......','.###.###.###..','.###.###.###..','###..###..###.','###..###..###.','###..###..###.','.....###......'],
 ['....#########','##..##..#..##','###..#######.','.##.....#....','....#########','###.#...#...#','###.#########','.##.#...#...#','.##.#########','.##.....#....','.##.#########','.##.....#....','####.........','##.##########','#...#########'],
 ['.###.....#.##','.###.....#..#','.....########','#####....##..','.........##..','.###.###.##..','......#..##..','.###..#..##..','......#..##..','####..#...#..','####..###.#..','##.#.###..#.#','##.#.#....###','####.......##','.............'],
 ['.###.........','.###.........','.###.........','.###.........','.###.........','.###.........','.###......###','.###.....####','.###.....###.','.####...####.','..#########..','..########...','....####.....']
 ]
 const pixels=[];
 let offset=29;
 masks.forEach((arr,i)=>{let s=i===4||i===5?2.55:3, sw=i===4||i===5?2.9:3, base=[10,7,10,8,10,8,10][i];arr.forEach((row,j)=>[...row].forEach((v,k)=>{if(v==='#'){pixels.push([offset+Math.round(k*sw)+Math.floor((12-j)/5),base+Math.round(j*s)+(i===3&&k>8&&j<2?-2:0),i<4?j<9?white:'#c1f4ff':j<9?'#fff464':'#ffc728'])}}));offset+=i===3?46:i===5?41:40})
 for(const [n,y,c] of [[6,6,white],[6,0,white],[4,6,navy],[4,0,navy],[1,4,'#3971d3'],[1,1,navy],[0,0,'']])for(const [x,j,f]of pixels)r(x-n,j+y-n,3+n*2,3+n*2,c||f)
 star(13,15,9,yellow,navy,2);tw(21,41,5,white);tw(306,9,6,white);star(317,40,10,yellow,navy,2);tw(329,23,3,white)
});
// Miniature collectibles for the results screen.
Art.goods=(kind)=>Art.paint(36,36,({r,line:l,poly:p,oval:o,star,heart,tw})=>{
 const edge='#1a2856',red='#ff659b',aqua='#4ee9d3',gold='#ffd54c',white='#fff';
 o(18,32,12,2,'#21377824');
 switch(kind){
 case 'pin':
  o(18,19,14,14,edge);o(18,18,12,12,'#e55994');o(18,16,12,11,edge);o(18,16,10,10,'#ffabc7');
  star(18,16,7,gold,edge,1);l(10,13,14,9,white,2);break;
 case 'key':
  o(18,7,6,6,edge);o(18,7,4,4,'#eeeaff');o(18,7,3,3,edge);o(18,7,2,2,white);
  r(16,10,5,7,edge);r(18,11,1,5,white);star(18,22,10,gold,edge,2);r(15,20,2,3,edge);r(21,20,2,3,edge);r(17,25,4,1,edge);break;
 case 'stand':
  o(18,29,14,4,edge);o(18,28,12,2,'#90cbfe');r(15,18,6,11,edge);r(17,18,2,10,white);
  o(18,14,12,12,edge);o(18,14,10,10,white);heart(12,9);break;
 case 'poster':
  r(6,4,24,27,edge);r(8,6,20,23,'#c4bafa');star(18,17,7,gold,edge,1);r(4,2,28,6,edge);r(4,27,28,6,edge);
  r(6,4,24,2,white);r(6,29,24,2,white);tw(11,11,2);tw(25,21,2);break;
 case 'ticket':
  p([[2,14],[27,3],[34,20],[9,31]],gold,edge,2);l(6,15,26,6,white);l(11,27,31,18,'#e39932',2);l(21,8,27,22,edge);heart(8,12);break;
 case 'sticker':
  p([[5,6],[24,3],[27,10],[32,12],[31,26],[10,31],[4,21]],white,edge,2);
  heart(7,10);star(23,21,6,gold,edge,1);tw(23,9,3,red);break;
 case 'book':
  r(5,3,24,29,edge);r(7,6,20,24,white);r(5,3,24,26,edge);r(7,5,20,22,aqua);r(10,5,2,22,'#4ea2dc');r(14,8,11,4,white);star(19,19,5,gold,edge,1);break;
 default:
  const instant=kind==='cheki';
  r(6,2,24,31,edge);r(8,4,20,27,white);r(10,6,16,instant?17:21,instant?'#ffe6ed':'#84dbff');
  o(18,13,5,5,edge);o(18,13,4,4,instant?red:'#6693f9');
  o(18,22,7,5,edge);o(18,22,6,4,instant?red:'#6693f9');r(9,instant?23:27,18,4,white);
  if(instant)l(14,28,22,25,edge);tw(24,9,3);tw(12,19,2);
 }
 tw(31,5,3,gold);
})
