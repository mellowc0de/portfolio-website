const $ = id => document.getElementById(id);
const callback = new URL('./index.html', location.href).href.split(/[?#]/)[0];
const labels = {title:'Project name', problem:'Problem', users:'Users', outcome:'Success criteria',
  scope:'First release', systems:'Dependencies', constraints:'Budget, timing, and constraints'};
let config, token, reviewer, cursor, selected, pending, busy = false;
const status = message => { $('status').textContent = message; };
const show = (id, visible) => { $(id).hidden = !visible; };
const random = () => crypto.randomUUID().replaceAll('-', '');
function run(action) {
  return async event => {
    event?.preventDefault();
    if (busy) return;
    busy = true;
    try { await action(); }
    catch (error) { status(error.message || 'Request failed. Try again.'); $('status').scrollIntoView({block:'center'}); }
    finally { busy = false; }
  };
}
function bind(id, action) { $(id).addEventListener('click', run(action)); }
async function signIn() {
  const verifier = random()+random(), state = random();
  const digest = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(verifier));
  const challenge = btoa(String.fromCharCode(...new Uint8Array(digest))).replaceAll('+','-').replaceAll('/','_').replaceAll('=','');
  sessionStorage.setItem('proposal-login',JSON.stringify({verifier,state,started:Date.now()}));
  const params = new URLSearchParams({client_id:config.client, response_type:'code', redirect_uri:callback,
    scope:'openid email aws.cognito.signin.user.admin',state,code_challenge:challenge,code_challenge_method:'S256'});
  location.assign(config.login+'/oauth2/authorize?'+params);
}
async function api(path, body) {
  const response = await fetch(config.api+path, {method:body?'POST':'GET',cache:'no-store',
    headers:{Authorization:'Bearer '+token,...(body?{'Content-Type':'application/json'}:{})},
    body:body?JSON.stringify(body):undefined});
  if (response.status === 401) {
    show('login',true);
    throw Error('Your session expired. Copy any unsaved text, then sign in again.');
  }
  const result = await response.json();
  if (!response.ok) throw Error(result.error || 'The request could not be completed.');
  return result;
}
function describe(id, data) {
  const nodes = Object.entries(labels).flatMap(([key,name]) => {
    const dt = document.createElement('dt'), dd = document.createElement('dd');
    dt.textContent = name; dd.textContent = data[key]; return [dt,dd];
  });
  $(id).replaceChildren(...nodes);
}
function firstDraft(brief) {
  return [
    brief.title,
    'Objective and intended users\n' + brief.problem + '\n\nIntended users\n' + brief.users,
    'Success criteria from the brief\n' + brief.outcome,
    'Requested first release\n' + brief.scope,
    'Dependencies to validate\n' + brief.systems,
    'Customer constraints and targets\n' + brief.constraints,
    'Proposed milestones\n1. Discovery — confirm scope, exclusions, access, and a testable success measure with the customer.\n2. Pilot — build the agreed workflow and demonstrate it with representative test data.\n3. Acceptance and handover — record the acceptance results, resolve release blockers, and agree who owns support and rollback.',
    'Security and privacy\nConfirm data sensitivity, permitted roles, and retention with the customer before connecting live systems.',
    'Open decisions\nWhich capabilities can wait? Who signs off on the pilot? Which dependencies affect the estimate?',
    'Next step\nReview these questions together and agree on the first milestone before committing to a timeline or budget.'
  ].join('\n\n');
}
function updateCount(field) {
  const counter = $(field.getAttribute('data-counter'));
  counter.textContent = field.value.length.toLocaleString('en-US') + ' of ' +
    field.maxLength.toLocaleString('en-US') + ' characters';
}
function attachCounter(field) {
  const counter = document.createElement('small');
  counter.id = (field.id || field.name) + '-count';
  counter.className = 'field-count';
  (field.closest('label') || field).after(counter);
  field.dataset.counter = counter.id;
  const descriptions = [field.getAttribute('aria-describedby'), counter.id].filter(Boolean);
  field.setAttribute('aria-describedby', descriptions.join(' '));
  field.addEventListener('input', () => updateCount(field));
  updateCount(field);
}
let initialDraft = '';
function dirty() {return reviewer && selected && $('draft').value !== initialDraft;}
function leaveEditor() {return !dirty() || confirm('Discard your unsaved draft edits?');}
async function list(append=false) {
  const page = await api('/entries'+(append?'?cursor='+encodeURIComponent(JSON.stringify(cursor)):''));
  reviewer = page.reviewer; cursor = page.next;
  $('listTitle').textContent = reviewer?'Reviewer queue':'Your proposals';
  if (!append) $('list').replaceChildren();
  for (const row of page.items) {
    const li = document.createElement('li'), button = document.createElement('button');
    button.className='secondary';
    button.textContent = row.title+' · '+(row.released?'Published':'Awaiting review');
    button.addEventListener('click',run(async()=>{if (leaveEditor()) await detail(row);}));
    li.append(button); $('list').append(li);
  }
  if (!$('list').children.length) $('list').textContent = 'No submissions yet.';
  show('more',!!cursor); show('start',!reviewer);show('workspace',true);
}
const pathFor = row => '/entries/'+encodeURIComponent(row.owner)+'/'+encodeURIComponent(row.id);
function controls() {
  $('publish').disabled = !selected?.draft || dirty() || selected.draft === selected.published;
  $('save').disabled = $('draft').value === selected.draft || !$('draft').value.trim() ||
    $('draft').value.length > $('draft').maxLength;
  $('suggest').disabled = dirty() || !selected.allowAI || selected.aiAfter*1000>Date.now();
}
async function detail(row) {
  const record = await api(pathFor(row));
  if (selected?.id !== row.id || selected?.owner !== row.owner) $('guidance').value='';
  selected = {...record,owner:row.owner};
  show('intake',false);show('detail',true);
  $('detailTitle').textContent=record.title; describe('answers',record.brief);
  $('stage').textContent=record.released?'Published '+new Date(record.released).toLocaleDateString():'Submitted for review';
  show('release',!!record.published); $('published').textContent=record.published || '';
  show('review',reviewer);
  if (reviewer) {
    $('draft').value=record.draft ?? firstDraft(record.brief);
    initialDraft=$('draft').value;
    updateCount($('draft')); updateCount($('guidance'));
    $('draftNote').textContent=record.draft
      ? 'You’re editing your saved draft. Publish when this version is ready for the customer.'
      : 'This private first draft uses the customer’s answers. Review the proposed milestones and open questions, then save your edits.';
    $('consentNote').textContent=record.allowAI
      ? 'The customer permits Bedrock drafting. Verify each suggested commitment and acceptance test against the brief.'
      : 'The customer selected manual review. Keep this brief and draft out of AI tools.';
    $('contact').textContent='Customer: '+record.email;
    $('aiStatus').textContent=(!record.allowAI?'Customer selected manual review.':
      ({ready:'Suggestion ready to review.',failed:'Generation failed. Retry after two minutes or draft manually.',
        waiting:'Drafting. Check again in a moment.',expired:'No result available. You can request another draft.'}[record.aiState]
      || 'Generate a private suggestion, then edit and save it.'));
    $('suggested').textContent=record.suggestion || '';
    show('suggestion',!!record.suggestion); show('checkAI',!!record.jobId);
    show('notify',!!record.published);
    if (record.published) $('notify').href='mailto:'+encodeURIComponent(record.email)+'?'+new URLSearchParams({
      subject:'Your project proposal is ready', body:'Your reviewed proposal is available. Sign in to view it: '+callback}).toString().replaceAll('+','%20');
    controls();
  }
  $('detail').focus();
}
async function edit(action) {
  const row=selected;
  await api(pathFor(row),{action,revision:row.revision,...(action==='save'?{draft:$('draft').value}:{}),
    ...(action==='suggest'?{guidance:$('guidance').value}:{})});
  await detail(row);
  if (action==='publish') await list();
  status({save:'Private draft saved.',publish:'Proposal published to this customer. Use the email link to notify them.',
    suggest:'Draft requested. Check the suggestion in a moment.'}[action]);
}
bind('login',signIn);
bind('logout',()=>{if (!leaveEditor()) return; token=null; sessionStorage.removeItem('proposal-login');
  location.replace(config.login+'/logout?'+new URLSearchParams({client_id:config.client,logout_uri:callback}));});
bind('more',()=>list(true));bind('refresh',()=>list());
bind('start',()=>{show('detail',false);show('intake',true);$('intake').scrollIntoView();});
$('brief').addEventListener('submit',run(()=>{
  const values = Object.fromEntries(new FormData($('brief')));
  for (const [key,label] of Object.entries(labels)) {
    if (!values[key]?.trim()) throw Error('Please complete '+label+'.');
    values[key]=values[key].trim();
  }
  const allowAI=$('brief').elements.allowAI.checked;
  pending={...values,allowAI,requestId:pending?.requestId || crypto.randomUUID()};
  describe('previewText',pending);$('consentText').textContent=allowAI?'AI drafting permitted.':'Manual review selected.';
  show('brief',false);show('preview',true);$('intake').scrollIntoView();
}));
bind('back',()=>{show('brief',true);show('preview',false);});
bind('submit',async()=>{await api('/entries',pending); pending=null;$('brief').reset();$('brief').querySelectorAll('[maxlength]').forEach(updateCount);show('brief',true);
  show('preview',false);show('intake',false);await list();status('Brief submitted. Return here to see the reviewed proposal once Adam publishes it.');});
$('draft').addEventListener('input',controls);
bind('save',()=>edit('save'));bind('publish',()=>{if (confirm('Publish this saved version to the customer?')) return edit('publish');});
bind('suggest',()=>edit('suggest'));bind('checkAI',()=>{if (leaveEditor()) return detail(selected);});
bind('use',()=>{if (!leaveEditor()) return; $('draft').value=$('suggested').textContent;updateCount($('draft'));controls();$('draft').focus();});
bind('print',()=>window.print());
async function init() {
  const params=new URLSearchParams(location.search);
  if (location.search) history.replaceState({},'',callback);
  config=await (await fetch('./config.json',{cache:'no-store'})).json();
  show('login',true);
  if (params.has('error')) throw Error('Sign-in was cancelled or could not be completed.');
  if (!params.has('code')) return;
  const flow=JSON.parse(sessionStorage.getItem('proposal-login') || 'null');
  sessionStorage.removeItem('proposal-login');
  if (!flow || flow.state!==params.get('state') || Date.now()-flow.started>900000) throw Error('Sign in again to start a new session.');
  const response=await fetch(config.login+'/oauth2/token',{method:'POST',body:new URLSearchParams({
    grant_type:'authorization_code',client_id:config.client,code:params.get('code'),redirect_uri:callback,code_verifier:flow.verifier})});
  if (!response.ok) throw Error('Sign in again to continue.');
  token=(await response.json()).access_token;
  show('login',false);show('logout',true);show('intro',false);
  await list();
}
document.querySelectorAll('[maxlength]').forEach(attachCounter);
init().catch(error=>status(error.message));
