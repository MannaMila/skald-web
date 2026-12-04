import assert from 'node:assert/strict';
import {spawn} from 'node:child_process';
import {createServer} from 'node:http';
import {readFile, writeFile, copyFile, mkdtemp, mkdir, rm} from 'node:fs/promises';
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
    await send('Emulation.setTouchEmulationEnabled',{enabled:mobile,maxTouchPoints:2});
    await send('Page.navigate',{url:`${site}/mosaic/`});await ready();
    await delay(500);await shot(`${label}-wall`);
    const ids=await ev('data.artworks.filter(w=>w.licensed_documentation).map(w=>w.id)');
    assert.equal(ids.length,11);
    if(!mobile)await copyFile(join(root,'mosaic/social',ids[0]+'.jpg'),join(out,'vmfa-link-preview.jpg'));
    const checks=[];
    for(const artworkId of ids){
      await ev(`openModal(data.artworks.find(w=>w.id===${JSON.stringify(artworkId)}),{historyMode:false});true`);
      await delay(200);
      const check=await ev(`(()=>{
        const w=detailView.artwork,d=w.licensed_documentation;
        const image=artSurface.getBoundingClientRect(),pane=artPane.getBoundingClientRect();
        const documentation=infoPane.querySelector('.licensed-documentation').innerText;
        const overlays=[artZoomOutput,document.getElementById('art-help')];
        return {id:w.id,fullImage:image.left>=pane.left&&image.top>=pane.top&&image.right<=pane.right+.5&&image.bottom<=pane.bottom+.5,
          aspectError:Math.abs(image.width/image.height/(w.asset_width/w.asset_height)-1),
          documentationComplete:Object.values(d).every(v=>documentation.includes(v)),
          controlsVisible:overlays.every(el=>getComputedStyle(el).display!=='none'),
          noOverlay:overlays.every(el=>{const b=el.getBoundingClientRect();return b.top>=image.bottom||b.bottom<=image.top||b.right<=image.left||b.left>=image.right}),
          shareEnabled:!!infoPane.querySelector('[data-share]'),scaleBefore:detailView.scale,
          odysseyReaderBlurb:!w.work_id&&!MUSEUM_SHOTS.has(w.id)?infoPane.querySelector('.cta-footnote').textContent.trim():null,
          artworkCard:document.querySelector('meta[property="og:image"]').content.endsWith('/mosaic/social/'+w.id+'.jpg'),
          canvasLoaded:artCanvas.width>1&&artCanvas.height>1,infoScrollable:infoPane.scrollHeight>infoPane.clientHeight,
          image: {width:image.width,height:image.height}, pane:{width:pane.width,height:pane.height}};
      })()`);
      assert.ok(check.fullImage,`${label} ${artworkId}: whole image fits`);
      assert.ok(check.aspectError<.001,`${label} ${artworkId}: natural aspect`);
      assert.ok(check.documentationComplete,`${label} ${artworkId}: exact documentation`);
      assert.ok(check.noOverlay&&check.controlsVisible&&check.shareEnabled&&check.artworkCard&&check.canvasLoaded,JSON.stringify(check));
      assert.equal(check.scaleBefore,1);
      if(check.odysseyReaderBlurb!==null)assert.equal(check.odysseyReaderBlurb,'Skald anchors every artwork to its exact lines of the poem — read the Greek and a classic translation, with the art appearing right where it happens.');
      await shot(`${label}-${artworkId}`);
      if(!mobile&&artworkId===ids[0]){
        await ev("infoPane.querySelector('.cta-footnote').scrollIntoView({block:'end'});true");
        await shot('desktop-reader-copy');
      }
      if(mobile){
        await ev("infoPane.querySelector('.licensed-documentation').scrollIntoView({block:'end'});true");
        await shot(`${label}-${artworkId}-credits`);
      }
      await ev('infoPane.scrollTop=0;true');
      const point=await ev('(()=>{const b=artPane.getBoundingClientRect();return {x:b.left+b.width/2,y:b.top+b.height/2}})()');
      await send('Input.dispatchMouseEvent',{type:'mouseWheel',...point,deltaX:0,deltaY:-240});
      await delay(80);
      check.wheelScale=await ev('detailView.scale');
      assert.ok(check.wheelScale>1,`${label} ${artworkId}: wheel zoom`);
      await ev('artPane.focus();true');
      await send('Input.dispatchKeyEvent',{type:'keyDown',key:'0'});
      assert.equal(await ev('detailView.scale'),1);
      await send('Input.dispatchMouseEvent',{type:'mousePressed',...point,button:'left',clickCount:2});
      await send('Input.dispatchMouseEvent',{type:'mouseReleased',...point,button:'left',clickCount:2});
      check.doubleClickScale=await ev('detailView.scale');
      assert.equal(check.doubleClickScale,2);
      await send('Input.dispatchKeyEvent',{type:'keyDown',key:'+'});
      check.keyboardScale=await ev('detailView.scale');
      assert.ok(check.keyboardScale>2);
      const before=await ev('({x:detailView.x,y:detailView.y})');
      await send('Input.dispatchMouseEvent',{type:'mousePressed',...point,button:'left',clickCount:1});
      await send('Input.dispatchMouseEvent',{type:'mouseMoved',x:point.x+40,y:point.y+30,button:'left',buttons:1});
      await send('Input.dispatchMouseEvent',{type:'mouseReleased',x:point.x+40,y:point.y+30,button:'left',clickCount:1});
      const after=await ev('({x:detailView.x,y:detailView.y})');
      check.panMoved=Math.abs(after.x-before.x)>1||Math.abs(after.y-before.y)>1;
      assert.ok(check.panMoved,`${label} ${artworkId}: pointer pan`);
      if(artworkId===ids[0])await shot(`${label}-${artworkId}-zoomed`);
      await send('Input.dispatchKeyEvent',{type:'keyDown',key:'0'});
      if(mobile){
        const touch=(offset)=>[{x:point.x-50-offset,y:point.y,id:1},{x:point.x+50+offset,y:point.y,id:2}];
        await send('Input.dispatchTouchEvent',{type:'touchStart',touchPoints:touch(0)});
        await send('Input.dispatchTouchEvent',{type:'touchMove',touchPoints:touch(35)});
        await send('Input.dispatchTouchEvent',{type:'touchEnd',touchPoints:[]});
        check.pinchScale=await ev('detailView.scale');
        assert.ok(check.pinchScale>1,`${artworkId}: touch pinch`);
        await ev('fitDetail(detailView.artwork);true');
      }
      check.sharePayload=await ev(`(async()=>{
        let payload;const original=Object.getOwnPropertyDescriptor(navigator,'share');
        Object.defineProperty(navigator,'share',{configurable:true,value:async value=>{payload=value}});
        infoPane.querySelector('[data-share]').click();
        await new Promise(r=>setTimeout(r,0));
        if(original)Object.defineProperty(navigator,'share',original);else delete navigator.share;
        return payload;
      })()`);
      assert.ok(check.sharePayload.url.includes('/mosaic/art/'),`${artworkId}: native share invoked`);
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
        artworkCard:document.querySelector('meta[property="og:image"]').content.endsWith('/mosaic/social/'+${JSON.stringify(art.id)}+'.jpg')};})()`);
      assert.ok(check.wholeImage&&check.documentation&&check.artworkCard);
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
