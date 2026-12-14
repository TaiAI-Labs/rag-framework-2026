'use strict';
// Offline review only. Verification of consent and edition is external to the form.
function buildForm(reader, digest) {
  let expected;
  const same = (a,b) => JSON.stringify(a) === JSON.stringify(b);
  const keys = (o,k) => o && typeof o==='object' && !Array.isArray(o) &&
    same(Object.keys(o).sort(),k.slice().sort());
  const choices = ['','important','other','uncertain'];
  const fresh = () => JSON.parse(JSON.stringify(expected));
  const fail = () => { throw new Error('Phiếu không đúng mã người đọc, phiên bản, danh sách mục hoặc nhãn.'); };
  function valid(data, final=false) {
    if (!expected || !keys(data,['reviews','suite_digest']) || data.suite_digest!==expected.suite_digest ||
        !Array.isArray(data.reviews) || data.reviews.length!==expected.reviews.length) fail();
    const clean = fresh();
    for (const [w,record] of clean.reviews.entries()) {
      const r=data.reviews[w];
      if (!keys(r,['work_id','review']) || record.work_id!==r.work_id ||
          !keys(r.review,['bundle_digest','reviewer_id','labels']) ||
          record.review.reviewer_id!==r.review.reviewer_id ||
          record.review.bundle_digest!==r.review.bundle_digest ||
          !keys(r.review.labels,Object.keys(record.review.labels))) fail();
      for (const id of Object.keys(record.review.labels)) {
        const v=r.review.labels[id];
        if (!choices.includes(v) || (final && !v)) fail();
        record.review.labels[id]=v;
      }
    }
    return clean;
  }
  async function loadBytes(bytes) {
    if (!globalThis.crypto?.subtle) throw new Error('Cần WebCrypto. Mở tệp HTML trực tiếp bằng Edge hoặc Chrome bản mới và giữ máy ngoại tuyến.');
    const sha=await globalThis.crypto.subtle.digest('SHA-256',bytes);
    const token=Array.from(new Uint8Array(sha),n=>n.toString(16).padStart(2,'0')).join('');
    if (token!==digest) throw new Error('Sai tệp nguồn hoặc tệp đã thay đổi. Cần đúng bundle.json do người điều phối cung cấp.');
    const data=JSON.parse(new TextDecoder('utf-8',{fatal:true}).decode(bytes));
    if (data.schema!=='real-book-suite-v1') fail();
    const rows=[], chapters=[], reviews=[];
    for (const [w,rec] of data.works.entries()) {
      const book=rec.bundle, ids=[];
      for (const chapter of book.chapters) {
        const ref=chapters.length;
        chapters.push({at:rows.length,title:(w+1)+' · '+book.work.title+' / '+chapter.key+' · '+chapter.title,
                       text:chapter.text,key:chapter.key, count:chapter.sentences.length});
        for (const {id,text} of chapter.sentences) {
          ids.push(id); rows.push({w,id,ref,text});
        }
      }
      if (new Set(ids).size!==ids.length) fail();
      reviews.push({work_id:book.work.work_id,review:{
        reviewer_id:reader,bundle_digest:book.digest,labels:Object.fromEntries(ids.map(id=>[id,'']))
      }});
    }
    if (!rows.length || data.counts.sentences!==rows.length) fail();
    expected={suite_digest:data.digest,reviews};
    return {rows,chapters};
  }
  const count = (data) => data.reviews.reduce((s,r)=>s+Object.values(r.review.labels).filter(Boolean).length,0);
  function nextBlank(data,rows,i) {
    for (let step=1;step<=rows.length;++step) {
      const index=(i+step)%rows.length, item=rows[index];
      if (data.reviews[item.w].review.labels[item.id]==='') return index;
    }
    return -1;
  }
  return {fresh,valid,loadBytes,count,nextBlank};
}
if (typeof module !== 'undefined') module.exports=buildForm;
