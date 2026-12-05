#!/usr/bin/env python3
"""Ingress UI, persistent check store, and interactive browser authentication."""
import base64
import asyncio
import copy
import json
import logging
import os
import re
import threading
import time
import uuid
from datetime import datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlparse
import pyotp
from urllib.parse import parse_qs

LOG = logging.getLogger("web_keyword_sensor.ui")


def add_relative_date_context(request, now=None):
    request = str(request or "")
    if not re.search(r"\b(?:today|tomorrow|yesterday|tonight)\b", request, re.IGNORECASE):
        return request, None
    current = now or datetime.now().astimezone()
    if current.tzinfo is None: current = current.astimezone()
    today = current.date()
    yesterday = today - timedelta(days=1)
    tomorrow = today + timedelta(days=1)
    timezone_name = current.tzname() or str(current.tzinfo)
    def label(value): return value.strftime("%A, %B %d, %Y").replace(" 0", " ")
    context = (
        f"AUTHORITATIVE DATE CONTEXT (application local timezone: {timezone_name}): "
        f"Yesterday was {label(yesterday)}; today is {label(today)}; tomorrow is {label(tomorrow)}. "
        "Resolve relative dates in USER REQUEST using these dates, not the model's current date or assumptions from the calendar."
    )
    return f"{context}\n\nUSER REQUEST:\n{request}", {
        "yesterday": yesterday.isoformat(),
        "today": today.isoformat(),
        "tomorrow": tomorrow.isoformat(),
        "timezone": timezone_name,
    }


def normalize_totp_secret(value):
    """Return a clean base32 TOTP secret, accepting what authenticator setup screens show.

    Accepts a bare secret with spaces/dashes, lowercase, or padding, or a full
    ``otpauth://`` URI.  Raises ValueError when the result is not valid base32.
    """
    secret = str(value or "").strip()
    if secret.lower().startswith("otpauth://"):
        values = parse_qs(urlparse(secret).query).get("secret")
        if not values: raise ValueError("TOTP otpauth URI does not contain a secret")
        secret = values[0]
    secret = re.sub(r"[\s-]+", "", secret).rstrip("=").upper()
    if not secret: return ""
    try: base64.b32decode(secret + "=" * (-len(secret) % 8))
    except Exception as error: raise ValueError("TOTP secret must be base32 (letters A-Z and digits 2-7), not the 6-digit code") from error
    return secret


def totp_now(secret):
    return pyotp.TOTP(normalize_totp_secret(secret)).now()

