// A small stand-in for the browser, enough to run the script of the page in node: node window.js PAGE TAIL
const fs=require('fs'),html=fs.readFileSync(process.argv[2],'utf8'),tail=fs.readFileSync(process.argv[3],'utf8');
const camel=s=>s.replace(/-(\w)/g,(_,c)=>c.toUpperCase());
class Node{
  constructor(tag){this.tagName=tag.toUpperCase();this.kids=[];this.attrs={};this.parent=null;this.style={};this.hidden=this.disabled=this.checked=false;this._v='';
    this.dataset=new Proxy({},{get:(_,k)=>this.attrs['data-'+String(k).replace(/[A-Z]/g,c=>'-'+c.toLowerCase())],set:(_,k,v)=>{this.attrs['data-'+k]=String(v);return true},has:(_,k)=>('data-'+String(k)) in this.attrs});
    this.classList={list:()=>new Set(this.className.split(/\s+/).filter(Boolean)),add:(...c)=>{const s=this.classList.list();c.forEach(x=>s.add(x));this.className=[...s].join(' ')},remove:(...c)=>{const s=this.classList.list();c.forEach(x=>s.delete(x));this.className=[...s].join(' ')},contains:c=>this.classList.list().has(c),toggle:(c,on)=>{const now=on??!this.classList.contains(c);this.classList[now?'add':'remove'](c);return now}};
    for(const k of ['className','id','type','title','placeholder','dir','htmlFor','name','role','onclick','onchange','oninput','onblur','onkeydown','ontoggle','rows','open','tabIndex','inputMode','maxLength','src','alt','min','max','step','selected','scope','colSpan','for','inert','lang','controls'])this[k]=['className','id','type','title'].includes(k)?'':this[k]??null}
  get value(){return this.tagName==='SELECT'&&!this._set?(this.kids.find(k=>k.selected)||this.kids[0])?.value??'':this._v}set value(v){this._v=String(v??'');this._set=true}
  get childNodes(){return this.kids}get children(){return this.kids.filter(k=>k instanceof Node)}get childElementCount(){return this.children.length}get firstChild(){return this.kids[0]||null}get lastChild(){return this.kids.at(-1)||null}
  get parentElement(){return this.parent}get isConnected(){let e=this;while(e.parent)e=e.parent;return e===document.documentElement}
  get textContent(){return this.kids.map(k=>k instanceof Node?k.textContent:k).join('')}set textContent(t){this.kids.forEach(k=>k instanceof Node&&(k.parent=null));this.kids=t===''||t==null?[]:[String(t)]}
  get innerText(){return this.textContent}
  setAttribute(k,v){if(k==='class')this.className=String(v);else if(k==='id')this.id=String(v);this.attrs[k]=String(v)}getAttribute(k){return this.attrs[k]??null}removeAttribute(k){delete this.attrs[k]}
  append(...x){for(const k of x){if(k instanceof Node){k.remove();k.parent=this}this.kids.push(k instanceof Node?k:String(k))}}prepend(...x){const old=this.kids;this.kids=[];this.append(...x);this.kids.push(...old)}
  replaceChildren(...x){this.kids.forEach(k=>k instanceof Node&&(k.parent=null));this.kids=[];this.append(...x)}replaceWith(...x){const p=this.parent,i=p.kids.indexOf(this);x.forEach(k=>{k.remove?.();k.parent=p});p.kids.splice(i,1,...x);this.parent=null}
  remove(){if(this.parent){this.parent.kids=this.parent.kids.filter(k=>k!==this);this.parent=null}}
  *all(){for(const k of this.children){yield k;yield*k.all()}}
  one(s){const m=/^([a-z][\w-]*|\*)?((?:[#.][\w-]+|\[[^\]]+\]|:[\w-]+(?:\([^)]*\))?)*)$/i.exec(s);if(!m)throw Error('selector '+s);if(m[1]&&m[1]!=='*'&&m[1].toUpperCase()!==this.tagName)return false;
    return(m[2].match(/[#.][\w-]+|\[[^\]]+\]|:[\w-]+(?:\([^)]*\))?/g)||[]).every(p=>{if(p[0]==='#')return this.id===p.slice(1);if(p[0]==='.')return this.classList.contains(p.slice(1));if(p===':checked')return this.checked;if(p===':disabled')return this.disabled;if(p[0]===':'){const x=/^:not\((.+)\)$/.exec(p);return x?!this.one(x[1]):true}
      const [,k,v]=/^\[([\w-]+)(?:="?([^"\]]*)"?)?\]$/.exec(p),has=k==='open'?this.open?'':null:k==='id'?this.id:this.attrs[k]??null;return v===undefined?has!=null:has===v})}
  matches(s){return s.split(/,(?![^[]*\])/).some(t=>{const parts=t.trim().replace(/\s*>\s*/g,' ').split(/\s+(?![^[]*\])/);let e=this;if(!e.one(parts.pop()))return false;while(parts.length){const p=parts.pop();e=e.parent;while(e&&!e.one(p))e=e.parent;if(!e)return false}return true})}
  querySelectorAll(s){return[...this.all()].filter(e=>e.matches(s))}querySelector(s){for(const e of this.all())if(e.matches(s))return e;return null}
  closest(s){let e=this;while(e&&!e.matches(s))e=e.parent;return e}contains(x){while(x){if(x===this)return true;x=x.parent}return false}
  focus(){document.activeElement=this}blur(){}click(){if(!this.disabled)return this.onclick?.({target:this,currentTarget:this,preventDefault(){}})}scrollIntoView(){}scrollBy(){}select(){}setSelectionRange(){}addEventListener(){}showModal(){this.open=true}close(){this.open=false;this.onclose?.()}
  getBoundingClientRect(){return{left:0,top:0,right:0,bottom:0,width:0,height:0}}get offsetHeight(){return 0}get offsetWidth(){return 0}}
const document={createElement:t=>new Node(t),addEventListener(){},hasFocus:()=>true},root=new Node('html');document.documentElement=root;
// The elements that stand in the page itself, one inside the other as they are written.
{const VOID=new Set(['input','img','source','br','meta','link','path']),plain=t=>t.replace(/&amp;/g,'&').replace(/&nbsp;/g,'\u00a0').replace(/&lt;/g,'<').replace(/&gt;/g,'>'),body=html.slice(html.indexOf('<body'),html.indexOf('<script>'));let at=root,m;const re=/<(\/?)([a-z][\w-]*)([^>]*)>|([^<]+)/gi;
  while((m=re.exec(body))){if(m[4]){if(m[4].trim())at.kids.push(plain(m[4]));continue}if(m[1]){if(at.tagName===m[2].toUpperCase())at=at.parent;else throw Error(`</${m[2]}> closes <${at.tagName.toLowerCase()}>`);continue}
    const e=new Node(m[2]);for(const a of m[3].matchAll(/([\w-]+)(?:="([^"]*)")?/g)){e.setAttribute(a[1],plain(a[2]??''));if(['hidden','disabled','checked','selected','open'].includes(a[1]))e[a[1]]=true;if(['value','type','title','dir','role','name','placeholder'].includes(a[1]))e[a[1]]=a[2]}
    at.append(e);if(!VOID.has(m[2].toLowerCase())&&!m[3].endsWith('/'))at=e}
  document.body=root.children[0];document.activeElement=document.body}
document.getElementById=id=>{for(const e of root.all())if(e.id===id)return e;return null};document.querySelector=s=>root.querySelector(s);document.querySelectorAll=s=>root.querySelectorAll(s);
const calls=[],answers={},api=new Proxy({},{get:(_,n)=>async(...a)=>{calls.push([n,...a]);const r=answers[n];return typeof r==='function'?r(...a):r===undefined?'':structuredClone(r)}});
const window={pywebview:{api},addEventListener(){},matchMedia:()=>({matches:false,addEventListener(){}})};let confirms=true;
Object.assign(globalThis,{window,document,calls,answers,Node,innerWidth:1200,innerHeight:800,CSS:{escape:x=>x},addEventListener(){},dispatchEvent(){},requestAnimationFrame(){},confirm:()=>confirms});
const timers=globalThis.setTimeout;globalThis.setTimeout=(f,n)=>{const t=timers(f,Math.min(n||0,5));t.unref?.();return t};
const base={files:{},phase:'files',step:'',ready:false,problems:[],notes:[],outputs:[],kinds:{},results:[],left:[],waiting:{},sections:[],section:'',survey:'',approved:false,check:false,linking:null,folder:'',formwhy:'',getting:{state:'',done:0,all:3e9,trouble:'',alone:false},update:{version:'0',able:false,ask:false,on:false,new:'',state:''},
  hand:{papers:[],reading:null,ready:true,trouble:'',saved:'',getting:{state:'',done:0,all:1e9,trouble:''}},marking:{key:null,papers:{},suggested:[],progress:null,trouble:'',saved:''},
  sheets:{papers:[],form:null,key:[],mark:'1',marks:[],total:'0',progress:null,class:{name:'',size:0,trouble:''},saved:'',versions:false,analysis:null,offer:false},outline:null,
  exam:{files:[],troubles:[],items:[],progress:null,trouble:'',short:0,saved:{},folder:'',near:false,restored:false,unkept:false,stale:false,outcomes:{},bank:{size:0,turn:0},bubbles:0,two:false},
  own:{file:'',why:'',questions:[],paper:[],earlier:[],unread:[],progress:null,trouble:'',cover:{},open:0,for:'',total:'0'}};
const checked=(over={})=>({course:Object.fromEntries(['title','code','program','department','college','institution','academic_year','semester','instructor','coordinator','section','mastery_threshold','source'].map(k=>[k,{value:'x',source:''}]).concat([['checked',{value:'yes',source:''}]])),
  clos:[{row:2,code:'1.1',domain:'knowledge',text:'Define a table',plo:'K1',target:'75%',source:'',measured:'',unclear:''},{row:3,code:'2.1',domain:'skills',text:'Write a query',plo:'S1',target:'70%',source:'',measured:'',unclear:''}],
  assessments:[{row:2,name:'Quiz',weight:'40',counts:'',source:''},{row:3,name:'Final',weight:'60',counts:'',source:''}],
  questions:[{row:2,item:'q1',assessment:'Quiz',marks:'5',text:'What is a table?',outcome:'1.1',note:'',checked:true,source:'',odd:false},{row:3,item:'f1',assessment:'Final',marks:'10',text:'Write a join',outcome:'2.1',note:'',checked:true,source:'',odd:false}],topics:[],actions:[],last:[],usual:{},notice:'',...over});
Object.assign(globalThis,{base,checked});answers.status=()=>structuredClone(globalThis.now??base);
const script=html.slice(html.indexOf('<script>')+8,html.lastIndexOf('</script>'));
const text=e=>e.textContent.replace(/[\u2066-\u2069]/g,m=>({'\u2066':'<','\u2068':'{','\u2069':'}'})[m]);globalThis.text=text;
eval(`(async()=>{${script}\n;S={...structuredClone(base),...(globalThis.now||{})};${tail}\n})()`).then(r=>{console.log(JSON.stringify(r??null));process.exit(0)},e=>{console.error(e.stack.split('\n').slice(0,6).join('\n'));process.exit(1)});
