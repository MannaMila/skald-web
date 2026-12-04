import assert from 'node:assert/strict';
import {spawn} from 'node:child_process';
import {createServer} from 'node:http';
import {readFile, writeFile, mkdtemp, mkdir, rm} from 'node:fs/promises';
import {join, extname, resolve, sep} from 'node:path';
import {tmpdir} from 'node:os';
import {fileURLToPath} from 'node:url';

const root = resolve(fileURLToPath(new URL('..', import.meta.url)));
const out = process.argv[2];
assert.ok(out, 'usage: node mosaic/verify-browser.mjs <capture-directory>');
await mkdir(out, {recursive: true});
const types = {'.html':'text/html', '.js':'text/javascript', '.css':'text/css', '.webp':'image/webp', '.jpg':'image/jpeg', '.ttf':'font/ttf'};
const server = createServer(async (req, res) => {
  try {
    let name = decodeURIComponent(new URL(req.url, 'http://localhost').pathname);
    if (name.endsWith('/')) name += 'index.html';
    const file = resolve(root, `.${name}`);
    assert.ok(file.startsWith(root + sep));
    const body = await readFile(file);
    res.setHeader('content-type', types[extname(file)] || 'application/octet-stream');
    res.end(body);
  } catch {res.statusCode = 404; res.end('not found');}
});
await new Promise(r => server.listen(0, '127.0.0.1', r));
const site = `http://127.0.0.1:${server.address().port}`;
const profile = await mkdtemp(join(tmpdir(), 'mosaic-lane-m-browser-'));
const chrome = spawn('/Applications/Google Chrome.app/Contents/MacOS/Google Chrome', [
  '--headless=new', '--disable-background-networking', '--disable-extensions', '--no-first-run',
  '--no-default-browser-check', '--force-color-profile=srgb', '--remote-debugging-port=0',
  `--user-data-dir=${profile}`, 'about:blank',
], {stdio:'ignore'});
const delay = ms => new Promise(r => setTimeout(r, ms));
let ws;
const report = {viewports:[], analytics:[], errors:[], localFailures:[]};
try {
  let port;
  for (let i=0;i<100;i++) {
    try {port=Number((await readFile(join(profile,'DevToolsActivePort'),'utf8')).split('\n')[0]);break;} catch {await delay(100);}
  }
  assert.ok(port, 'temporary-profile Chrome started');
  const target=await (await fetch(`http://127.0.0.1:${port}/json/new?about%3Ablank`,{method:'PUT'})).json();
  ws=new WebSocket(target.webSocketDebuggerUrl);
  await new Promise(r=>ws.addEventListener('open',r,{once:true}));
  let id=0;
  const pending=new Map();
  let googleRequests=[];
  ws.onmessage=e=>{
    const d=JSON.parse(e.data);
    if(d.id){const p=pending.get(d.id);pending.delete(d.id);d.error?p.reject(Error(d.error.message)):p.resolve(d.result);}
    else if(d.method==='Runtime.exceptionThrown')report.errors.push(d.params.exceptionDetails.text);
    else if(d.method==='Network.requestWillBeSent'&&/google-analytics|googletagmanager/.test(d.params.request.url))googleRequests.push(d.params.request.url);
    else if(d.method==='Network.responseReceived'&&d.params.response.url.startsWith(site)&&d.params.response.status>=400&&!d.params.response.url.endsWith('/favicon.ico'))report.localFailures.push(d.params.response.url);
    else if(d.method==='Fetch.requestPaused'){
      send('Fetch.fulfillRequest',{requestId:d.params.requestId,responseCode:200,responseHeaders:[{name:'Content-Type',value:'text/javascript'}],body:''}).catch(()=>{});
    }
  };
  function send(method,params={}){return new Promise((resolve,reject)=>{const n=++id;pending.set(n,{resolve,reject});ws.send(JSON.stringify({id:n,method,params}));});}
  async function ev(expression){const r=await send('Runtime.evaluate',{expression,returnByValue:true,awaitPromise:true});if(r.exceptionDetails)throw Error(r.exceptionDetails.text);return r.result.value;}
  async function ready(){
    for(let i=0;i<100;i++){if(await ev('document.readyState==="complete" && typeof data!=="undefined"'))break;await delay(100);}
    await ev('document.fonts.ready.then(()=>true)');
    await delay(300);
  }
  async function shot(name){const result=await send('Page.captureScreenshot',{format:'png',captureBeyondViewport:false});await writeFile(join(out,name+'.png'),Buffer.from(result.data,'base64'));}
  await send('Page.enable');await send('Runtime.enable');await send('Network.enable');
  // Observe the bootstrap without sending analytics to the real service.
  await send('Fetch.enable',{patterns:[{urlPattern:'*googletagmanager.com/*'},{urlPattern:'*google-analytics.com/*'}]});
  for(const timeZone of ['Europe/Paris','America/New_York']){
    googleRequests=[];
    await send('Network.clearBrowserCookies');
    await send('Emulation.setTimezoneOverride',{timezoneId:timeZone});
    await send('Page.navigate',{url:`${site}/mosaic/`});await ready();
    const state=await ev(`({allowed:ANALYTICS_ON,events:window.dataLayer.map(x=>Array.from(x)),cookies:document.cookie})`);
    assert.equal(state.allowed,timeZone==='America/New_York');
    if(!state.allowed){assert.deepEqual(googleRequests,[]);assert.deepEqual(state.events,[]);assert.equal(state.cookies,'');}
    else {assert.equal(googleRequests.length,1);assert.ok(state.events.some(x=>x[0]==='config'&&x[2].cookie_prefix==='skm'));}
    report.analytics.push({timeZone,googleRequests:[...googleRequests],...state});
  }
  await send('Emulation.setTimezoneOverride',{timezoneId:'Europe/Paris'});
  for(const [label,width,height,mobile] of [['desktop',1440,1000,false],['phone',390,844,true]]){
    await send('Emulation.setDeviceMetricsOverride',{width,height,deviceScaleFactor:1,mobile});
    await send('Page.navigate',{url:`${site}/mosaic/`});await ready();
    await delay(500);await shot(`${label}-wall`);
    const ids=await ev('data.artworks.filter(w=>w.licensed_documentation).map(w=>w.id)');
    assert.equal(ids.length,11);
    const checks=[];
    for(const artworkId of ids){
      await ev(`openModal(data.artworks.find(w=>w.id===${JSON.stringify(artworkId)}),{historyMode:false});true`);
      await delay(200);
      const check=await ev(`(()=>{
        const w=detailView.artwork,d=w.licensed_documentation;
        const image=artSurface.getBoundingClientRect(),pane=artPane.getBoundingClientRect();
        const documentation=infoPane.querySelector('.licensed-documentation').innerText;
        const before=detailView.scale;setDetailZoom(3,0,0,'probe');
        return {id:w.id,fullImage:image.left>=pane.left&&image.top>=pane.top&&image.right<=pane.right+.5&&image.bottom<=pane.bottom+.5,
          aspectError:Math.abs(image.width/image.height/(w.asset_width/w.asset_height)-1),
          documentationComplete:Object.values(d).every(v=>documentation.includes(v)),
          noOverlay:getComputedStyle(artZoomOutput).display==='none'&&getComputedStyle(document.getElementById('art-help')).display==='none',
          noShareImage:!infoPane.querySelector('[data-share]'),scaleBefore:before,scaleAfter:detailView.scale,
          canvasLoaded:artCanvas.width>1&&artCanvas.height>1,infoScrollable:infoPane.scrollHeight>infoPane.clientHeight,
          image: {width:image.width,height:image.height}, pane:{width:pane.width,height:pane.height}};
      })()`);
      assert.ok(check.fullImage,`${label} ${artworkId}: whole image fits`);
      assert.ok(check.aspectError<.001,`${label} ${artworkId}: natural aspect`);
      assert.ok(check.documentationComplete,`${label} ${artworkId}: exact documentation`);
      assert.ok(check.noOverlay&&check.noShareImage&&check.canvasLoaded);
      assert.equal(check.scaleBefore,1);assert.equal(check.scaleAfter,1);
      await shot(`${label}-${artworkId}`);
      if(mobile){
        await ev("infoPane.querySelector('.licensed-documentation').scrollIntoView({block:'end'});true");
        await shot(`${label}-${artworkId}-credits`);
      }
      checks.push(check);
    }
    await ev("closeModal({historyMode:false});{const index=data.groups.findIndex(g=>g.work_id==='iliad'&&g.family_id==='iliad-23-book-23');setActiveGroup(index);flyToGroup(data.groups[index]);}true");
    await delay(700);await shot(`${label}-iliad-xxiii`);
    const pages=await ev('data.artworks.filter(w=>w.licensed_documentation).map(w=>({id:w.id,route:globalThis.MOSAIC_ART_ROUTES[w.id]}))');
    const pageChecks=[];
    for(const art of pages){
      await send('Page.navigate',{url:`${site}/mosaic/art/${art.route}/`});
      for(let i=0;i<100;i++){
        if(await ev(`location.pathname.includes(${JSON.stringify(art.route)})&&document.readyState==='complete'&&document.querySelector('main img')?.complete`))break;
        await delay(50);
      }
      const check=await ev(`(()=>{const image=document.querySelector('main img'),b=image.getBoundingClientRect();return {id:${JSON.stringify(art.id)},
        wholeImage:b.top>=0&&b.left>=0&&b.right<=innerWidth&&b.bottom<=innerHeight,
        aspectError:Math.abs((image.clientWidth/image.clientHeight)/(image.naturalWidth/image.naturalHeight)-1),
        documentation:!!document.querySelector('.licensed-documentation'),
        genericCard:document.querySelector('meta[property="og:image"]').content.endsWith('/mosaic/assets/og.jpg')};})()`);
      assert.ok(check.wholeImage&&check.documentation&&check.genericCard);
      assert.ok(check.aspectError<.005);
      pageChecks.push(check);
      if(art===pages[0])await shot(`${label}-licensed-art-page`);
    }
    report.viewports.push({label,width,height,licensed:checks,pages:pageChecks});
  }
  assert.deepEqual(report.errors,[]);
  assert.deepEqual(report.localFailures,[]);
  await writeFile(join(out,'browser-report.json'),JSON.stringify(report,null,2)+'\n');
  console.log('PASS: desktop/phone wall, eleven licensed details/pages and Iliad XXIII; Europe/US analytics bootstrap.');
} finally {
  if(ws)ws.close();
  chrome.kill('SIGTERM');
  await new Promise(r=>server.close(r));
  await rm(profile,{recursive:true,force:true,maxRetries:5,retryDelay:200});
}
