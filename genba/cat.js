function paintCat(c,mode='home',blink=false){
 const ctx=c.getContext('2d');c.width=96;c.height=76;
 const ink='#100f40',milk='#fffcea',shade='#cfcef0',pink='#ff8aa3', gold='#ffbc36',blue='#5265dc',deep='#34338f',lite='#97beff';
 function r(x,y,w,h,k=ink){ctx.fillStyle=k;ctx.fillRect(x,y,w,h)}
 function shape(x,y,rows,k=ink){
  for(const [a,b,h] of rows){r(x+a,y,b-a+1,h,k);y+=h}
 }
 function disk(cx,cy,rad,k){for(let i=-rad;i<=rad;i++){let l=Math.round(Math.sqrt(rad*rad-i*i));r(cx-l,cy+i,2*l+1,1,k)}}
 function star(x,y,s,color){r(x-s,y,2*s+1,1,color);r(x,y-s,1,2*s+1,color);if(s>=3)r(x-1,y-1,3,3,color)}
 // curved tail
 shape(0,46,[[8,14,2],[6,17,2],[5,18,5],[6,18,3],[7,23,4],[9,27,3],[12,29,3],[17,29,2]]);
 shape(0,48,[[9,14,2],[8,16,5],[9,16,4],[11,23,3],[15,26,2],[18,28,2]],shade);
 r(9,49,6,7,milk);r(11,54,4,5,milk);r(14,58,7,3,milk);
 // coat, feet, lapels
 shape(0,48,[[26,53,3],[23,56,4],[20,59,9],[18,59,5],[22,57,5],[25,38,1]]);
 r(26,68,11,5,milk);r(44,68,11,4,milk);r(23,64,34,5);r(27,51,26,14,blue);
 r(25,55,3,10,deep);r(52,55,5,12,deep);r(21,65,35,2,deep);r(30,56,18,2,lite);
 for(let i=0;i<6;i++){r(32+i,54+i,3,1);r(46-i,54+i,3,1)}
 r(39,60,2,6);r(43,61,2,2,gold);r(43,65,2,2,gold);
 disk(24,59,6,ink);disk(24,59,4,shade);r(21,56,5,5,milk);
 // ears and white face
 shape(0,8,[[18,23,2],[16,26,3],[15,29,4],[15,28,9]]);
 shape(0,11,[[19,22,2],[18,24,3],[18,27,9]],milk);r(20,16,4,7,pink);
 shape(0,9,[[57,61,2],[54,63,3],[52,64,11],[49,64,4]]);
 r(57,13,5,12,milk);r(56,17,4,7,pink);
 shape(0,20,[[17,63,6],[15,65,5],[13,67,12],[15,65,4],[18,62,3],[23,58,2],[28,54,2]]);
 shape(0,23,[[19,61,4],[18,62,5],[16,64,10],[18,62,4],[21,59,2],[25,56,2],[30,51,1]],shade);
 shape(0,25,[[20,60,5],[19,61,4],[18,62,8],[20,60,3],[24,57,2],[28,52,2]],milk);
 // scarf
 r(27,51,26,4);r(29,51,22,2,gold);r(32,53,16,1,'#fff182');
 shape(0,50,[[24,31,3],[20,27,3],[16,25,3],[13,22,3],[14,20,2]]);
 r(21,54,4,3,gold);r(18,57,5,2,gold);r(16,59,4,2,'#ff8341');
 // cap with checks and a small brass star
 r(36,1,9,6);r(38,3,5,3,gold);
 shape(0,5,[[31,49,2],[26,54,2],[23,57,3],[21,59,4],[19,61,4],[17,63,3],[16,66,3],[20,66,2],[34,61,2]]);
 shape(0,8,[[31,49,1],[27,53,2],[25,55,3],[23,57,4],[21,59,3],[20,60,2]],blue);
 for(let x of [26,38,50]){r(x,11,5,10,deep);r(x+1,11,1,9,'#7779ea')}
 r(23,15,35,4,deep);r(23,15,35,1,'#8795ff');r(25,11,2,4,lite);r(28,9,6,2,lite);
 r(20,22,44,2,deep);r(32,24,32,1,blue);r(42,25,17,1,blue);
 disk(43,17,5,ink);disk(43,17,4,gold);star(43,17,2,'#fff9a3');
 // face
 r(21,40,7,3,pink);r(53,40,7,3,pink);
 r(11,37,8,2);r(10,44,7,2);r(63,37,6,2);
 if(blink||mode==='win'){r(27,36,8,2);r(49,36,8,2);if(!blink){r(29,34,4,2);r(51,34,4,2)}}
 else{for(let x of [28,49]){r(x,31,6,9);r(x-1,33,8,5);r(x+1,32,2,3,'#fff');r(x+3,37,2,2,blue)}}
 r(39,38,4,2);r(40,40,2,2);r(37,42,3,2);r(42,42,3,2);r(35,40,2,2);r(45,40,2,2);
 if(mode==='win'){r(38,44,6,3);r(39,44,4,2,pink)}
 // magnifying glass
 for(let i=0;i<14;i++){r(71+i,46+i,7,7);r(73+i,48+i,3,3,'#bf6945')}
 disk(69,39,15,ink);disk(69,39,12,gold);disk(69,39,10,ink);disk(69,39,8,'#54cafa');disk(70,38,7,'#97f4ff');
 for(let j=0;j<6;j++)r(65+j,41-j,2,3,'#f7feff');
 r(71,43,3,2,'#56c3ff');r(74,40,2,3,'#56c3ff');r(62,30,4,2,'#fff7a3');
 disk(63,56,7,ink);disk(63,56,5,shade);disk(62,55,4,milk);
 star(8,29,3,'#ffeb73');star(17,4,2,'#fffeea');star(89,46,2,'#ffffff');
 if(mode==='home'||mode==='question'){
  shape(0,4,[[76,85,2],[74,87,2],[72,89,6],[74,88,3],[78,85,3],[78,83,2]]);
  r(77,6,8,3,'#ffec75');r(75,8,4,3,'#ffec75');r(84,8,3,3,'#ffec75');r(82,11,4,2,'#ffec75');r(80,12,3,4,gold);r(78,19,6,6);r(80,20,3,3,'#ffec75')
 }else{star(80,12,6,'#ffef65');star(88,19,3,'#ffb3de')}
}
function cats(blink=false){document.querySelectorAll('.cat').forEach(c=>paintCat(c,c.dataset.mode,blink))}
if(!matchMedia('(prefers-reduced-motion: reduce)').matches)setInterval(()=>{cats(true);setTimeout(()=>cats(false),130)},4200);

