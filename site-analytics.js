/* Skald site analytics for the home page, /get/ and the updates journal
   (owner decision 2026-12-18). Same rule as the Art Atlas and the translation
   pages, kept word for word and checked by docs/analytics-europe.test.mjs. */
(()=>{
const GA_ID="G-K0V3J9TLBF";
/* Analytics: never for European visitors (owner decision 2026-10-02), nor when
   Global Privacy Control or Do Not Track is set. Decided here, in the browser,
   before any request to Google: no tag, no gtag call, no cookie, no banner.
   "European" is every Europe/* zone plus the EU and EEA zones outside it (the
   app's EuTimeZones list); an unreadable or location-less zone counts as
   European. */
window.dataLayer=window.dataLayer||[];
function gtag(){dataLayer.push(arguments)}
const EUROPEAN_ZONES_OUTSIDE_EUROPE=['asia/nicosia','asia/famagusta','asia/istanbul',
 'atlantic/canary','atlantic/madeira','atlantic/azores','atlantic/reykjavik',
 'atlantic/faroe','atlantic/faeroe','atlantic/jan_mayen','arctic/longyearbyen',
 'africa/ceuta','america/cayenne','america/guadeloupe','america/martinique',
 'america/marigot','indian/reunion','indian/mayotte'];
function analyticsAllowed(){
 try{
  if(!GA_ID)return false;
  if(navigator.globalPrivacyControl||navigator.doNotTrack==='1'||
   navigator.msDoNotTrack==='1'||window.doNotTrack==='1')return false;
  const tz=Intl.DateTimeFormat().resolvedOptions().timeZone;
  if(typeof tz!=='string'||tz.indexOf('/')<1)return false;
  const zone=tz.toLowerCase();
  if(zone.indexOf('europe/')===0||zone.indexOf('etc/')===0)return false;
  return EUROPEAN_ZONES_OUTSIDE_EUROPE.indexOf(zone)<0;
 }catch(e){return false}
}
const ANALYTICS_ON=analyticsAllowed();
if(ANALYTICS_ON){
 gtag('consent','default',{analytics_storage:'granted',ad_storage:'denied',
  ad_user_data:'denied',ad_personalization:'denied'});
 const s=document.createElement('script');s.async=true;
 s.src='https://www.googletagmanager.com/gtag/js?id='+encodeURIComponent(GA_ID);
 document.head.appendChild(s);
 gtag('js',new Date());
 /* skm_ prefix keeps retire-analytics.js from expiring these cookies; the
    cookie stays on this host and is not shared with other mannamila.com sites. */
 gtag('config',GA_ID,{cookie_prefix:'skm',cookie_domain:'none',
  allow_google_signals:false,allow_ad_personalization_signals:false});
}
function track(name,params){if(ANALYTICS_ON)gtag('event',name,params)}
/* Two events beyond the page view: a store button and a book volume. Only the
   file name, the volume number and the page path are sent; never the query. */
function onLinkClick(event){
 const link=event.target&&event.target.closest?event.target.closest('a[href]'):null;
 if(!link)return;
 let url;try{url=new URL(link.href,location.href)}catch(e){return}
 const surface=location.pathname;
 if(url.hostname==='apps.apple.com')track('click_store',{store:'apple',store_surface:surface});
 else if(url.hostname==='play.google.com')track('click_store',{store:'play',store_surface:surface});
 else if(url.hostname===location.hostname&&/^\/books\/[^/]+\.pdf$/.test(url.pathname)){
  const volume=url.pathname.match(/vol-(\d+)\.pdf$/);
  track('book_download',{file_name:url.pathname.split('/').pop(),
   volume:volume?volume[1]:'',store_surface:surface});
 }
}
if(ANALYTICS_ON){
 document.addEventListener('click',onLinkClick,true);
 document.addEventListener('auxclick',onLinkClick,true);
}
})();