PATH = Path("/data/checks.json")
AI_PATH = Path("/data/ai-profiles.json")
AUTH_DIR = Path("/data/browser-auth")
HTML = '''<!doctype html>
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Web Keyword Sensor</title>
<style>
body{font:16px system-ui;max-width:900px;margin:2em auto;padding:0 1em;background:#fafafa;color:#263238}
.card{background:white;border:1px solid #ddd;border-radius:8px;padding:1em;margin:1em 0}
form{display:grid;grid-template-columns:repeat(auto-fit,minmax(210px,1fr));gap:12px}
label{display:flex;flex-direction:column;gap:4px;font-weight:600}input,select,button{font:inherit;padding:8px}
button{background:#1976d2;color:#fff;border:0;border-radius:4px;cursor:pointer}.small{padding:5px 14px;font-size:.9em}.delete{background:#c62828}
.days{grid-column:1/-1;display:flex;flex-wrap:wrap;gap:10px}.days label{display:block;font-weight:400}
.checkbox-label{flex-direction:row;align-items:center;gap:8px}.checkbox-label input[type=checkbox]{margin:0;padding:0}
.browser{grid-column:1/-1;border-top:1px solid #ddd;padding-top:12px}.browser img{display:block;max-width:100%;border:1px solid #777;margin-top:8px}
.hidden{display:none!important}.auth-failure{color:#c62828;font-weight:700}
.more-prompt{color:#1976d2;text-decoration:underline;cursor:pointer;margin-left:4px;border:0;background:transparent;padding:0;font-size:inherit}
.advanced-auth{grid-column:1/-1;display:grid;grid-template-columns:repeat(auto-fit,minmax(210px,1fr));gap:12px}
.advanced-link{color:#1976d2;background:transparent;border:0;padding:0;text-decoration:underline;cursor:pointer;font-size:inherit;align-self:end;text-align:left}
.feedback{margin-top:4px}.feedback button{background:transparent;border:0;padding:2px 5px;font-size:1.05em;cursor:pointer}.feedback .up{color:#198754}.feedback .down{color:#dc3545}.feedback .retest{color:#1976d2;text-decoration:underline;font-size:.9em}
.context-help{display:block;color:#c62828;font-weight:600}
.verification.verified{color:#198754;font-weight:700}.verification.failed{color:#c62828;font-weight:700}
.check-heading{display:flex;align-items:center;justify-content:space-between;gap:12px}
.check-heading h2{margin:.2em 0}
.disabled-badge{font-size:.75em;font-weight:600;color:#555;background:#eee;border-radius:999px;padding:3px 9px;vertical-align:middle}
.toggle-label{display:flex;align-items:center;gap:8px;font-size:.9em;white-space:nowrap}
.toggle-label input[type=checkbox]{appearance:none;width:2.6em;height:1.45em;margin:0;padding:0;border:0;border-radius:999px;background:#9e9e9e;position:relative;cursor:pointer;transition:background .15s}
.toggle-label input[type=checkbox]::before{content:"";position:absolute;width:1.05em;height:1.05em;top:.2em;left:.2em;border-radius:50%;background:white;transition:transform .15s}
.toggle-label input[type=checkbox]:checked{background:#1976d2}
.toggle-label input[type=checkbox]:checked::before{transform:translateX(1.15em)}
.toggle-label input[type=checkbox]:focus-visible{outline:2px solid #263238;outline-offset:2px}
</style>
<h1>Web Keyword Sensor</h1>
<p>Manage page checks. Changes are saved immediately.</p><div id="list"></div>
<div class="card"><h2>AI model integrations</h2><p>Keys are stored only in protected app storage. AI checks send page text to the selected provider.</p><div id="profiles"></div><button type="button" class="small" id="add_profile" onclick="showProfileForm()">Add</button><form id="profile_form" class="hidden"><input id="profile_id" type="hidden"><label>Name<input id="profile_name" required></label><label>Provider<select id="profile_provider"><option value="openai">OpenAI</option><option value="google">Google Gemini</option><option value="anthropic">Anthropic Claude</option></select></label><label>Model ID<input id="profile_model" placeholder="e.g. gpt-4.1-mini" required></label><label>API key<input id="profile_key" type="password" autocomplete="new-password"><small>Required for new profiles; leave blank when editing to preserve the key.</small></label><button>Save AI profile</button> <button type="button" id="test_profile" onclick="testProfile()">Test provider</button> <span id="profile_test_status"></span></form></div>
<div class="card"><h2 id="heading">Add check</h2><form id="form">
<input id="id" type="hidden"><label>Name<input id="name" required></label>
<label>URL<input id="url" type="url" required></label><label>Phrase (exact mode)<input id="phrase"></label>
<label>Entity type<select id="entity_type"><option value="binary_sensor">Binary sensor</option><option value="sensor">Sensor</option></select></label>
<label>Match mode<select id="match_mode"><option value="literal">Exact phrase</option><option value="ai_context">AI context match</option></select></label>
<label class="context hidden">AI model<select id="ai_profile_id"></select></label><label class="context hidden" style="grid-column:1/-1">What to look for<textarea id="context_prompt" rows="4" placeholder="Describe what to find and any page controls to use, e.g. select Month then click the next arrow..."></textarea><small id="context_help" class="context-help context hidden">AI could not find the information you are looking for as described here. Manually check the page where you are looking for this information, and correct the instructions as a necessary.</small><div id="context_feedback" class="context hidden feedback"><button type="button" class="up" onclick="verifyCurrent(true)" title="Verify result">👍</button><button type="button" class="down" onclick="verifyCurrent(false)" title="Result is incorrect">👎</button><button type="button" class="retest hidden" onclick="retestCurrent()">↻ Re-Test?</button></div></label>
<label>Interval<input id="interval" type="number" min="1" max="31536000" value="15" required></label>
<label>Unit<select id="unit"><option>seconds</option><option selected>minutes</option><option>hours</option><option>days</option><option>weeks</option></select></label>
<label>From<select id="time_from"></select></label><label>To<select id="time_to"></select></label>
<div class="days"><b>Days:</b><label><input class="day" value="monday" type="checkbox" checked> Mon</label>
<label><input class="day" value="tuesday" type="checkbox" checked> Tue</label><label><input class="day" value="wednesday" type="checkbox" checked> Wed</label>
<label><input class="day" value="thursday" type="checkbox" checked> Thu</label><label><input class="day" value="friday" type="checkbox" checked> Fri</label>
<label><input class="day" value="saturday" type="checkbox" checked> Sat</label><label><input class="day" value="sunday" type="checkbox" checked> Sun</label></div>
<label>Auth mode<select id="auth_mode"><option value="none" selected>None</option><option value="basic">Username/password/TOTP</option><option value="browser">Browser SSO</option></select></label>
<label class="auth-basic">Login URL (optional)<input id="login_url" type="url"></label>
<label class="auth-basic">Username<input id="username" autocomplete="username"></label><label class="auth-basic">Password<input id="password" type="password" autocomplete="current-password"></label>
<label class="auth-basic">TOTP secret<input id="totp_secret" type="password" placeholder="Optional"></label><button type="button" class="auth-basic advanced-link" onclick="showAdvanced()">Advanced</button>
<div id="advanced_auth" class="auth-basic advanced-auth hidden"><label>Username field<input id="username_field" value="username"></label><label>Password field<input id="password_field" value="password"></label><label>TOTP field<input id="totp_field" value="totp"></label><label>Login success text<input id="success_text"></label></div>
<label class="checkbox-label"><input id="case_sensitive" type="checkbox"> Case sensitive</label>
<label class="checkbox-label"><input id="verify_ssl" type="checkbox" checked> Verify TLS</label><label class="checkbox-label"><input id="enabled" type="checkbox" checked> Enabled</label>
<div><button type="submit">Save check</button> <button type="button" id="cancel" onclick="reset()" hidden>Cancel</button></div>
<div id="browser" class="browser hidden"><b>Browser SSO</b><p>Start the browser, then complete the provider login in the screenshot below.</p>
<button type="button" onclick="startBrowser()">Start browser</button> <button type="button" onclick="browserAction('finish')">Finish authentication</button>
<input id="browser_text" placeholder="Text to type"><button type="button" onclick="typeBrowser()">Type</button>
<p>Click the screenshot to click the remote page.</p><img id="browser_image" alt="Browser login screenshot"></div>
</form></div>
<script>
const ids=['name','url','phrase','entity_type','match_mode','ai_profile_id','context_prompt','interval','unit','time_from','time_to','login_url','auth_mode','username_field','password_field','totp_field','success_text','case_sensitive','verify_ssl','enabled'];
const $=x=>document.getElementById(x);let browserSession='',checkCache={},aiProfiles={};
const esc=x=>String(x).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
for(const id of ['time_from','time_to'])for(let h=0;h<24;h++){let o=document.createElement('option');o.value=String(h).padStart(2,'0')+':00';o.textContent=o.value;$(id).append(o)}
function showAuth(){let mode=$('auth_mode').value;document.querySelectorAll('.auth-basic').forEach(x=>{if(x.id!=='advanced_auth')x.classList.toggle('hidden',mode!=='basic')});if(mode!=='basic')$('advanced_auth').classList.add('hidden');$('browser').classList.toggle('hidden',mode!=='browser')}
function showAdvanced(){$('advanced_auth').classList.toggle('hidden')}
$('auth_mode').onchange=showAuth;
function showContext(){document.querySelectorAll('.context').forEach(x=>x.classList.toggle('hidden',$('match_mode').value!=='ai_context'))}
function updateContextFeedback(c){let visible=Boolean(c&&c.id&&c.match_mode==='ai_context');let verified=c&&c.verification_status==='verified';$('context_feedback').classList.toggle('hidden',!visible);$('context_help').classList.toggle('hidden',!visible||c.verification_status!=='failed');$('context_feedback').querySelector('.up').classList.toggle('hidden',!visible||verified);$('context_feedback').querySelector('.down').classList.toggle('hidden',!visible||verified);$('context_feedback').querySelector('.retest').classList.toggle('hidden',!visible)}
function verifyCurrent(value){let id=$('id').value;if(id)verifyCheck(id,value)}
function retestCurrent(){let id=$('id').value;if(id)testCheck({disabled:false},id,true)}
$('match_mode').onchange=showContext;
function schedule(c){let days=(c.days||[]).map(x=>x.slice(0,3)).join(', ')||'no days';return `${days} · ${c.time_from||'00:00'}–${c.time_to||'23:00'}`}
function dateTime(value,empty){return value?new Date(value*1000).toLocaleString():empty}
function verification(c){return c.verification_status==='verified'?'Verification: Verified':c.verification_status==='needs_retest'?'Verification: Needs re-test':''}
function promptPreview(c,expanded=false){let value=c.context_prompt||c.phrase||'';if(value.length<=250)return esc(value);return esc(expanded?value:value.slice(0,250))+'... <button type="button" class="more-prompt" data-id="'+esc(c.id)+'" data-expanded="'+expanded+'">'+(expanded?'...less':'more...')+'</button>'}
function renderPrompt(c,expanded=false){return promptPreview(c,expanded)+'<br>'+esc(c.url)+'<br><span class="'+(String(c.auth_status||'').startsWith('Authentication failed')?'auth-failure':'')+'">'+esc(c.auth_status||'Not tested')+'</span>'}
async function loadProfiles(){const x=await (await fetch('./api/ai-profiles')).json();aiProfiles=Object.fromEntries(x.map(p=>[p.id,p]));$('ai_profile_id').innerHTML=x.filter(p=>p.enabled).map(p=>`<option value="${esc(p.id)}">${esc(p.name)} (${esc(p.provider)} / ${esc(p.model)})</option>`).join('')||'<option value="">No enabled AI profiles</option>';$('profiles').innerHTML=x.map(p=>`<p>${esc(p.name)} · ${esc(p.provider)} / ${esc(p.model)} · ${p.api_key_configured?'key configured':'missing key'} <button type="button" onclick='editProfile(${JSON.stringify(p)})'>Edit</button> <button type="button" class="delete" onclick='delProfile("${esc(p.id)}")'>Delete</button></p>`).join('')||'<p>No profiles configured.</p>';showContext()}
function editProfile(p){$('profile_form').classList.remove('hidden');$('profile_id').value=p.id;$('profile_name').value=p.name;$('profile_provider').value=p.provider;$('profile_model').value=p.model;$('profile_key').value='';$('profile_test_status').textContent='';scrollTo(0,0)}
function showProfileForm(){$('profile_form').classList.remove('hidden');$('profile_id').value='';$('profile_form').reset();$('profile_id').value='';$('profile_test_status').textContent='';$('profile_name').focus()}
async function load(){await loadProfiles();const r=await fetch('./api/checks');const x=await r.json();checkCache=Object.fromEntries(x.map(c=>[c.id,c]));$('list').innerHTML=x.map(c=>{let disabled=c.enabled===false;let model=aiProfiles[c.ai_profile_id]?.model;return `<div class="card"><div class="check-heading"><h2>${esc(c.name)}${disabled?' <span class="disabled-badge">Disabled</span>':''}</h2><label class="toggle-label"><span>Enabled</span><input class="enable-check" type="checkbox" role="switch" data-id="${esc(c.id)}" aria-label="Enable ${esc(c.name)}" ${disabled?'':'checked'}></label></div><div class="check-details${disabled?' hidden':''}"><p>${esc(c.entity_type)} · ${c.match_mode==='ai_context'?'AI context'+(model?' · model '+esc(model):' · model unavailable'):'exact phrase'} · every ${c.interval} ${esc(c.unit)}</p><p>Schedule: ${esc(schedule(c))}</p><p>Last Ran: ${esc(dateTime(c.last_ran_at,'Never'))}<br>Next Run: ${esc(dateTime(c.next_run_at,'Pending first run'))}${verification(c)?'<br>'+esc(verification(c)):''}</p><p class="prompt-preview" data-id="${esc(c.id)}">${renderPrompt(c)}</p><button class="edit-check" data-id="${esc(c.id)}">Edit</button> <button class="test-check" data-id="${esc(c.id)}">Test</button> <button type="button" class="duplicate-check" data-id="${esc(c.id)}">Duplicate</button> <button class="delete delete-check" data-id="${esc(c.id)}">Delete</button><p class="test-result" id="test-${esc(c.id)}"></p><div class="feedback" id="feedback-${esc(c.id)}">${c.verification_status==='needs_retest'?feedback(c.id,true):''}</div></div></div>`}).join('')||'<p>No checks configured.</p>';document.querySelectorAll('.edit-check').forEach(b=>b.onclick=()=>edit(checkCache[b.dataset.id]));document.querySelectorAll('.test-check').forEach(b=>b.onclick=()=>testCheck(b,b.dataset.id));document.querySelectorAll('.duplicate-check').forEach(b=>b.onclick=()=>duplicateCheck(b,b.dataset.id));document.querySelectorAll('.delete-check').forEach(b=>b.onclick=()=>del(b.dataset.id));document.querySelectorAll('.enable-check').forEach(b=>b.onchange=()=>toggleCheck(b,b.dataset.id,b.checked));$('list').onclick=e=>{let f=e.target.closest('[data-feedback]');if(f){e.preventDefault();if(f.dataset.feedback==='retest')return testCheck(f,f.dataset.id,true);return verifyCheck(f.dataset.id,f.dataset.feedback==='up')}let b=e.target.closest('.more-prompt');if(!b)return;e.preventDefault();let c=checkCache[b.dataset.id];b.parentElement.innerHTML=renderPrompt(c,b.dataset.expanded!=='true')}}
function feedback(id,showRetest=false){return '<button class="up" title="Verify result" aria-label="Verify result" data-feedback="up" data-id="'+esc(id)+'">👍</button><button class="down" title="Result is incorrect" aria-label="Result is incorrect" data-feedback="down" data-id="'+esc(id)+'">👎</button><button class="retest '+(showRetest?'':'hidden')+'" data-feedback="retest" data-id="'+esc(id)+'">↻ Re-Test?</button>'}
async function verifyCheck(id,verified){let r=await fetch('./api/checks/'+encodeURIComponent(id)+'/verification',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({verified})});if(!r.ok)return;let x=await r.json();checkCache[id]=x.check;await load();updateContextFeedback(x.check)}
async function testCheck(button,id,advanced=false){button.disabled=true;let out=$('test-'+id);out.textContent=advanced?'Running advanced browser re-test...':'Running...';try{let r=await fetch('./api/checks/'+encodeURIComponent(id)+(advanced?'/retest':'/test'),{method:'POST'});let x=await r.json();if(x.ok){let reference=x.reference_date?' · Dates: today '+x.reference_date.today+', tomorrow '+x.reference_date.tomorrow+' ('+x.reference_date.timezone+')':'';let steps=Array.isArray(x.navigation)?' · Browser actions: '+x.navigation.join(' → '):'';out.textContent='Result: state='+x.state+' · matched='+x.attributes.matched+reference+steps;$('feedback-'+id).innerHTML=feedback(id,checkCache[id]?.verification_status==='needs_retest');if(advanced)updateContextFeedback({id,match_mode:'ai_context',verification_status:'needs_retest'})}else out.textContent='Test failed: '+(x.error||'unknown error')}catch(e){out.textContent='Test failed: request error'}finally{button.disabled=false}}
async function toggleCheck(input,id,enabled){input.disabled=true;try{let r=await fetch('./api/checks/'+encodeURIComponent(id)+'/enabled',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({enabled})});if(!r.ok){let x=await r.json();throw new Error(x.error||'Unable to update check')}await load()}catch(e){input.checked=!enabled;input.disabled=false;alert(e.message||'Unable to update check')}}
async function duplicateCheck(button,id){button.disabled=true;try{let r=await fetch('./api/checks/'+encodeURIComponent(id)+'/duplicate',{method:'POST'});let x=await r.json();if(!r.ok)return alert(x.error||'Unable to duplicate check');await load()}catch(e){alert('Unable to duplicate check')}finally{button.disabled=false}}
function edit(c){$('id').value=c.id;ids.forEach(k=>$(k)[$(k).type==='checkbox'?'checked':'value']=c[k]??$(k).value);$('auth_mode').value=c.auth_mode||(c.login_url?'basic':'none');$('username').value=c.username||'';$('password').value='';$('password').placeholder=c.login_configured?'******** (stored)':'Password';$('totp_secret').value='';$('advanced_auth').classList.add('hidden');document.querySelectorAll('.day').forEach(x=>x.checked=(c.days||[]).includes(x.value));$('heading').textContent='Edit check';$('cancel').hidden=false;showAuth();showContext();updateContextFeedback(c);scrollTo(0,document.body.scrollHeight)}
function reset(){$('form').reset();$('id').value='';$('time_from').value='00:00';$('time_to').value='23:00';$('auth_mode').value='none';$('match_mode').value='literal';$('password').placeholder='Password';$('advanced_auth').classList.add('hidden');document.querySelectorAll('.day').forEach(x=>x.checked=true);$('heading').textContent='Add check';$('cancel').hidden=true;showAuth();showContext();updateContextFeedback(null)}
async function del(id){if(confirm('Delete this check?')){await fetch('./api/checks/'+encodeURIComponent(id),{method:'DELETE'});load()}}
async function delProfile(id){if(confirm('Delete this AI profile?')){await fetch('./api/ai-profiles/'+encodeURIComponent(id),{method:'DELETE'});load()}}
async function testProfile(){let b=$('test_profile');b.disabled=true;$('profile_test_status').textContent='Testing...';let p={id:$('profile_id').value||undefined,name:$('profile_name').value,provider:$('profile_provider').value,model:$('profile_model').value,api_key:$('profile_key').value};try{let r=await fetch('./api/ai-profiles/test',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(p)});let x=await r.json();$('profile_test_status').textContent=r.ok?'Provider responded successfully':(x.error||'Provider test failed')}catch(e){$('profile_test_status').textContent='Provider test failed'}finally{b.disabled=false}}
$('profile_form').onsubmit=async e=>{e.preventDefault();let p={id:$('profile_id').value||undefined,name:$('profile_name').value,provider:$('profile_provider').value,model:$('profile_model').value,api_key:$('profile_key').value};let r=await fetch('./api/ai-profiles',{method:p.id?'PUT':'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(p)});let x=await r.json();if(!r.ok)return alert(x.error||'Unable to save profile');$('profile_form').reset();$('profile_form').classList.add('hidden');load()}
$('form').onsubmit=async e=>{e.preventDefault();let c=Object.fromEntries(ids.map(k=>[k,$(k).type==='checkbox'?$(k).checked:$(k).value]));c.id=$('id').value||undefined;c.username=$('username').value;c.password=$('password').value;c.totp_secret=$('totp_secret').value;c.days=[...document.querySelectorAll('.day:checked')].map(x=>x.value);let saved=await (await fetch('./api/checks',{method:c.id?'PUT':'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(c)})).json();if(c.auth_mode==='browser'&&c.login_url){edit(saved);$('id').value=saved.id;$('auth_mode').value='browser';showAuth()}else reset();load()};
async function browserAction(action,body={}){if(!browserSession)return alert('Start the browser first');let r=await fetch('./api/auth/'+browserSession+'/'+action,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});let x=await r.json();if(!r.ok)return alert(x.error||'Browser action failed');if(x.image)$('browser_image').src='data:image/png;base64,'+x.image;load()}
async function startBrowser(){let r=await fetch('./api/auth/start',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({id:$('id').value})});let x=await r.json();if(!r.ok)return alert(x.error||'Unable to start browser');browserSession=x.session;$('browser_image').src='data:image/png;base64,'+x.image}
function typeBrowser(){browserAction('type',{text:$('browser_text').value})}
$('browser_image').onclick=e=>{let r=$('browser_image').getBoundingClientRect();browserAction('click',{x:e.clientX-r.left,y:e.clientY-r.top,scale:$('browser_image').naturalWidth/r.width})};reset();load();
function showAttention(){document.querySelectorAll('#list .card').forEach(card=>{let id=card.querySelector('.test-check')?.dataset.id;let title=card.querySelector('h2');if(!title||!id)return;let badge=title.querySelector('.needs-attention');if(checkCache[id]?.needs_attention&&!badge){badge=document.createElement('span');badge.className='auth-failure needs-attention';badge.style.cssText='font-size:.55em;margin-left:10px';badge.textContent='Needs Attention';title.append(badge)}else if(!checkCache[id]?.needs_attention&&badge)badge.remove()})}
function styleVerification(){document.querySelectorAll('#list .card p').forEach(p=>{if(p.dataset.verificationStyled)return;let text=p.textContent;if(text.includes('Verification: Verified')||text.includes('Verification: Failed')||text.includes('Verification: Needs re-test')){p.innerHTML=p.innerHTML.replace('Verification: Verified','<span class="verification verified">Verification: Verified</span>').replace('Verification: Failed','<span class="verification failed">Verification: Failed</span>').replace('Verification: Needs re-test','<span class="verification failed">Verification: Needs re-test</span>');p.dataset.verificationStyled='true'}})}
new MutationObserver(()=>{showAttention();styleVerification()}).observe($('list'),{childList:true,subtree:true});
</script>'''

