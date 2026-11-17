"""Local-only field review UI for ProofRelay extracted document data."""

REVIEW_PAGE = r"""
<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>ProofRelay — Human Verification</title>
<style>
:root{color-scheme:dark;font-family:Inter,system-ui,sans-serif}
body{margin:0;background:#10151e;color:#eef3fb}
main{max-width:1100px;margin:32px auto;padding:22px}
header{display:flex;align-items:center;gap:14px;margin-bottom:20px}
.mark{width:42px;height:42px;border-radius:13px;background:#1e5db4;display:grid;place-items:center;font-weight:800;font-size:20px}
h1{font-size:25px;margin:0}h2{font-size:18px;margin:0 0 10px}
p{color:#aab8cb;line-height:1.5}
.panel{background:#192231;border:1px solid #31435b;border-radius:16px;padding:20px;margin:16px 0}
.notice{border-left:4px solid #d8a34d;background:#2a241b;padding:12px 14px;border-radius:8px;color:#f2d8a6}
.meta{display:grid;grid-template-columns:repeat(auto-fit,minmax(180px,1fr));gap:10px}
.meta>div{background:#101925;border:1px solid #2c3b50;border-radius:10px;padding:12px}
.k{font-size:12px;color:#91a4bf;text-transform:uppercase;letter-spacing:.05em}
.v{margin-top:5px;overflow-wrap:anywhere}
input,textarea,button{box-sizing:border-box;width:100%;border-radius:9px;padding:10px 12px;background:#0f1723;color:#eef3fb;border:1px solid #40536d;font:inherit}
textarea{min-height:65px;resize:vertical}
button{cursor:pointer;font-weight:650}
button.primary{background:#2266bf;border:0}
button.accept{background:#1d5d43;border:0}
button.reject{background:#6c3037;border:0}
button:disabled{opacity:.5;cursor:wait}
label{display:block;color:#b7c6d8;font-size:13px;margin:12px 0 6px}
.field{background:#121b28;border:1px solid #31435b;border-radius:13px;padding:16px;margin:14px 0}
.field-head{display:flex;justify-content:space-between;gap:12px;align-items:center}
.field-title{font-size:16px;font-weight:700}
.pill{font-size:12px;border-radius:100px;padding:5px 9px;background:#303c4e;color:#cdd8e8;white-space:nowrap}
.source{font-size:13px;color:#8db4e7;margin-top:8px}
.actions{display:grid;grid-template-columns:repeat(3,1fr);gap:9px;margin-top:12px}
.small{font-size:12px;color:#91a4bf}
#message{white-space:pre-wrap;margin-top:12px}
a{color:#8dbbff}
@media(max-width:650px){main{padding:14px}.actions{grid-template-columns:1fr}.field-head{align-items:flex-start;flex-direction:column}}
</style>
</head>
<body>
<main id="app">
<header><div class="mark">P</div><div><h1>Human Verification</h1><div class="small">ProofRelay · Local prototype review console</div></div></header>
<div class="notice"><strong>Review required.</strong> Gemini extraction is provisional. Compare every value with the original source before deciding. A reviewer label entered here is an audit label, not verified authentication. This local-only review console must not be exposed publicly.</div>
<section class="panel">
<h2>Source document</h2>
<div class="meta" id="metadata"><div>Loading document…</div></div>
<p><a id="original-link" target="_blank" rel="noopener">Open original source file</a></p>
<label for="reviewer">Reviewer label (local prototype only)</label>
<input id="reviewer" maxlength="80" placeholder="Enter your reviewer label">
<p class="small">Each decision requires a rationale. Decisions are appended to the audit trail. Accepting a field does not authenticate the issuer, certify document authenticity, or approve the case.</p>
</section>
<section class="panel">
<h2>Extraction warnings</h2>
<div id="warnings" class="small">Loading validation warnings…</div>
</section>
<section class="panel">
<h2>Extracted fields</h2>
<p>Review one field at a time. “Accept” retains the extracted value; “Correct” stores your edited value; “Reject” marks the extraction unusable.</p>
<div id="fields">Loading fields…</div>
<div id="message" role="status"></div>
</section>
<section class="panel">
<h2>Review history</h2>
<div id="history" class="small">Loading history…</div>
</section>
</main>
<script>
const root=document.getElementById('app');
const parts=location.pathname.split('/').filter(Boolean);
const caseId=decodeURIComponent(parts[1]||'');
const documentId=decodeURIComponent(parts[3]||'');
const base='/cases/'+encodeURIComponent(caseId)+'/documents/'+encodeURIComponent(documentId);
const message=document.getElementById('message');
function el(tag, cls, value){const n=document.createElement(tag);if(cls)n.className=cls;if(value!==undefined)n.textContent=value;return n;}
function showMessage(text,isError=false){message.textContent=text;message.style.color=isError?'#ff9d9d':'#9bd8b0';}
async function load(){
 const response=await fetch(base+'/review-data');
 const data=await response.json();
 if(!response.ok)throw new Error(data.detail||'Could not load review data');
 document.getElementById('metadata').replaceChildren();
 const metadata=[
  ['Case',data.case_id],['File',data.original_filename],['Document type',data.extracted_document?.document_type||'Unknown'],
  ['Extraction',data.extraction_status],['Review status',data.review_status],['SHA-256',data.sha256]
 ];
 for(const [label,value] of metadata){const card=el('div');card.append(el('div','k',label),el('div','v',String(value??'—')));document.getElementById('metadata').append(card);}
 const link=document.getElementById('original-link');link.href=base+'/download';link.textContent='Open original: '+data.original_filename;
 const warnings=document.getElementById('warnings');warnings.replaceChildren();
 if(data.validation_issues && data.validation_issues.length){
  for(const issue of data.validation_issues){const row=el('p',null,'• '+issue);warnings.append(row);}
 }else{warnings.textContent='No extraction warnings were recorded. Human review is still required.';}
 const container=document.getElementById('fields');container.replaceChildren();
 if(!data.fields.length){container.append(el('p',null,'No structured fields are available. Review the original file manually; extraction may have failed.'));return;}
 for(const field of data.fields){
  const card=el('article','field');
  const head=el('div','field-head');head.append(el('div','field-title',field.field_label),el('span','pill',field.decision_status));
  card.append(head,el('div','v','Extracted value: '+field.raw_value));
  if(field.normalized_value)card.append(el('div','small','Normalized value: '+field.normalized_value));
  card.append(el('div','source','Source location: '+field.source_location));
  if(field.model_note)card.append(el('div','small','Model note: '+field.model_note));
  if(field.decision_status!=='pending'){
    card.append(el('div','small','Reviewer: '+field.reviewer_label+' · '+(field.reviewed_at||'')));
    if(field.reviewed_value!==null)card.append(el('div','small','Reviewed value: '+field.reviewed_value));
    card.append(el('div','small','Rationale: '+field.rationale));
  }
  const corrected=document.createElement('input');corrected.placeholder='Corrected value (required only for Correct)';corrected.value=field.decision_status==='corrected'?(field.reviewed_value||''):'';
  const rationale=document.createElement('textarea');rationale.placeholder='Why is this value accepted, corrected or rejected? (required)';
  if(field.rationale)rationale.value=field.rationale;
  const actions=el('div','actions');
  for(const [label,decision,cls] of [['Accept','accepted','accept'],['Correct','corrected','primary'],['Reject','rejected','reject']]){
   const btn=el('button',cls,label);
   btn.addEventListener('click',()=>submitReview(field.field_key,decision,corrected.value,rationale.value,btn));
   actions.append(btn);
  }
  card.append(el('label',null,'Corrected value'),corrected,el('label',null,'Review rationale'),rationale,actions);
  container.append(card);
 }
 const hist=await fetch(base+'/review-events');const events=await hist.json();
 const history=document.getElementById('history');history.replaceChildren();
 if(!events.length)history.textContent='No human review decisions recorded yet.';
 for(const event of events){
  const item=el('p',null,event.created_at+' · '+event.reviewer_label+' · '+event.field_key+' · '+event.decision_status+' · '+event.rationale);
  history.append(item);
 }
}
async function submitReview(fieldKey,decision,value,rationale,button){
 const reviewer=document.getElementById('reviewer').value.trim();
 if(!reviewer){showMessage('Enter your reviewer label first.',true);return;}
 if(!rationale.trim()){showMessage('A rationale is required for every decision.',true);return;}
 if(decision==='corrected'&&!value.trim()){showMessage('Enter the corrected value.',true);return;}
 button.disabled=true;
 try{
  const response=await fetch(base+'/fields/'+encodeURIComponent(fieldKey)+'/review',{
   method:'PUT',headers:{'Content-Type':'application/json'},
   body:JSON.stringify({decision_status:decision,reviewed_value:decision==='corrected'?value:null,reviewer_label:reviewer,rationale})
  });
  const result=await response.json();
  if(!response.ok)throw new Error(result.detail||'Review update failed');
  showMessage('Decision saved for '+fieldKey+'. Review status: '+result.document_review_status);
  await load();
 }catch(error){showMessage(error.message,true);}
 finally{button.disabled=false;}
}
load().catch(error=>showMessage(error.message,true));
</script>
</body></html>
"""
