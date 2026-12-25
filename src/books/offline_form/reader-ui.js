(() => {
  const $=id=>document.getElementById(id);
  const reader='__READER__', form=buildForm(reader,'__SHA__');
  let data, rows=[], chapters=[], at=0, dirty=false;
  const say=(s,error=false)=>{ $('notice').textContent=s; $('notice').className=error?'issue':''; };
  const options=[...document.querySelectorAll('[data-choice]')];
  const labels=()=>data.reviews[rows[at].w].review.labels;
  function draw(index) {
    at=Math.min(rows.length-1, Math.max(index,0));
    const item=rows[at], ch=chapters[item.ref], n=form.count(data);
    $('progress').value=n;
    $('progress').max=rows.length;
    $('counter').textContent=n+' / '+rows.length+' đã đọc';
    $('chapter').value=String(item.ref);
    $('number').value=String(at+1);
    $('position').textContent=data.reviews[item.w].work_id+'  ·  '+ch.key+'  ·  '+item.id+'  ·  '+(at-ch.at+1)+' / '+ch.count;
    $('previousText').textContent=rows[at-1]?.ref===item.ref?rows[at-1].text:'Đầu đoạn trích';
    $('text').textContent=item.text;
    $('nextText').textContent=rows[at+1]?.ref===item.ref?rows[at+1].text:'Cuối đoạn trích';
    if ($('whole').textContent!==ch.text) {
      $('whole').textContent=ch.text;
      $('context').open=false;
    }
    for (const b of options) b.setAttribute('aria-pressed',String(labels()[item.id]===b.dataset.choice));
    $('prev').disabled=at===0; $('next').disabled=at===rows.length-1;
    $('final').disabled=n!==rows.length;
    $('blank').disabled=n===rows.length;
    $('state').textContent=n===rows.length?'Đã đủ mục. Kiểm tra lại trước khi xuất phiếu.':'Còn '+(rows.length-n)+' mục trống.';
    $('marker').hidden=Array.from(item.text).length>=5;
    $('saveState').textContent=dirty?'Có thay đổi trong bộ nhớ. Hãy lưu nháp.':'Không tự động lưu.';
  }
  function change(choice) {
    if (choice!==labels()[rows[at].id]) {
      labels()[rows[at].id]=choice; dirty=true; $('saved').hidden=true; say('');
    }
    draw(at);
  }
  function advance() {
    const dest=form.nextBlank(data,rows,at);
    if (dest!==-1) draw(dest);
  }
  $('ready').onchange=()=>{ $('bundle').disabled=!$('ready').checked; };
  $('bundle').onchange=async e=>{
    const f=e.target.files[0];
    if (!f || !$('ready').checked || rows.length) return;
    e.target.value=''; e.target.disabled=true; $('ready').disabled=true;
    try {
      if(f.size>__MAX_BYTES__) throw new Error('Tệp quá lớn.');
      const source=await form.loadBytes(await f.arrayBuffer());
      data=form.fresh();
      rows=source.rows; chapters=source.chapters;
      for(const [j,ch] of chapters.entries()) $('chapter').add(new Option(ch.title,String(j)));
      $('number').max=String(rows.length);
      $('entry').hidden=true; $('review').hidden=false;
      say('Đã kiểm tra nguồn. Có thể mở bản nháp của riêng bạn.'); draw(0);
    } catch(err) {
      $('ready').disabled=false; e.target.disabled=false;
      say(err.message,true);
    }
  };
  $('resume').onchange=async e=>{
    const f=e.target.files[0];
    if(!f || !rows.length) return;
    e.target.value=''; $('workspace').disabled=true;
    try {
      if(f.size>__MAX_BYTES__) throw new Error();
      const draft=form.valid(JSON.parse(await f.text()));
      if ((dirty || form.count(data)>0) && !confirm('Thay các lựa chọn đang mở bằng bản nháp này?')) return;
      data=draft; dirty=false; $('saved').hidden=true;
      draw(Math.max(0,form.nextBlank(data,rows,-1)));
      say('Đã mở phiếu của bạn.');
    } catch(err) { say('Không mở được bản nháp. Kiểm tra mã người đọc, nguồn, loại tệp và các nhãn. Lựa chọn đang mở được giữ nguyên.',true); }
    finally { $('workspace').disabled=false; }
  };
  function save(final) {
    try {
      const checked=form.valid(data,final);
      const blob=new Blob([JSON.stringify(checked,null,2)+'\n'],{type:'application/json;charset=utf-8'});
      const a=document.createElement('a'),url=URL.createObjectURL(blob);
      a.href=url; a.download=reader+(final?'-hoan-tat':'-nhap')+'.json';
      document.body.append(a); a.click(); a.remove(); setTimeout(()=>URL.revokeObjectURL(url),60000);
      say('Đã yêu cầu tải '+a.download+'. Kiểm tra tệp trong thư mục riêng rồi bấm “Đã kiểm tra tệp”.');
      $('saved').hidden=false;
    } catch { say('Chưa thể xuất. Hãy kiểm tra các mục trống và quyền lưu tệp.',true); }
  }
  $('saved').onclick=()=>{ dirty=false; $('saved').hidden=true; $('saveState').textContent='Bạn đã xác nhận bản lưu.'; };
  for (const b of options) b.onclick=()=>change(b.dataset.choice);
  $('clear').onclick=()=>change('');
  $('next').onclick=()=>draw(at+1);
  $('prev').onclick=()=>draw(at-1);
  $('blank').onclick=advance;
  $('chapter').onchange=e=>{
    const chapter=chapters[Number(e.target.value)];
    if (chapter) draw(chapter.at);
  };
  $('go').onclick=()=>{const n=$('number').valueAsNumber; if (Number.isInteger(n)&&n>=1&&n<=rows.length) draw(n-1); else say('Nhập số mục từ 1 đến '+rows.length+'.',true);};
  $('draft').onclick=()=>save(false); $('final').onclick=()=>save(true);
  addEventListener('beforeunload',e=>{ if (dirty) {e.preventDefault(); e.returnValue=true;} });
  addEventListener('keydown',e=>{
    if (!rows.length || $('workspace').disabled || e.repeat || e.ctrlKey || e.altKey || e.metaKey ||
        e.target.closest('input,select,textarea,summary')) return;
    if (e.key==='ArrowRight') draw(at+1);
    else if (e.key==='ArrowLeft') draw(at-1);
    else if (['1','2','3'].includes(e.key)) change(options[Number(e.key)-1].dataset.choice);
    else if (e.key==='0') change('');
    else if (e.key.toLowerCase()==='n') advance();
    else return;
    e.preventDefault();
  });
})();