class CheckStore:
    def __init__(self, initial):
        os.umask(0o077)
        self.lock = threading.RLock()
        try: self.checks = json.loads(PATH.read_text())
        except (FileNotFoundError, OSError, json.JSONDecodeError): self.checks = initial; self.save()
    def save(self):
        temporary = PATH.with_suffix(".json.tmp")
        temporary.write_text(json.dumps(self.checks, indent=2) + "\n", encoding="utf-8")
        temporary.chmod(0o600)
        os.replace(temporary, PATH)
    def get(self):
        with self.lock:
            result = []
            for check in self.checks:
                item = dict(check); item["login_configured"] = bool(item.get("username") and item.get("password"))
                item["username"] = item.get("username", ""); item["password"] = ""; item["totp_secret"] = ""; result.append(item)
            return result
    def get_runtime(self):
        with self.lock: return [dict(x) for x in self.checks]
    def put(self, check):
        with self.lock:
            if not isinstance(check, dict): raise ValueError("check must be an object")
            check.setdefault("id", uuid.uuid4().hex)
            old = next((x for x in self.checks if x.get("id") == check.get("id")), {})
            for secret in ("username", "password", "totp_secret"):
                if not check.get(secret): check[secret] = old.get(secret, "")
            if check.get("totp_secret") and check["totp_secret"] != old.get("totp_secret"): check["totp_secret"] = normalize_totp_secret(check["totp_secret"])
            if any(check.get(key) != old.get(key) for key in ("username_field", "password_field", "totp_field", "login_url")):
                check.pop("auth_retry_done", None)
            if not check.get("name") or not check.get("url") or (not check.get("phrase") and not (check.get("match_mode") == "ai_context" and check.get("context_prompt"))):
                raise ValueError("name, URL, and phrase or AI request are required")
            replacing = any(x.get("id") == check.get("id") for x in self.checks)
            if not replacing and len(self.checks) >= 100: raise ValueError("maximum of 100 checks reached")
            self.checks = [check if x.get("id") == check.get("id") else x for x in self.checks]
            if not replacing: self.checks.append(check)
            self.save()
    def duplicate(self, ident):
        with self.lock:
            source = next((x for x in self.checks if x.get("id") == ident), None)
            if not source: raise ValueError("check not found")
            if len(self.checks) >= 100: raise ValueError("maximum of 100 checks reached")

            source_name = str(source.get("name") or "Check").strip() or "Check"
            suffixed = re.fullmatch(r"(.+?)\s+(\d+)", source_name)
            base_name = suffixed.group(1).rstrip() if suffixed else source_name
            next_number = int(suffixed.group(2)) + 1 if suffixed else 2
            used_names = {str(check.get("name") or "").strip().casefold() for check in self.checks}
            suffix_pattern = re.compile(r"^" + re.escape(base_name) + r"\s+(\d+)$", re.IGNORECASE)
            for check in self.checks:
                match = suffix_pattern.fullmatch(str(check.get("name") or "").strip())
                if match: next_number = max(next_number, int(match.group(1)) + 1)
            while f"{base_name} {next_number}".casefold() in used_names:
                next_number += 1

            duplicate = copy.deepcopy(source)
            duplicate["id"] = uuid.uuid4().hex
            duplicate["name"] = f"{base_name} {next_number}"
            for key in (
                "last_ran_at", "next_run_at", "verification_status", "verified",
                "verified_at", "needs_attention", "auth_status", "auth_retry_done",
            ):
                duplicate.pop(key, None)
            self.checks.append(duplicate)
            self.save()
            return duplicate
    def delete(self, ident):
        with self.lock: self.checks = [x for x in self.checks if x.get("id") != ident]; self.save()
    def set_verification(self, ident, verified):
        with self.lock:
            check = next((x for x in self.checks if x.get("id") == ident), None)
            if not check: raise ValueError("check not found")
            check["verified"] = bool(verified)
            check["verification_status"] = "verified" if verified else "needs_retest"
            check["needs_attention"] = not bool(verified)
            check["verified_at"] = time.time()
            self.save()
            return dict(check)
    def set_enabled(self, ident, enabled):
        if not isinstance(enabled, bool): raise ValueError("enabled must be a boolean")
        with self.lock:
            check = next((x for x in self.checks if x.get("id") == ident), None)
            if not check: raise ValueError("check not found")
            check["enabled"] = enabled
            self.save()
            return dict(check)
    def update_fields(self, ident, fields):
        with self.lock:
            check = next((x for x in self.checks if x.get("id") == ident), None)
            if not check: return False
            check.update(fields)
            self.save()
            return True


