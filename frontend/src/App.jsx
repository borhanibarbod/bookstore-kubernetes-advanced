import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { createRoot } from 'react-dom/client';
import { AnimatePresence, MotionConfig, motion } from 'motion/react';
import NumberFlow from '@number-flow/react';
import LiquidGlass from 'liquid-glass-react';
import './styles.css';

const ease = [0.22, 1, 0.36, 1];
const spring = { type: 'spring', stiffness: 360, damping: 34, mass: .85 };
const emptyBook = { isbn:'', title:'', author:'', publisher:'', category:'', year:'', price:'', page:'' };
const PAGE_SIZE = 25;
const fields = [
  ['isbn','ISBN'], ['title','Title'], ['author','Author'], ['publisher','Publisher'],
  ['category','Category'], ['year','Year'], ['price','Price'], ['page','Pages']
];

function Icon({name,size=20}) {
  const paths = {
    book:'M4 5a3 3 0 0 1 3-3h13v17H7a3 3 0 0 0 0 6M4 5v15m0-3a3 3 0 0 1 3-3h13M8 6h8M8 9h5',
    library:'M4 4h4v16H4zM10 4h4v16h-4zM16 5l3-1 4 15-3 1z',
    layers:'m12 3 9 5-9 5-9-5 9-5Zm-9 9 9 5 9-5m-18 4 9 5 9-5',
    tag:'M3 3h8l10 10-8 8L3 11V3Zm4 4h.01',
    code:'m8 6-6 6 6 6m8-12 6 6-6 6m-3-14-2 16',
    plus:'M12 5v14M5 12h14',
    refresh:'M20 11a8 8 0 1 0-2 6m2-12v6h-6',
    search:'M20 20l-5-5M10 17a7 7 0 1 1 0-14 7 7 0 0 1 0 14z',
    x:'m6 6 12 12M18 6 6 18',
    arrow:'M9 18l6-6-6-6',
    left:'m15 6-6 6 6 6',
    shield:'M12 2 3 6v6c0 6 9 10 9 10s9-4 9-10V6l-9-4zm-4 10 3 3 5-6',
    sun:'M12 4V2m0 20v-2M4 12H2m20 0h-2M6.3 6.3 4.8 4.8m14.4 14.4-1.5-1.5m0-11.4 1.5-1.5M4.8 19.2l1.5-1.5M16 12a4 4 0 1 1-8 0 4 4 0 0 1 8 0Z',
    moon:'M20.9 13.35A9 9 0 0 1 10.65 3.1 9 9 0 1 0 20.9 13.35Z',
    edit:'m15 5 4 4M4 20l4-1L21 6l-3-3L5 16l-1 4Z',
    trash:'M3 6h18M9 6V3h6v3M6 6l1 15h10l1-15M10 10v7m4-7v7',
    check:'m5 12 4 4L19 6',
    alert:'M12 4 2 21h20L12 4Zm0 6v5m0 3h.01',
    arrowUp:'M7 17 17 7M7 7h10v10',
    lock:'M6 11h12v10H6zM8 11V8a4 4 0 0 1 8 0v3'
  };
  return <svg viewBox="0 0 24 24" width={size} height={size} fill="none" stroke="currentColor" strokeWidth="1.65" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d={paths[name]}/></svg>;
}
async function api(path,options={}) {
  const response=await fetch(path,options);
  const body=await response.json().catch(()=>({}));
  if(!response.ok)throw new Error(body.error||`Request failed (${response.status}).`);
  return body;
}
function useMotionPreference(){
  const [reduce,setReduce]=useState(()=>matchMedia('(prefers-reduced-motion: reduce)').matches);
  useEffect(()=>{
    const media=matchMedia('(prefers-reduced-motion: reduce)');
    const change=()=>setReduce(media.matches);
    media.addEventListener('change',change);change();
    return()=>media.removeEventListener('change',change);
  },[]);
  return reduce;
}
function initialTheme(){
  try { const saved=localStorage.getItem('bookstore-theme'); if(saved==='light'||saved==='dark')return saved; }catch{}
  return matchMedia('(prefers-color-scheme: dark)').matches?'dark':'light';
}
function pointerGlow(e){
  const el=e.currentTarget, r=el.getBoundingClientRect();
  el.style.setProperty('--mx',`${Math.round(e.clientX-r.left)}px`);
  el.style.setProperty('--my',`${Math.round(e.clientY-r.top)}px`);
}
function GlassNavigation({reduce}){
  const frame=useRef(null);
  return <nav ref={frame} className="glass-nav" aria-label="Main navigation">
    {!reduce&&<div className="nav-lens" aria-hidden="true">
      <LiquidGlass mouseContainer={frame} displacementScale={38} blurAmount={.28} saturation={125} aberrationIntensity={.65} elasticity={.15} cornerRadius={28} padding="0" mode="standard" style={{position:'absolute',top:'50%',left:'50%'}}><span className="lens-size"/></LiquidGlass>
    </div>}
    <a href="/" className="nav-link active" aria-current="page"><Icon name="library" size={17}/> Catalog</a>
    <a href="/docs" className="nav-link"><Icon name="code" size={17}/> API docs <Icon name="arrowUp" size={12}/></a>
  </nav>;
}
function Metric({label,value,caption,icon,tone,progress,index,reduce}){
  return <motion.div className={`metric glass-panel ${tone}`} onPointerMove={reduce?undefined:pointerGlow}
    initial={reduce?false:{opacity:0,y:12}} animate={{opacity:1,y:0}} transition={{duration:.4,delay:reduce?0:index*.075,ease}}
    whileHover={reduce?{}:{y:-3}} >
    <div className="metric-top"><span>{label}</span><span className="metric-icon"><Icon name={icon}/></span></div>
    <strong><NumberFlow value={value} animated={!reduce} transformTiming={{duration:420,easing:'cubic-bezier(.22,1,.36,1)'}} spinTiming={{duration:440,easing:'cubic-bezier(.22,1,.36,1)'}} opacityTiming={{duration:200,easing:'ease-out'}}/></strong>
    <div className="meter" aria-hidden="true"><motion.span initial={false} animate={{width:`${Math.max(0,Math.min(100,progress))}%`}} transition={{duration:reduce?0:.55,ease}}/></div>
    <small>{caption}</small>
  </motion.div>;
}
function App(){
  const reduce=useMotionPreference();
  const [theme,setTheme]=useState(initialTheme);
  const [books,setBooks]=useState([]);
  const [offset,setOffset]=useState(0);
  const [health,setHealth]=useState('checking');
  const [loading,setLoading]=useState(true);
  const [query,setQuery]=useState('');
  const [token,setToken]=useState('');
  const [editor,setEditor]=useState(null);
  const [form,setForm]=useState(emptyBook);
  const [busy,setBusy]=useState(false);
  const [notice,setNotice]=useState(null);
  const [catalogError,setCatalogError]=useState('');
  const [pendingDelete,setPendingDelete]=useState(null);
  const generation=useRef(0), titleRef=useRef(null), opener=useRef(null), dialogRef=useRef(null);
  const refresh=useCallback(async()=>{
    const id=++generation.current;setLoading(true);
    try{
      const {items}=await api(`/books?limit=${PAGE_SIZE}&offset=${offset}`);
      if(id===generation.current){setBooks(items);setCatalogError('');}
    }catch(e){if(id===generation.current){setBooks([]);setCatalogError(e.message);}}
    finally{if(id===generation.current)setLoading(false);}
  },[offset]);
  useEffect(()=>{document.documentElement.dataset.theme=theme;try{localStorage.setItem('bookstore-theme',theme)}catch{}},[theme]);
  useEffect(()=>{refresh();return()=>{generation.current+=1}},[refresh]);
  useEffect(()=>{
    let active=true;
    const poll=async()=>{try{await api('/health');if(active)setHealth('ready')}catch{if(active)setHealth('offline')}};
    poll();const id=setInterval(poll,10000);return()=>{active=false;clearInterval(id)};
  },[]);
  useEffect(()=>{if(editor)titleRef.current?.focus()},[editor]);
  const closeEditor=()=>{setEditor(null);requestAnimationFrame(()=>opener.current?.focus())};
  useEffect(()=>{
    const close=e=>{if(e.key==='Escape'&&!busy&&!pendingDelete&&editor)closeEditor()};
    window.addEventListener('keydown',close);return()=>window.removeEventListener('keydown',close);
  },[busy,pendingDelete,editor]);
  useEffect(()=>{
    const d=dialogRef.current;
    if(pendingDelete&&!d.open)d.showModal();
    else if(!pendingDelete&&d.open)d.close();
  },[pendingDelete]);
  const matches=useMemo(()=>books.filter(b=>[b.title,b.isbn,b.author,b.category].some(x=>String(x??'').toLowerCase().includes(query.toLowerCase()))),[books,query]);
  const priced=books.filter(b=>Number.isFinite(b.price)).length;
  const categories=new Set(books.map(b=>b.category).filter(Boolean)).size;
  const notify=(type,message)=>setNotice({type,message});
  const startEdit=book=>{opener.current=document.activeElement;setForm(book?{...emptyBook,...book}:{...emptyBook});setEditor(book?{isbn:book.isbn}:{isbn:null});setNotice(null)};
  const auth=()=>({'Authorization':`Bearer ${token.trim()}`,'Content-Type':'application/json'});
  const requireToken=()=>{if(!token.trim()){notify('error','Enter the generated write token to modify the catalog.');return false}return true};
  const save=async e=>{
    e.preventDefault();if(!editor||!requireToken())return;
    const data={};
    for(const [key] of fields){
      if(editor.isbn&&key==='isbn')continue;
      const value=String(form[key]??'').trim();if(!value)continue;
      data[key]=['year','price','page'].includes(key)?Number(value):value;
    }
    setBusy(true);
    try{await api(editor.isbn?`/books/${encodeURIComponent(editor.isbn)}`:'/books',{method:editor.isbn?'PATCH':'POST',headers:auth(),body:JSON.stringify(data)});
      notify('success',editor.isbn?'Book updated.':'Book added.');closeEditor();await refresh();
    }catch(e){notify('error',e.message)}finally{setBusy(false)}
  };
  const remove=async()=>{
    if(busy||!pendingDelete||!requireToken())return;
    const book=pendingDelete;setPendingDelete(null);setBusy(true);
    try{await api(`/books/${encodeURIComponent(book.isbn)}`,{method:'DELETE',headers:auth()});if(editor?.isbn===book.isbn)closeEditor();notify('success','Book deleted.');await refresh()}
    catch(e){notify('error',e.message)}finally{setBusy(false)}
  };
  const tap=reduce?{}:{scale:.96};
  return <MotionConfig reducedMotion={reduce?"always":"never"}>
    <div className="ambient" aria-hidden="true"><div/><div/></div>
    <div className="shell">
      <header className="topbar">
        <a className="brand" href="/"><span className="brand-icon"><Icon name="library" size={23}/></span><span>Bookstore<small>Catalog console</small></span></a>
        <GlassNavigation reduce={reduce}/>
        <div className="header-actions"><span className={'status '+health}><i/>{health==='ready'?'API healthy':health==='checking'?'Checking API':'API unavailable'}</span>
        <motion.button type="button" className="theme-toggle" aria-label={`Switch to ${theme==='dark'?'light':'dark'} theme`} whileTap={tap} onClick={()=>setTheme(theme==='dark'?'light':'dark')}><AnimatePresence mode="wait" initial={false}><motion.span key={theme} initial={{opacity:0,rotate:reduce?0:-45}} animate={{opacity:1,rotate:0}} exit={{opacity:0,rotate:reduce?0:45}} transition={{duration:reduce?0:.16,ease}}><Icon name={theme==='dark'?'sun':'moon'}/></motion.span></AnimatePresence></motion.button></div>
      </header>
      <main>
        <motion.section className="intro" initial={reduce?false:{opacity:0,y:9}} animate={{opacity:1,y:0}} transition={{duration:.45,ease}}>
          <div><h1>Book catalog<span>.</span></h1><p>Manage your MongoDB catalog running on Kubernetes.</p></div>
          <motion.button className="primary" whileTap={tap} whileHover={reduce?{}:{y:-2}} disabled={busy} onClick={()=>startEdit(null)}><Icon name="plus"/> Add book</motion.button>
        </motion.section>
        <section className="metrics" aria-label="Catalog summary">
          <Metric label="Records on this page" value={books.length} caption={`Page ${Math.floor(offset/PAGE_SIZE)+1} · up to ${PAGE_SIZE} records`} icon="library" tone="violet" progress={books.length/PAGE_SIZE*100} index={0} reduce={reduce}/>
          <Metric label="Categories on this page" value={categories} caption="Distinct categories in loaded records" icon="layers" tone="cyan" progress={books.length?categories/books.length*100:0} index={1} reduce={reduce}/>
          <Metric label="Priced records" value={priced} caption={`${books.length?Math.round(priced/books.length*100):0}% of loaded records`} icon="tag" tone="amber" progress={books.length?priced/books.length*100:0} index={2} reduce={reduce}/>
        </section>
        <section className="access glass-panel"><div className="access-copy"><span className="access-icon"><Icon name="shield" size={22}/></span><div><strong>Write access</strong><span>Enter your demo token to create, edit or delete books. Stays in this tab.</span></div></div>
          <div className="token-controls"><label className="token-label"><Icon name="lock" size={17}/><span className="sr-only">API write token</span><input type="password" value={token} onChange={e=>setToken(e.target.value)} placeholder="Enter bearer token" autoComplete="off" spellCheck={false}/></label>{token&&<button className="icon-button" onClick={()=>setToken('')} aria-label="Clear write token"><Icon name="x" size={17}/></button>}</div>
        </section>
        <AnimatePresence initial={false}>{notice&&<motion.div role={notice.type==='error'?'alert':'status'} key={notice.message} initial={{opacity:0,y:reduce?0:-7}} animate={{opacity:1,y:0}} exit={{opacity:0}} transition={{duration:.2,ease}} className={'notice '+notice.type}><Icon name={notice.type==='error'?'alert':'check'}/><span>{notice.message}</span><button onClick={()=>setNotice(null)} aria-label="Dismiss message"><Icon name="x"/></button></motion.div>}</AnimatePresence>
        <div className={'workbench '+(editor?'editing':'')}>
          <motion.section layout={reduce?false:'position'} transition={spring} className="catalog glass-panel">
            <div className="section-head"><div><h2>Books</h2><p>Live records from the API</p></div><motion.button className="secondary" type="button" disabled={loading} whileTap={tap} onClick={refresh}><span className={loading?'spinning':''}><Icon name="refresh" size={17}/></span> Refresh</motion.button></div>
            <div className="toolbar"><label className="search"><Icon name="search" size={19}/><span className="sr-only">Filter this page</span><input value={query} onChange={e=>setQuery(e.target.value)} placeholder="Filter this page by title, ISBN…"/>{query&&<button type="button" onClick={()=>setQuery('')} aria-label="Clear filter"><Icon name="x" size={15}/></button>}</label><span>{matches.length} shown</span></div>
            <div className="table-scroll"><table role="table"><thead role="rowgroup"><tr role="row"><th role="columnheader">Title</th><th role="columnheader">ISBN</th><th role="columnheader">Category</th><th role="columnheader">Price</th><th role="columnheader">Actions</th></tr></thead><tbody role="rowgroup">
              <AnimatePresence initial={false}>{matches.map(book=><motion.tr role="row" layout={reduce?false:'position'} key={book.isbn} initial={{opacity:0}} animate={{opacity:1}} exit={{opacity:0}} transition={{layout:spring,duration:.2,ease}}><td role="cell"><div className="book-cell"><span className={`book-mark tone-${[...book.isbn].reduce((n,c)=>n+c.charCodeAt(0),0)%5}`}><Icon name="book" size={20}/></span><div><div className="book-title">{book.title}</div><small>{book.author||'—'}</small></div></div></td><td role="cell" className="mono" data-label="ISBN">{book.isbn}</td><td role="cell" data-label="Category">{book.category?<span className="category">{book.category}</span>:'—'}</td><td role="cell" className="numeric" data-label="Price">{Number.isFinite(book.price)?Number(book.price).toFixed(2):'—'}</td><td role="cell"><div className="actions"><motion.button aria-label={`Edit ${book.title}`} disabled={busy} whileTap={tap} onClick={()=>startEdit(book)}><Icon name="edit" size={15}/><span>Edit</span></motion.button><motion.button aria-label={`Delete ${book.title}`} disabled={busy} className="delete" whileTap={tap} onClick={()=>{if(requireToken())setPendingDelete(book)}}><Icon name="trash" size={15}/><span>Delete</span></motion.button></div></td></motion.tr>)}</AnimatePresence>
            </tbody></table></div>
            {catalogError?<div className="empty error" role="alert">{catalogError}</div>:loading?<div className="empty" role="status"><span className="spinning"><Icon name="refresh"/></span>Loading catalog…</div>:matches.length===0?<div className="empty"><Icon name="book" size={30}/><strong>No matching books</strong><span>{query?'Try another filter.':'Create a book to get started.'}</span></div>:null}
            <div className="pagination"><span>Page {Math.floor(offset/PAGE_SIZE)+1}</span><div><motion.button className="secondary" whileTap={tap} disabled={!offset||loading} onClick={()=>setOffset(Math.max(0,offset-PAGE_SIZE))}><Icon name="left" size={16}/>Previous</motion.button><motion.button className="secondary" whileTap={tap} disabled={books.length<PAGE_SIZE||loading||offset>=100000} onClick={()=>setOffset(offset+PAGE_SIZE)}>Next<Icon name="arrow" size={16}/></motion.button></div></div>
          </motion.section>
          <AnimatePresence>{editor&&<motion.aside key="editor" initial={{opacity:0,x:reduce?0:18,scale:reduce?1:.98}} animate={{opacity:1,x:0,scale:1}} exit={{opacity:0,x:reduce?0:12}} transition={{duration:.33,ease}} className="editor glass-panel"><div className="section-head"><div><h2>{editor.isbn?'Edit book':'New book'}</h2><p>{editor.isbn?'ISBN is immutable.':'Title and ISBN are required.'}</p></div><button className="icon-button" aria-label="Close editor" disabled={busy} onClick={closeEditor}><Icon name="x"/></button></div><form onSubmit={save}>{fields.map(([key,label])=><label key={key}>{label}{['isbn','title'].includes(key)&&' *'}<input ref={key==='title'?titleRef:null} type={['year','price','page'].includes(key)?'number':'text'} value={form[key]??''} onChange={e=>setForm({...form,[key]:e.target.value})} disabled={busy||(key==='isbn'&&!!editor.isbn)} required={['isbn','title'].includes(key)} min={key==='price'?0:['year','page'].includes(key)?1:undefined} step={key==='price'?'any':undefined}/></label>)}<p className="form-note">{editor.isbn?'Only non-empty fields are updated.':'Optional fields can be left empty.'}</p><motion.button type="submit" whileTap={tap} className="primary full" disabled={busy}>{busy?'Saving…':editor.isbn?'Save changes':'Create book'}</motion.button></form></motion.aside>}</AnimatePresence>
        </div>
        <footer><span><span className="footer-dot"/> Flask · MongoDB · Kubernetes</span><a href="/openapi.json">OpenAPI specification <Icon name="arrowUp" size={13}/></a></footer>
      </main>
    </div>
    <dialog ref={dialogRef} className="confirm-dialog glass-panel" aria-labelledby="delete-heading" onCancel={()=>setPendingDelete(null)} onClose={()=>setPendingDelete(null)}>
      {pendingDelete&&<motion.div initial={reduce?false:{opacity:0,y:6,scale:.97}} animate={{opacity:1,y:0,scale:1}} transition={{duration:.22,ease}}><span className="danger-icon"><Icon name="trash" size={24}/></span><h2 id="delete-heading">Delete book?</h2><p>“{pendingDelete.title}” will be removed from the catalog. This cannot be undone.</p><div className="dialog-actions"><button autoFocus className="secondary" onClick={()=>setPendingDelete(null)}>Cancel</button><motion.button className="danger" whileTap={tap} onClick={remove}>Delete book</motion.button></div></motion.div>}
    </dialog>
  </MotionConfig>;
}
createRoot(document.getElementById('root')).render(<App/>);
