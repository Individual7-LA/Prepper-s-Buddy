const fs=require('fs'), path=require('path');
const phone=process.argv[2];
global.window={fetch:null, location:{href:'http://x/'}};
global.location=window.location;
global.navigator={};
global.fetch=async (u)=>({json: async()=>JSON.parse(fs.readFileSync(path.join(phone,u)))});
window.fetch=global.fetch;
global.sessionStorage={getItem(){},setItem(){}};
global.localStorage={getItem(){},setItem(){}};
eval(fs.readFileSync(path.join(phone,'engine.js'),'utf8'));
(async()=>{
  const B=window.BuddySearch; const s=await B.getSafety();
  const inp=JSON.parse(fs.readFileSync(0,'utf8'));
  const out={cards:inp.questions.map(q=>{const r=B.pickCard(s,q,[]);return [r.card?r.card.title:null,r.extra.length,r.questions.length]}),
             danger:inp.sentences.map(x=>B.isDangerous(s,x)),
             support:(inp.grounding||[]).map(([g,q,x])=>new B.Grounding(s,g,q).supports(x)),
             streams:(inp.streams||[]).map(([g,q,text])=>{const st=new B.SafeStream(s,2,'',g,q);let o='';for(const ch of text.match(/.{1,7}/gs)||[])o+=st.feed(ch);return o+st.finish();})};
  console.log(JSON.stringify(out));
})();