class AIProfileStore:
    PROVIDERS = ("openai", "google", "anthropic")
    def __init__(self):
        self.lock = threading.RLock()
        try: self.profiles = json.loads(AI_PATH.read_text(encoding="utf-8"))
        except (FileNotFoundError, OSError, json.JSONDecodeError): self.profiles = []
        if not isinstance(self.profiles, list): self.profiles = []
        if AI_PATH.exists(): AI_PATH.chmod(0o600)
    def save(self):
        temporary = AI_PATH.with_suffix(".json.tmp")
        temporary.write_text(json.dumps(self.profiles, indent=2) + "\n", encoding="utf-8")
        temporary.chmod(0o600); os.replace(temporary, AI_PATH)
    def get_runtime(self):
        with self.lock: return [dict(x) for x in self.profiles]
    def get_public(self):
        with self.lock:
            return [{"id": x.get("id"), "name": x.get("name", x.get("id", "")), "provider": x.get("provider"), "model": x.get("model"), "enabled": x.get("enabled", True), "api_key_configured": bool(x.get("api_key"))} for x in self.profiles]
    def for_test(self, profile):
        if not isinstance(profile, dict): raise ValueError("profile must be an object")
        with self.lock:
            candidate = dict(profile)
            old = next((x for x in self.profiles if x.get("id") == candidate.get("id")), {})
            if not candidate.get("api_key"): candidate["api_key"] = old.get("api_key", "")
        provider = str(candidate.get("provider", "")).lower()
        if provider not in self.PROVIDERS: raise ValueError("unsupported AI provider")
        if not candidate.get("model"): raise ValueError("model is required")
        if not candidate.get("api_key"): raise ValueError("API key is required")
        candidate["provider"] = provider
        return candidate
    def put(self, profile):
        if not isinstance(profile, dict): raise ValueError("profile must be an object")
        with self.lock:
            ident = str(profile.get("id", "")).strip() or uuid.uuid4().hex
            if not re.fullmatch(r"[a-zA-Z0-9_-]{1,64}", ident): raise ValueError("profile ID must use letters, numbers, _ or -")
            provider = str(profile.get("provider", "")).lower()
            if provider not in self.PROVIDERS: raise ValueError("unsupported AI provider")
            model = str(profile.get("model", "")).strip()
            if not model or len(model) > 128: raise ValueError("model is required")
            old = next((x for x in self.profiles if x.get("id") == ident), {})
            profile = dict(profile); profile["id"] = ident; profile["provider"] = provider; profile["model"] = model
            if not profile.get("api_key"): profile["api_key"] = old.get("api_key", "")
            if not profile["api_key"]: raise ValueError("API key is required")
            profile["name"] = str(profile.get("name") or ident)[:80]
            profile["enabled"] = bool(profile.get("enabled", True))
            profile["endpoint"] = str(profile.get("endpoint", ""))[:256]
            replacing = any(x.get("id") == ident for x in self.profiles)
            if not replacing and len(self.profiles) >= 20: raise ValueError("maximum of 20 AI profiles reached")
            self.profiles = [profile if x.get("id") == ident else x for x in self.profiles]
            if not replacing: self.profiles.append(profile)
            self.save(); return profile
    def delete(self, ident):
        with self.lock: self.profiles = [x for x in self.profiles if x.get("id") != ident]; self.save()

