'use strict';
const STATIC_VERSION='v1-18203d3d';
const base=new URL('./',self.location.href);
const prefix='keio-rail-preview:'+base.pathname+':';
const cacheKey=prefix+STATIC_VERSION+':23166fb244be';
const assets=["./", "./index.html", "./manifest.webmanifest", "./icon-192.png", "./icon-512.png", "./icon-180.png", "./icon-maskable-512.png", "./favicon-16.png", "./favicon-32.png", "./schematic/schematic-manifest.json", "./schematic/schematic-national.json", "./schematic/schematic-chugoku-shikoku.json", "./schematic/schematic-chukyo.json", "./schematic/schematic-hokkaido-tohoku.json", "./schematic/schematic-kansai.json", "./schematic/schematic-kanto.json", "./schematic/schematic-kyushu-okinawa.json"];
const urls=new Set(assets.map(p=>new URL(p,base).href));
const here=url=>url.origin===base.origin && url.pathname.startsWith(base.pathname);
const statusURL=new URL('./rail-service-status.json',base);
self.addEventListener('install',event=>{
 event.waitUntil((async()=>{
   if(self.registration.scope!==base.href||!base.pathname.endsWith('/rail-preview/'))throw Error('Invalid scope');
   const cache=await caches.open(cacheKey);
   await cache.addAll([...urls,statusURL.href].map(u=>new Request(u,{cache:'reload',credentials:'omit',redirect:'error'})));
   // Activate only after both public entry points match this release.
   for(const path of ['./','./index.html']){
     const shell=await cache.match(new URL(path,base).href);
     if(!shell||!(await shell.text()).includes('name="rail-release" content="R79 '+STATIC_VERSION+'"')){
       await caches.delete(cacheKey);
       throw Error('Release mismatch');
     }
   }
   await self.skipWaiting();
 })());
});
self.addEventListener('activate',event=>event.waitUntil((async()=>{
 for(const k of await caches.keys())if(k.startsWith(prefix)&&k!==cacheKey)await caches.delete(k);
 await self.clients.claim();
})()));
self.addEventListener('message',e=>{if(e.data?.type==='SKIP_WAITING')e.waitUntil(self.skipWaiting())});
self.addEventListener('fetch',event=>{
 const r=event.request;
 if(r.method!=='GET')return;
 const url=new URL(r.url);
 if(!here(url))return;
 url.search='';url.hash='';
 const address=url.href;
 if(address!==statusURL.href&&!urls.has(address))return;
 event.respondWith((async()=>{
   const cache=await caches.open(cacheKey);
   if(address===statusURL.href){
     try{
       const response=await fetch(r,{cache:'no-store'});
       if(response.ok&&here(new URL(response.url))&&response.headers.get('content-type')?.includes('json')){
         await cache.put(address,response.clone());
         return response;
       }
     }catch{}
   }
   return (await cache.match(address))||fetch(r);
 })());
});

