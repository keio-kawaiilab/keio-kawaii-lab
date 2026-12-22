// A locally rendered souvenir. No remote fonts or personal information.
function ticketArt(v,n,misses){
 const c=document.createElement('canvas'); c.width=1200;c.height=675;
 const g=c.getContext('2d'),city=document.createElement('canvas'),catIcon=document.createElement('canvas');
 scene(city,1200,675);paintCat(catIcon,'win');g.imageSmoothingEnabled=false;
 g.drawImage(city,0,0,1200,675);
 const ink='#131448',paper='#fffced',gold='#ffe05c';
 function box(x,y,w,h,col){g.fillStyle=col;g.fillRect(x,y,w,h)}
 function print(t,x,y,size,max,fill,align='left',weight=900){
  g.fillStyle=fill;g.textAlign=align;g.textBaseline='middle';
  do{g.font=weight+' '+size+'px "Hiragino Sans","Yu Gothic","Meiryo","Noto Sans CJK JP",sans-serif';size--}while(g.measureText(t).width>max&&size>16)
  g.fillText(t,x,y,max)
 }
 function rect(x,y,w,h,col,r=22){g.fillStyle=col;g.beginPath();g.roundRect(x,y,w,h,r);g.fill()}
 g.save();g.translate(602,328);g.rotate(-.034);g.translate(-602,-328);
 rect(77,116,1046,437,ink,30);rect(77,95,1046,443,ink,30);rect(86,104,1028,425,paper);
 rect(829,104,285,425,gold);box(829,104,42,425,gold);
 for(let y=130;y<508;y+=25)box(825,y,6,12,ink)
 for(const y of [99,534]){
 g.beginPath();g.arc(828,y,24,0,Math.PI*2);g.fillStyle=ink;g.fill()
 }
 rect(123,140,264,59,ink,10);
 print('会場アキネーター',255,171,29,240,gold,'center');
 print('慶應 横浜KAWAII LAB.同好会',789,171,24,415,ink,'right');
 box(124,221,665,4,ink);
 print('私の現場、当てられた！',125,265,29,650,'#5944a9');
 const name=v.n;
 g.font='900 48px "Hiragino Sans","Yu Gothic",sans-serif';
 if(g.measureText(name).width>665||name.replace(/[a-zA-Z0-9 ]/g,"").length>14){
  const breaks=Array.from(name).map((_,i)=>i).filter(i=>i>=name.length*.28&&i<=name.length*.72);
  const distance=i=>Math.abs(i-name.length/2)-(/\s/.test(name[i])?5:0)+(/[ァ-ヶー]/.test(name[i-1])&&/[ァ-ヶー]/.test(name[i])?2:0)+(/^[・）（ー]/.test(name.slice(i))?9:0);
  const k=breaks.sort((a,b)=>distance(a)-distance(b))[0];
  print(name.slice(0,k).trim(),124,331,51,663,ink);
  print(name.slice(k).trim(),124,393,51,663,ink);
 }else print(name,124,354,78,659,ink);
 box(125,443,661,3,'#d0c7ea');
 print(v.p+'・'+v.a+'   /   '+kinds[v.t],126,483,28,657,ink);
 print('現 場 特 定 ！',970,164,29,224,ink,'center');
 g.drawImage(catIcon,856,190,238,188);
 print(n+'問',970,420,66,210,ink,'center');
 print(misses? (misses+1)+'回目の予想で的中':'一発的中！',970,482,25,238,ink,'center');
 g.restore();
 return c
}
function trophy(v){
 const data=ticketArt(v,steps.length,banned.length).toDataURL('image/png');
 const bytes=Uint8Array.from(atob(data.split(',')[1]),b=>b.charCodeAt(0));
 const objectURL=URL.createObjectURL(new Blob([bytes],{type:'image/png'}));
 openInfo('記念チケット','<img class="ticketImage" src="'+data+'" alt="'+esc(v.n)+'を'+steps.length+'問で特定した記念チケット"><p class="hint">画像を長押しして保存することもできるよ。入場には使えません。</p><a class="flat gold" id="savePNG" download="genba-ticket.png" href="'+objectURL+'">画像を保存</a><div id="nativeShare"></div>');
 modal.addEventListener('close',()=>setTimeout(()=>URL.revokeObjectURL(objectURL),30000),{once:true});
 if(navigator.share&&navigator.canShare&&typeof File!=='undefined'){

  const file=new File([bytes],'genba-ticket.png',{type:'image/png'});
  if(navigator.canShare({files:[file]})){
   $('nativeShare').innerHTML='<button class="flat" id="sendImage">画像をシェア</button>';
   $('sendImage').onclick=async()=>{try{await navigator.share({files:[file],text:shareText(v)})}catch(e){if(e.name!=='AbortError')$('nativeShare').textContent='画像を保存してからシェアしてね。'}}
  }
 }
}