class BrowserSessions:
    def __init__(self, store):
        self.store, self.sessions, self.authenticated, self.lock = store, {}, {}, threading.RLock()
        self.loop = asyncio.new_event_loop()
        self.loop_thread = threading.Thread(target=self.loop.run_forever, name="playwright-async", daemon=True)
        self.loop_thread.start()

    def _run(self, coroutine, timeout=60):
        future = asyncio.run_coroutine_threadsafe(coroutine, self.loop)
        try:
            return future.result(timeout=timeout)
        except TimeoutError:
            future.cancel()
            raise RuntimeError("browser operation timed out")

    def start(self, ident): return self._run(self._start(ident))
    async def _start(self, ident):
        check = next((x for x in self.store.get_runtime() if x.get("id") == ident), None)
        if not check or check.get("auth_mode") != "browser" or not check.get("login_url"): raise ValueError("Save a browser SSO check with a login URL first")
        # Never accumulate a browser/context for repeated authentication
        # attempts.  A check can have at most one interactive session.
        with self.lock:
            old = next((sid for sid, item in self.sessions.items() if item["check"].get("id") == ident), None)
        if old:
            with self.lock: self.authenticated.pop(ident, None)
            await self._close(old)
        try:
            from playwright.async_api import async_playwright
            pw = await async_playwright().start(); browser = await pw.chromium.launch(headless=True, executable_path=next((p for p in ("/usr/bin/chromium", "/usr/bin/chromium-browser") if os.path.exists(p)), None))
        except Exception as error: raise RuntimeError("Playwright/Chromium is unavailable: %s" % error) from error
        state_path = AUTH_DIR / f"{ident}.json"
        try:
            context = await browser.new_context(storage_state=str(state_path) if state_path.exists() else None, ignore_https_errors=not check.get("verify_ssl", True))
            page = await context.new_page(); await page.goto(check["login_url"], wait_until="domcontentloaded", timeout=30000)
        except Exception:
            await browser.close(); await pw.stop()
            raise
        sid = uuid.uuid4().hex; session = {"pw": pw, "browser": browser, "context": context, "page": page, "check": check, "lock": asyncio.Lock(), "expires": time.time() + 900}
        with self.lock: self.sessions[sid] = session
        return sid, await self.image(session)
    async def image(self, session): return base64.b64encode(await session["page"].screenshot(type="png", timeout=10000)).decode()
    def get(self, sid):
        with self.lock:
            session = self.sessions.get(sid)
            if not session: raise ValueError("Browser session expired")
            if session["expires"] < time.time():
                self.sessions.pop(sid, None)
                asyncio.create_task(self._dispose(session))
                raise ValueError("Browser session expired")
            session["expires"] = time.time() + 900; return session
    def close(self, sid):
        return self._run(self._close(sid))
    async def _close(self, sid):
        with self.lock: session = self.sessions.pop(sid, None)
        if session: await self._dispose(session)
    async def _dispose(self, session):
        for key in ("context", "browser", "pw"):
            try:
                await (session[key].close() if key != "pw" else session[key].stop())
            except Exception: pass
    async def _close_all(self):
        with self.lock: sessions = list(self.sessions.items()); self.sessions.clear(); self.authenticated.clear()
        for _, session in sessions: await self._dispose(session)
    def close_all(self):
        try: self._run(self._close_all(), timeout=15)
        except Exception: LOG.warning("Unable to close browser sessions cleanly")
        self.loop.call_soon_threadsafe(self.loop.stop)
        self.loop_thread.join(timeout=2)
    def finish(self, sid): return self._run(self._finish(sid))
    async def _finish(self, sid):
        session = self.get(sid)
        async with session["lock"]:
            response = await session["page"].goto(session["check"]["url"], wait_until="domcontentloaded", timeout=30000)
            if response and response.status >= 400: raise ValueError("browser login rejected (HTTP %s)" % response.status)
            success_text = session["check"].get("success_text")
            if success_text and success_text not in await session["page"].content(): raise ValueError("browser login success text was not found")
            AUTH_DIR.mkdir(mode=0o700, parents=True, exist_ok=True)
            state_path = AUTH_DIR / f"{session['check']['id']}.json"
            await session["page"].context.storage_state(path=str(state_path)); state_path.chmod(0o600)
            session["check"]["auth_status"] = "Browser SSO successful"; self.store.update_fields(session["check"]["id"], {"auth_status": session["check"]["auth_status"]})
            with self.lock: self.authenticated[session["check"]["id"]] = session
            return await self.image(session)
    def fetch(self, check): return self._run(self._fetch(check))
    def visual_fetch(self, check): return self._run(self._visual_fetch(check), timeout=90)
    def navigate_with_ai(self, check, profile): return self._run(self._navigate_with_ai(check, profile), timeout=180)
    def advanced_retest(self, check, profile): return self.navigate_with_ai(check, profile)
    async def _visual_fetch(self, check):
        if check.get("auth_mode", "none") == "browser":
            status, _ = await self._fetch(check)
            with self.lock: session = self.authenticated.get(check.get("id"))
            if not session: raise ValueError("browser session is unavailable")
            image = base64.b64encode(await session["page"].screenshot(type="png", timeout=10000)).decode()
            content = await session["page"].evaluate("document.body ? document.body.innerText.slice(0, 16777216) : ''")
            return status, content, image
        from playwright.async_api import async_playwright
        pw = await async_playwright().start(); browser = None; context = None
        try:
            browser = await pw.chromium.launch(headless=True, executable_path=next((p for p in ("/usr/bin/chromium", "/usr/bin/chromium-browser") if os.path.exists(p)), None))
            context = await browser.new_context(ignore_https_errors=not check.get("verify_ssl", True)); page = await context.new_page()
            response = await page.goto(check.get("login_url") or check["url"], wait_until="domcontentloaded", timeout=30000)
            if check.get("auth_mode", "none") == "basic":
                inputs = await page.locator("input").evaluate_all("""(items) => items.map((x, i) => ({i, name:x.name || '', type:(x.type || 'text').toLowerCase(), autocomplete:(x.autocomplete || '').toLowerCase()}))""")
                def pick(kind, configured):
                    for item in inputs:
                        if item["name"] == configured: return item["i"]
                    for item in inputs:
                        name = item["name"].lower()
                        if kind == "password" and item["type"] == "password": return item["i"]
                        if kind == "username" and (item["type"] == "email" or item["autocomplete"] in ("username", "email") or any(x in name for x in ("email", "user", "login"))): return item["i"]
                        if kind == "totp" and any(x in name for x in ("totp", "otp", "code", "token")): return item["i"]
                    return None
                username = pick("username", check.get("username_field", "username")); password = pick("password", check.get("password_field", "password"))
                if username is None or password is None: raise ValueError("login fields were not found in browser page")
                await page.locator("input").nth(username).fill(check["username"]); await page.locator("input").nth(password).fill(check["password"])
                if check.get("totp_secret"):
                    totp = pick("totp", check.get("totp_field", "totp"))
                    if totp is not None: await page.locator("input").nth(totp).fill(totp_now(check["totp_secret"]))
                submit = page.locator("form").first.locator("button[type=submit], input[type=submit], button").first
                if await submit.count(): await submit.click()
                else: await page.keyboard.press("Enter")
                await page.wait_for_load_state("domcontentloaded", timeout=30000)
                response = await page.goto(check["url"], wait_until="domcontentloaded", timeout=30000)
            if not response: raise ValueError("browser did not return a response")
            image = base64.b64encode(await page.screenshot(type="png", timeout=10000)).decode()
            content = await page.evaluate("document.body ? document.body.innerText.slice(0, 16777216) : ''")
            return response.status, content, image
        finally:
            if context:
                try: await context.close()
                except Exception: pass
            if browser:
                try: await browser.close()
                except Exception: pass
            await pw.stop()
    @staticmethod
    async def _navigate_page(page, check, profile):
        from ai_providers import navigate
        actions = []
        for _ in range(6):
            image = base64.b64encode(await page.screenshot(type="png", timeout=10000)).decode()
            text = await page.evaluate("document.body ? document.body.innerText.slice(0, 16777216) : ''")
            action = await asyncio.to_thread(navigate, profile, check.get("context_prompt", ""), text, image, page.url, profile.get("timeout", 45))
            actions.append(action["action"])
            if action["action"] == "done": break
            if action["action"] == "click": await page.mouse.click(action["x"], action["y"])
            elif action["action"] == "scroll": await page.mouse.wheel(0, action["amount"])
            await page.wait_for_timeout(1000)
        final = await page.screenshot(type="png", timeout=10000)
        final_text = await page.evaluate("document.body ? document.body.innerText.slice(0, 16777216) : ''")
        return final_text, base64.b64encode(final).decode(), actions
    async def _navigate_with_ai(self, check, profile):
        from playwright.async_api import async_playwright
        pw = await async_playwright().start()
        browser = None; context = None
        try:
            browser = await pw.chromium.launch(headless=True, executable_path=next((p for p in ("/usr/bin/chromium", "/usr/bin/chromium-browser") if os.path.exists(p)), None))
            auth_mode = check.get("auth_mode", "none")
            state_path = AUTH_DIR / f"{check.get('id')}.json"
            if auth_mode == "browser" and not state_path.exists():
                raise ValueError("browser SSO has not been completed")
            context_options = {"ignore_https_errors": not check.get("verify_ssl", True)}
            if auth_mode == "browser": context_options["storage_state"] = str(state_path)
            context = await browser.new_context(**context_options); page = await context.new_page()
            target = check["url"] if auth_mode == "browser" else check.get("login_url") or check["url"]
            response = await page.goto(target, wait_until="domcontentloaded", timeout=30000)
            if auth_mode == "basic":
                inputs = await page.locator("input").evaluate_all("""(items) => items.map((x, i) => ({i, name:x.name || '', type:(x.type || 'text').toLowerCase(), autocomplete:(x.autocomplete || '').toLowerCase()}))""")
                def pick(kind, configured):
                    for item in inputs:
                        if item["name"] == configured: return item["i"]
                    for item in inputs:
                        name = item["name"].lower()
                        if kind == "password" and item["type"] == "password": return item["i"]
                        if kind == "username" and (item["type"] == "email" or item["autocomplete"] in ("username", "email") or any(x in name for x in ("email", "user", "login"))): return item["i"]
                        if kind == "totp" and any(x in name for x in ("totp", "otp", "code", "token")): return item["i"]
                    return None
                username = pick("username", check.get("username_field", "username")); password = pick("password", check.get("password_field", "password"))
                if username is None or password is None: raise ValueError("login fields were not found in browser page")
                await page.locator("input").nth(username).fill(check["username"]); await page.locator("input").nth(password).fill(check["password"])
                if check.get("totp_secret"):
                    totp = pick("totp", check.get("totp_field", "totp"))
                    if totp is not None: await page.locator("input").nth(totp).fill(totp_now(check["totp_secret"]))
                submit = page.locator("form").first.locator("button[type=submit], input[type=submit], button").first
                if await submit.count(): await submit.click()
                else: await page.keyboard.press("Enter")
                try: await page.wait_for_load_state("domcontentloaded", timeout=30000)
                except Exception: pass
                response = await page.goto(check["url"], wait_until="domcontentloaded", timeout=30000)
            if not response: raise ValueError("browser did not return a response")
            final_text, final_image, actions = await self._navigate_page(page, check, profile)
            return response.status, final_text, final_image, actions
        finally:
            if context:
                try: await context.close()
                except Exception: pass
            if browser:
                try: await browser.close()
                except Exception: pass
            await pw.stop()
    async def _fetch(self, check):
        with self.lock: session = self.authenticated.get(check.get("id"))
        if session and session["expires"] < time.time():
            with self.lock: self.authenticated.pop(check.get("id"), None)
            await self._dispose(session)
            session = None
        if not session:
            state_path = AUTH_DIR / f"{check.get('id')}.json"
            if not state_path.exists(): raise ValueError("browser SSO has not been completed")
            sid, _ = await self._start(check.get("id"))
            with self.lock: session = self.sessions[sid]
            with self.lock: self.authenticated[check.get("id")] = session
        async with session["lock"]:
            response = await session["page"].goto(check["url"], wait_until="domcontentloaded", timeout=30000)
            if not response: raise ValueError("browser did not return a response")
            # Do not copy an unbounded DOM into Python.  Keyword matching only
            # needs the visible page text, capped to the same response limit as
            # regular HTTP checks.
            content = await session["page"].evaluate("document.body ? document.body.innerText.slice(0, 16777216) : ''")
            return response.status, content
    def action(self, sid, action, data): return self._run(self._action(sid, action, data))
    async def _action(self, sid, action, data):
        session = self.get(sid)
        if action == "finish": return await self._finish(sid)
        async with session["lock"]:
            if action == "click":
                scale = float(data.get("scale", 1)); await session["page"].mouse.click(float(data["x"]) * scale, float(data["y"]) * scale)
            elif action == "type": await session["page"].keyboard.type(str(data.get("text", "")))
            else: raise ValueError("Unknown browser action")
            return await self.image(session)

