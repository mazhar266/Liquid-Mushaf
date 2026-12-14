"""Write a self-contained word inspector next to a folio's saved evidence."""
import json
from pathlib import Path
import re


PAGE = """<!doctype html>
<html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Madinah folio __FOLIO__ · Word inspector</title>
<style>
*{box-sizing:border-box}body{max-width:76rem;margin:auto;padding:1.3rem;font:1rem/1.5 system-ui;color:#192721;background:#fafbf9}
a{color:#185440}h1{font-size:1.65rem;margin:.5rem 0}h2{font-size:1.1rem;margin:0 0 .45rem}
nav,.pick{display:flex;align-items:end;flex-wrap:wrap;gap:.65rem}nav{gap:1.2rem}.pick{margin:1rem 0}
label{display:grid;font-weight:600;gap:.15rem}button,select{font:inherit;color:inherit;padding:.35rem .65rem}
button:disabled,select:disabled{opacity:.5}.panels{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,24rem),1fr));gap:1rem}
article{min-width:0;background:white;border:1px solid #d5dad6;padding:1rem}.detail{min-height:8rem;display:grid;place-items:center}
canvas{display:block;max-width:100%;height:auto}.detail canvas{max-height:12rem;object-fit:contain}
.context{margin:.8rem 0}.context canvas{width:100%}.links{display:flex;flex-wrap:wrap;gap:.8rem}
#status{font-weight:600;margin-bottom:.3rem}#notes{margin:.3rem 0 1rem;padding-inline-start:1.2rem}
</style>
<nav><a href="index.html">Folio overview</a><a href="folio.json">Source coordinates and findings</a></nav>
<h1>Madinah folio __FOLIO__ · Word inspector</h1>
<div class="pick"><label>Ayah<select id="ayah"></select></label><label>Word<select id="word"></select></label>
<button id="prev" type="button">Previous word</button><button id="next" type="button">Next word</button></div>
<p id="status" role="status"></p><ul id="notes"></ul>
<div class="panels"><article><h2>EPUB reading view</h2><div id="epub"></div></article>
<article><h2>Reference PDF</h2><div id="pdf"></div></article></div>
<script id="data" type="application/json">__DATA__</script>
<script>
const data=JSON.parse(document.getElementById('data').textContent);
const byId=id=>document.getElementById(id);
const ayah=byId('ayah'), word=byId('word'), images=new Map();
let revision=0;
function element(tag,text,cls) {
    const n=document.createElement(tag); if(text) n.textContent=text; if(cls) n.className=cls; return n;
}
function load(src) {
    if(!images.has(src)) images.set(src,new Promise((resolve,reject)=>{
        const img=new Image(); img.onload=()=>resolve(img); img.onerror=()=>reject(Error('Could not open '+src)); img.src=src;
    }));
    return images.get(src);
}
function links(parts) {
    const list=element('div','','links');
    for(const p of parts) {
        const a=element('a',p.label); a.href=p.src; list.append(a);
    }
    return list;
}
function region(box,padX,padY) {
    return [Math.floor(box[0]-padX),Math.floor(box[1]-padY),Math.ceil(box[2]+padX),Math.ceil(box[3]+padY)];
}
function draw(box,extent,parts,outline) {
    const x=Math.max(0,extent[0]), y=Math.max(parts[0].top,extent[1]);
    const right=Math.min(parts[0].image.width,extent[2]);
    const bottom=Math.min(Math.max(...parts.map(p=>p.top+p.image.height)),extent[3]);
    if(right<=x || bottom<=y) throw Error('Saved raster does not cover these coordinates.');
    const canvas=element('canvas'); canvas.width=right-x; canvas.height=bottom-y;
    canvas.setAttribute('aria-label',outline?'Surrounding text with the indexed word outlined':'Word crop');
    const ctx=canvas.getContext('2d');
    for(const p of parts) {
        const top=Math.max(y,p.top), end=Math.min(bottom,p.top+p.image.height);
        if(top<end) ctx.drawImage(p.image,x,top-p.top,canvas.width,end-top,0,top-y,canvas.width,end-top);
    }
    if(outline) {
        ctx.strokeStyle='#087a62'; ctx.lineWidth=Math.max(2,canvas.width/250); ctx.setLineDash([6,4]);
        ctx.strokeRect(box[0]-x-2,box[1]-y-2,box[2]-box[0]+4,box[3]-box[1]+4);
    }
    return canvas;
}
async function panel(id,box,parts,token) {
    const node=byId(id); node.replaceChildren();
    if(!box || box.length!==4 || !parts.length) {
        node.append(element('p',id==='pdf'?'No mapped PDF crop for this word.':'No EPUB crop for this word.'),links(parts));
        return;
    }
    const height=Math.max(12,box[3]-box[1]);
    const close=region(box,height*.15,height*.12), context=region(box,height*1.7,height*1.25);
    const needed=parts.filter(p=>p.top<context[3] && p.top+p.height>context[1]);
    try {
        if(!needed.length) throw Error('The saved screenshots do not cover this word.');
        const loaded=await Promise.all(needed.map(async p=>({...p,image:await load(p.src)})));
        if(token!==revision) return;
        // A missing tile inside the word would leave a misleading white strip.
        let covered=box[1];
        for(const p of loaded) {
            if(p.top<=covered+.1) covered=Math.max(covered,p.top+p.image.height);
        }
        if(covered+.1<box[3]) throw Error('The saved screenshots do not cover the complete word.');
        const detail=element('div','','detail'), surrounding=element('div','','context');
        detail.append(draw(box,close,loaded,false)); surrounding.append(draw(box,context,loaded,true));
        node.append(detail,surrounding,links(needed));
    } catch(e) { if(token===revision) node.replaceChildren(element('p',e.message),links(needed)); }
}
function selectAyah(a,w=0) {
    ayah.selectedIndex=a;
    const verse=data.verses[a];
    word.replaceChildren(...verse.locations.map(([s,e],i)=>new Option(s==null?'Extra EPUB word '+e:String(s),i)));
    word.selectedIndex=word.length ? w : -1;
    word.disabled=!word.length;
    show();
}
function neighbor(step) {
    let a=ayah.selectedIndex,w=word.selectedIndex+step;
    while(a>=0 && a<data.verses.length) {
        if(w>=0 && w<data.verses[a].locations.length) return [a,w];
        a+=step; if(a>=0 && a<data.verses.length) w=step>0?0:data.verses[a].locations.length-1;
    }
    return null;
}
function show() {
    const token=++revision, v=data.verses[ayah.selectedIndex], loc=v.locations[word.selectedIndex];
    const notes=byId('notes'); notes.replaceChildren();
    const [s,e,epub,pdf,position]=loc||[];
    const f=v.findings.find(f=>f.word===s && f.epub_word===e);
    const messages=[...data.issues.filter(msg=>{
        const m=/^(\\d+:\\d+) word (\\d+):/.exec(msg);
        return !m || (m[1]===v.ayah && Number(m[2])===s);
    }),...v.issues.filter(msg=>{
        const m=/^Word (\\d+):/.exec(msg); return !m || Number(m[1])===e;
    })];
    if(f) {
        if(f.expected!==f.observed) messages.push('Source: '+(f.expected||'—')+' · EPUB: '+(f.observed||'—'));
        for(const [name,part] of [['Font template',f.template],['PDF pixels',f.pdf]]) {
            if(part) messages.push(name+': '+(part.diagnostic||part.status));
        }
    }
    const status=!loc?'No indexed words':f || messages.length?'Needs review':'No recorded finding';
    byId('status').textContent=status+(position?' · PDF location: '+position:'')+(loc && s!==e?' · EPUB word: '+(e??'missing'):'');
    for(const msg of messages) notes.append(element('li',msg));
    byId('prev').disabled=!neighbor(-1); byId('next').disabled=!neighbor(1);
    const tiles=v.screens.map(([src,top])=>({src,top:top*data.scale,height:data.tileHeight*data.scale,
                                             label:'Full EPUB tile · y '+top}));
    panel('epub',epub?.map(x=>x*data.scale),tiles,token);
    panel('pdf',pdf,data.reference?[{src:data.reference,top:0,height:Infinity,label:'Full reference folio'}]:[],token);
}
for(const v of data.verses) ayah.add(new Option(v.ayah));
ayah.onchange=()=>selectAyah(ayah.selectedIndex); word.onchange=show;
for(const [id,step] of [['prev',-1],['next',1]]) byId(id).onclick=()=>{const n=neighbor(step); if(n) selectAyah(...n);};
if(data.verses.length) {
    const params=new URLSearchParams(location.search);
    const a=Math.max(0,data.verses.findIndex(v=>v.ayah===params.get('ayah')));
    const w=Math.max(0,data.verses[a].locations.findIndex(loc=>loc[0]===Number(params.get('word'))));
    selectAyah(a,w);
}
</script></html>"""


def write_word_inspector(folder, scale, tile_height):
    """Build words.html using coordinates and relative PNG links from this folio."""
    folder = Path(folder)
    folio = json.loads((folder / "folio.json").read_text(encoding="utf-8"))
    verses = []
    for ayah in folio["ayahs"]:
        screens = []
        for name in ayah["screens"]:
            match = re.fullmatch(r"s\d{3}-y(\d+)\.png", name)
            if not match:
                raise ValueError(f"Unknown screenshot filename: {name}")
            screens.append((name, int(match[1])))
        verses.append({"ayah": ayah["ayah"], "locations": ayah["locations"],
                       "issues": ayah["issues"], "findings": ayah["findings"],
                       "screens": sorted(screens, key=lambda screen: screen[1])})
    payload = {"scale": scale, "tileHeight": tile_height, "verses": verses,
               "issues": folio["issues"], "reference": folio["reference_image"]}
    # Escaping the opening angle prevents source text from terminating the JSON element.
    encoded = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
    html = PAGE.replace("__FOLIO__", str(folio["summary"]["folio"])).replace("__DATA__", encoded)
    path = folder / "words.html"
    path.write_text(html, encoding="utf-8")
    return path
