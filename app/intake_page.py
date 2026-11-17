"""Minimal local-only upload page for the ProofRelay document-intake API."""

from fastapi.responses import HTMLResponse

UPLOAD_PAGE = r"""
<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>ProofRelay — Evidence Intake</title>
<style>
:root { color-scheme: dark; font-family: Inter, system-ui, sans-serif; }
body { margin:0; background:#10151e; color:#eef3fb; }
main { max-width:850px; margin:40px auto; padding:24px; }
header { display:flex; align-items:center; gap:14px; margin-bottom:28px; }
.mark { width:42px;height:42px;border-radius:13px;background:#1e5db4;display:grid;place-items:center;font-weight:800;font-size:20px; }
h1 { margin:0; font-size:26px; } p { color:#aab8cb; line-height:1.55; }
.panel { background:#192231;border:1px solid #31435b;border-radius:18px;padding:24px; }
label { display:block;margin:16px 0 7px;font-weight:650; }
input,select,button { box-sizing:border-box;width:100%;border-radius:10px;padding:12px;background:#0f1723;color:#eef3fb;border:1px solid #40536d;font:inherit; }
input[type=file] { padding:16px; }
button { margin-top:20px;background:#2266bf;border:0;font-weight:700;cursor:pointer; }
button:disabled { opacity:.5;cursor:wait; }
.small {font-size:13px;color:#8fa2bb}
#result {white-space:pre-wrap;overflow-wrap:anywhere;background:#0d1420;border-radius:12px;padding:16px;margin-top:18px;display:none}
.warn { color:#f3c774; }
</style>
</head>
<body><main>
<header><div class="mark">P</div><div><h1>ProofRelay Evidence Intake</h1><div class="small">Local prototype · Gemini structured extraction · Human review required</div></div></header>
<div class="panel">
<p>Upload a purchase order, supplier certificate, dispatch note, goods receipt, or supporting source. ProofRelay preserves the original file, computes a SHA-256 checksum, and asks Gemini to extract fields with source locations.</p>
<p class="warn">Use synthetic or approved test documents only. Extracted values are provisional and are not accepted operational evidence until a person verifies them against the original.</p>
<form id="upload-form">
<label for="case_id">Case ID</label><input id="case_id" name="case_id" value="PR-000184" required maxlength="64">
<label for="document_type">Document type (optional hint)</label>
<select id="document_type" name="document_type">
<option value="unknown">Let Gemini classify</option><option value="purchase_order">Purchase order</option><option value="supplier_certificate">Supplier certificate</option><option value="dispatch_note">Dispatch note</option><option value="goods_receipt">Goods receipt</option><option value="other">Other supporting evidence</option>
</select>
<label for="file">Choose source file</label>
<input id="file" name="file" type="file" accept=".pdf,.xlsx,.csv,.png,.jpg,.jpeg,.webp" required>
<div class="small">PDF, XLSX, CSV, PNG, JPEG or WEBP · Maximum 15 MB</div>
<button id="submit" type="submit">Upload and extract with Gemini</button>
</form>
<pre id="result"></pre>
</div>
</main>
<script>
const form=document.getElementById('upload-form');
const result=document.getElementById('result');
const button=document.getElementById('submit');
form.addEventListener('submit',async (event)=>{
  event.preventDefault(); result.style.display='block'; result.textContent='Uploading original and running extraction…'; button.disabled=true;
  try {
    const caseId=document.getElementById('case_id').value.trim();
    const data=new FormData(); data.append('file',document.getElementById('file').files[0]); data.append('document_type',document.getElementById('document_type').value);
    const response=await fetch('/cases/'+encodeURIComponent(caseId)+'/documents',{method:'POST',body:data});
    const payload=await response.json(); result.textContent=JSON.stringify(payload,null,2);
    if(!response.ok) result.textContent='Upload failed ('+response.status+')\n'+result.textContent;
    if(response.ok && payload.review_url){
      const link=document.createElement('a'); link.href=payload.review_url;
      link.textContent='Open field-by-field human review'; link.target='_blank'; link.rel='noopener';
      result.after(link);
    }
  } catch(error) { result.textContent='Upload error: '+error.message; }
  finally { button.disabled=false; }
});
</script>
</body></html>
"""