def notify_auth_failure(check, reason):
    check["auth_status"] = "Authentication failed: " + str(reason)
    token = os.environ.get("SUPERVISOR_TOKEN")
    if not token: return
    try:
        import requests
        requests.post("http://supervisor/core/api/services/persistent_notification/create", headers={"Authorization": "Bearer " + token}, json={"title": "Web Keyword Sensor authentication failure", "message": "Authentication failed for %s: %s" % (check.get("name", "unnamed"), reason)}, timeout=10)
    except Exception: pass

def start_server(store, browser_sessions=None, ai_profiles=None, test_check=None, retest_check=None):
    if browser_sessions is None: browser_sessions = BrowserSessions(store)
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format, *args): pass
        def body(self):
            length = int(self.headers.get("Content-Length", 0))
            if length > 1024 * 1024: raise ValueError("request body is too large")
            return json.loads(self.rfile.read(length))
        def reply(self, value, status=200):
            data = json.dumps(value).encode(); self.send_response(status); self.send_header("Content-Type", "application/json"); self.send_header("Content-Length", str(len(data))); self.end_headers(); self.wfile.write(data)
        def error(self, message, status=400): self.reply({"error": str(message)}, status)
        def do_GET(self):
            path = urlparse(self.path).path
            if path in ("/", ""):
                data = HTML.encode(); self.send_response(200); self.send_header("Content-Type", "text/html; charset=utf-8"); self.send_header("Content-Length", str(len(data))); self.end_headers(); self.wfile.write(data)
            elif path == "/api/checks": self.reply(store.get())
            elif path == "/api/ai-profiles": self.reply(ai_profiles.get_public() if ai_profiles else [])
            else: self.send_error(404)
        def do_POST(self):
            path = urlparse(self.path).path
            try:
                if path.startswith("/api/checks/") and path.endswith("/retest"):
                    ident = unquote(path[len("/api/checks/"):-len("/retest")]); self.reply(retest_check(ident) if retest_check else {"ok": False, "error": "advanced testing is unavailable"}); return
                if path.startswith("/api/checks/") and path.endswith("/verification"):
                    ident = unquote(path[len("/api/checks/"):-len("/verification")]); body = self.body(); store.set_verification(ident, body.get("verified", False)); self.reply({"ok": True, "check": next(x for x in store.get() if x.get("id") == ident)}); return
                if path.startswith("/api/checks/") and path.endswith("/enabled"):
                    ident = unquote(path[len("/api/checks/"):-len("/enabled")]); body = self.body(); store.set_enabled(ident, body.get("enabled")); self.reply({"ok": True, "check": next(x for x in store.get() if x.get("id") == ident)}); return
                if path.startswith("/api/checks/") and path.endswith("/duplicate"):
                    ident = unquote(path[len("/api/checks/"):-len("/duplicate")]); duplicate = store.duplicate(ident); safe = next(x for x in store.get() if x.get("id") == duplicate["id"]); self.reply(safe, 201); return
                if path.startswith("/api/checks/") and path.endswith("/test"):
                    ident = unquote(path[len("/api/checks/"):-len("/test")]); self.reply(test_check(ident) if test_check else {"ok": False, "error": "check testing is unavailable"}); return
                if path == "/api/checks":
                    check = self.body(); store.put(check); safe = next(x for x in store.get() if x.get("id") == check.get("id")); self.reply(safe, 201); return
                if path == "/api/ai-profiles/test":
                    from ai_providers import evaluate
                    profile = ai_profiles.for_test(self.body()); evaluate(profile, "Return a valid JSON result confirming that this connection works.", "This is a connection test page.", 30); self.reply({"ok": True}); return
                if path == "/api/ai-profiles":
                    profile = ai_profiles.put(self.body()); self.reply({"id": profile["id"], "name": profile["name"], "provider": profile["provider"], "model": profile["model"], "enabled": profile["enabled"], "api_key_configured": True}, 201); return
                if path == "/api/auth/start": sid, image = browser_sessions.start(self.body().get("id")); self.reply({"session": sid, "image": image}); return
                parts = path.split("/")
                if len(parts) == 5 and parts[1:3] == ["api", "auth"]:
                    action = parts[4]; image = browser_sessions.action(unquote(parts[3]), action, self.body()); self.reply({"ok": True, "image": image}); return
                self.send_error(404)
            except Exception as error:
                if path.startswith("/api/auth/"):
                    parts = path.split("/")
                    session = browser_sessions.sessions.get(unquote(parts[3])) if len(parts) > 3 else None
                    ident = session["check"].get("id") if session else None
                    if ident:
                        check = next((x for x in store.get_runtime() if x.get("id") == ident), None)
                        if check:
                            notify_auth_failure(check, error)
                            store.update_fields(ident, {"auth_status": check["auth_status"]})
                self.error(error)
        def do_PUT(self):
            path = urlparse(self.path).path
            if path == "/api/ai-profiles":
                try:
                    profile = ai_profiles.put(self.body()); self.reply({"id": profile["id"], "name": profile["name"], "provider": profile["provider"], "model": profile["model"], "enabled": profile["enabled"], "api_key_configured": True})
                except Exception as error: self.error(error)
                return
            if path != "/api/checks": self.send_error(404); return
            try:
                check = self.body(); store.put(check); self.reply(next(x for x in store.get() if x.get("id") == check.get("id")))
            except (ValueError, TypeError) as error: self.error(error)
        def do_DELETE(self):
            path = urlparse(self.path).path
            if path.startswith("/api/ai-profiles/"):
                ai_profiles.delete(unquote(path.split("/", 3)[3])); self.reply({"ok": True}); return
            prefix = "/api/checks/"; path = urlparse(self.path).path
            if not path.startswith(prefix): self.send_error(404); return
            store.delete(unquote(path[len(prefix):])); self.reply({"ok": True})
    server = ThreadingHTTPServer(("0.0.0.0", 8099), Handler); server.daemon_threads = True
    threading.Thread(target=server.serve_forever, name="web-ui", daemon=True).start(); return server
