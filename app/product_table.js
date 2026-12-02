export default function({data,parentElement,setStateValue}) {
  const root = parentElement.querySelector('.product-table-root');
  const oldScroll = root.querySelector('.pt-scroll');
  const top = oldScroll?.scrollTop || 0;
  const left = oldScroll?.scrollLeft || 0;
  const viewport = document.createElement('div'); viewport.className = 'pt-scroll';
  const table = document.createElement('table'); table.setAttribute('aria-label','Products to check');
  const head = table.createTHead().insertRow();
  const selectHead = document.createElement('th'); selectHead.scope='col'; selectHead.setAttribute('aria-label','Select product'); head.append(selectHead);
  for (const label of data.columns) { const th=document.createElement('th'); th.scope='col'; th.textContent=label; head.append(th); }
  const body=table.createTBody();
  const radios=[];
  const choose=(id)=>{
    for(const radio of radios){radio.checked=radio.value===id;radio.closest('tr').setAttribute('aria-selected',String(radio.checked));}
    setStateValue('selected_parent',id);
  };
  const rowHeight=44;
  let lastStart=-1;
  const namePositions = root._namePositions || new Map(); root._namePositions = namePositions;
  const renderWindow = () => {
  const start=Math.max(0,Math.floor(viewport.scrollTop/rowHeight)-8);
  if(start===lastStart)return;lastStart=start;
  const end=Math.min(data.rows.length,start+32);
  body.replaceChildren();radios.length=0;
  const spacer=(height)=>{if(!height)return;const tr=body.insertRow();tr.setAttribute('aria-hidden','true');const td=tr.insertCell();td.colSpan=data.columns.length+1;td.style.cssText=`height:${height}px;padding:0;border:0;`;};
  spacer(start*rowHeight);
  for(const row of data.rows.slice(start,end)){
    const tr=body.insertRow();tr.setAttribute('aria-selected',String(row['Product ID']===data.selected));
    const cell=tr.insertCell();const radio=document.createElement('input');radio.type='checkbox';radio.name='product-selection';radio.value=row['Product ID'];radio.checked=radio.value===data.selected;radio.setAttribute('aria-label','Select '+row.Product);cell.append(radio);radios.push(radio);
    radio.addEventListener('change',()=>choose(radio.checked?radio.value:null));
    tr.addEventListener('click',e=>{if(!e.target.closest('.pt-name')&&e.target!==radio)choose(radio.checked?null:radio.value);});
    for(const label of data.columns){
      const td=tr.insertCell();
      if(label==='Product'){
        const name=document.createElement('div');name.className='pt-name';name.tabIndex=0;name.setAttribute('role','region');name.setAttribute('aria-label','Product name: '+row.Product);name.title=row.Product+'\nAmazon Parent ASIN: '+row['Product ID'];
        const text=document.createElement('span');text.textContent=row.Product;name.append(text);td.append(name);name.scrollLeft=namePositions.get(row['Product ID'])||0;name.addEventListener('scroll',()=>namePositions.set(row['Product ID'],name.scrollLeft));
        name.addEventListener('click',e=>e.stopPropagation());
        name.addEventListener('wheel',e=>{
          if(e.ctrlKey||e.metaKey)return;
          const delta=Math.abs(e.deltaX)>Math.abs(e.deltaY)?e.deltaX:e.deltaY;
          const before=name.scrollLeft;
          if(!delta || name.scrollWidth<=name.clientWidth)return;
          const scale=e.deltaMode===1?18:e.deltaMode===2?name.clientWidth:1;
          name.scrollLeft+=delta*scale;
          if(name.scrollLeft!==before){e.preventDefault();e.stopPropagation();}
        },{passive:false});
        let drag=null;
        name.addEventListener('pointerdown',e=>{if(e.pointerType==='mouse'&&e.button===0)drag={x:e.clientX,start:name.scrollLeft,id:e.pointerId,moved:false};});
        name.addEventListener('pointermove',e=>{if(!drag)return;const dx=e.clientX-drag.x;if(Math.abs(dx)>4){drag.moved=true;name.setPointerCapture(drag.id);text.style.userSelect='none';name.scrollLeft=drag.start-dx;e.preventDefault();}});
        const end=()=>{if(drag&&name.hasPointerCapture(drag.id))name.releasePointerCapture(drag.id);drag=null;text.style.userSelect='text';};
        name.addEventListener('pointerup',end);name.addEventListener('pointercancel',end);
      }else if(label==='Priority'){
        const badge=document.createElement('span');badge.className='pt-priority';badge.dataset.level=String(row[label]);badge.textContent=String(row[label]);td.append(badge);
      }else td.textContent=row[label]==null?'N/A':String(row[label]);
    }
  }
  spacer((data.rows.length-end)*rowHeight);
  };
  table.setAttribute('aria-rowcount',String(data.rows.length+1));
  viewport.append(table);root.replaceChildren(viewport);viewport.scrollTop=top;viewport.scrollLeft=left;
  renderWindow();
  let frame=0;
  viewport.addEventListener('scroll',()=>{if(!frame)frame=requestAnimationFrame(()=>{frame=0;renderWindow();});});
  return ()=>{if(frame)cancelAnimationFrame(frame);};
}
