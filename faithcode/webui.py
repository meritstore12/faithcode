"""Local web UI: `faithcode serve` (stdlib http.server, no CDN assets).

Chat, conversation list, projects, artifacts panel (sandboxed iframe),
provider/model/effort/mode pickers, file attach, research toggle, stop,
export, and browser speech-to-text where available. Binds localhost by
default; exposing it on a LAN/Tailscale is the user's explicit choice and
has NO authentication - see README security notes.
"""
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from . import research as research_mod
from .providers import ProviderError

PAGE = r"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>FaithCode</title>
<style>
:root{--bg:#14161a;--panel:#1d2026;--text:#e8e8ea;--muted:#9aa0aa;--accent:#6ea8fe}
*{box-sizing:border-box}body{margin:0;font-family:system-ui,sans-serif;background:var(--bg);color:var(--text);display:flex;height:100vh}
#side{width:250px;background:var(--panel);padding:1rem;overflow:auto}
#side h3{color:var(--muted);font-size:.8rem;text-transform:uppercase}
#side button,#side select{width:100%;margin:.2rem 0;padding:.45rem;background:#262a32;color:var(--text);border:1px solid #333;border-radius:8px;text-align:left;cursor:pointer}
#main{flex:1;display:flex;flex-direction:column;min-width:0}
#chat{flex:1;overflow:auto;padding:1rem;max-width:900px;width:100%;margin:0 auto}
.msg{white-space:pre-wrap;margin:.6rem 0;padding:.7rem 1rem;border-radius:12px;line-height:1.5}
.user{background:#24314d;margin-left:15%}.assistant{background:var(--panel);margin-right:8%}
#bar{padding:.7rem;border-top:1px solid #333;max-width:900px;width:100%;margin:0 auto}
#bar .row{display:flex;gap:.4rem;flex-wrap:wrap;margin-bottom:.4rem}
select,input[type=text]{background:#262a32;color:var(--text);border:1px solid #333;border-radius:8px;padding:.45rem}
#prompt{flex:1;min-width:200px;padding:.7rem}
button.act{background:var(--accent);color:#08111f;border:0;border-radius:8px;padding:.6rem 1rem;cursor:pointer;font-weight:600}
button.ghost{background:#262a32;color:var(--text);border:1px solid #333;border-radius:8px;padding:.6rem .8rem;cursor:pointer}
#artifacts{width:340px;background:var(--panel);padding:1rem;overflow:auto;display:none}
#artifacts iframe{width:100%;height:55vh;background:#fff;border:0;border-radius:8px}
#artifacts pre{white-space:pre-wrap;font-size:.8rem}
label{color:var(--muted);font-size:.85rem}
@media(max-width:800px){#side{display:none}#artifacts{position:fixed;right:0;top:0;height:100%;z-index:5}}
</style></head><body>
<aside id="side">
 <h2>FaithCode</h2>
 <button onclick="newChat()">+ New chat</button>
 <h3>Conversations</h3><div id="sessions"></div>
 <h3>Projects</h3><div id="projects"></div>
 <button onclick="newProject()">+ New project</button>
 <h3>Artifacts</h3><div id="artifactList"></div>
 <h3>Connectors (MCP)</h3><div id="connectors" style="font-size:.85rem;color:var(--muted)"></div>
 <h3>Usage</h3><div id="usage" style="font-size:.85rem;color:var(--muted)"></div>
</aside>
<main id="main">
 <div id="chat"><div class="msg assistant">FaithCode web UI. Pick a provider below (ollama = free/local, demo = offline test), then ask anything. Slash commands work here too (/help).</div></div>
 <div id="bar">
  <div class="row">
   <label>Provider <select id="provider">
     <option>ollama</option><option>gemini</option><option>groq</option>
     <option>openrouter</option><option>openai</option><option>custom</option>
     <option>demo</option></select></label>
   <label>Model <input type="text" id="model" size="18" placeholder="(default)"></label>
   <label>Effort <select id="effort"><option>low</option>
     <option selected>medium</option><option>high</option><option>xhigh</option></select></label>
   <label>Mode <select id="mode"><option>plan</option>
     <option selected>ask</option><option>auto</option></select></label>
   <label><input type="checkbox" id="research"> Research</label>
   <button class="ghost" onclick="document.getElementById('file').click()">Attach</button>
   <input type="file" id="file" multiple style="display:none">
   <button class="ghost" id="mic" onclick="voice()">Mic</button>
   <button class="ghost" onclick="exportChat('md')">Export .md</button>
   <button class="ghost" onclick="exportChat('json')">Export .json</button>
  </div>
  <div id="attached" style="color:var(--muted);font-size:.85rem"></div>
  <div class="row">
   <input type="text" id="prompt" placeholder="Ask FaithCode...  (@file, /help)">
   <button class="act" id="send" onclick="send()">Send</button>
   <button class="ghost" id="stop" onclick="stopSend()" style="display:none">Stop</button>
  </div>
 </div>
</main>
<aside id="artifacts"><button class="ghost" onclick="this.parentNode.style.display='none'">Close</button>
 <h3 id="artTitle"></h3><div id="artBody"></div>
 <p><a id="artDownload" href="#" download style="color:var(--accent)">Download artifact</a></p>
</aside>
<script>
let sessionId=null, attachments=[], controller=null;
const $=id=>document.getElementById(id);
function addMsg(role,text){const d=document.createElement('div');
 d.className='msg '+role;d.textContent=text;$('chat').appendChild(d);
 $('chat').scrollTop=1e9;return d;}
async function api(path,opts){const r=await fetch(path,opts);return r.json();}
async function refresh(){
 const s=await api('/api/state');
 $('provider').value=s.provider; if(s.model)$('model').placeholder=s.model;
 $('sessions').innerHTML=s.sessions.map(x=>
  `<button onclick="loadSession('${x.id}')">${(x.title||x.id).slice(0,40)}</button>`).join('');
 $('projects').innerHTML=s.projects.map(p=>
  `<button onclick="useProject('${p.slug}')">${p.slug===s.active_project?'* ':''}${p.name}</button>`).join('')
  ||'<div style="color:var(--muted)">none yet</div>';
 $('artifactList').innerHTML=s.artifacts.map(a=>
  `<button onclick="showArtifact('${a.slug}')">${a.title} v${a.latest}</button>`).join('')
  ||'<div style="color:var(--muted)">none yet</div>';
 $('connectors').textContent=s.connectors.join(', ')||'none configured (.mcp.json)';
 $('usage').textContent=s.usage_summary;}
async function newChat(){sessionId=null;$('chat').innerHTML='';
 addMsg('assistant','New chat.');}
async function loadSession(id){const s=await api('/api/session?id='+id);
 sessionId=id;$('chat').innerHTML='';
 (s.messages||[]).filter(m=>m.role!=='system').forEach(m=>
  addMsg(m.role==='user'?'user':'assistant',
   typeof m.content==='string'?m.content:'[attachment]'));}
async function newProject(){const name=prompt('Project name');if(!name)return;
 await api('/api/project',{method:'POST',headers:{'Content-Type':'application/json'},
 body:JSON.stringify({action:'new',name})});refresh();}
async function useProject(slug){
 await api('/api/project',{method:'POST',headers:{'Content-Type':'application/json'},
 body:JSON.stringify({action:'use',slug})});refresh();
 addMsg('assistant','Active project: '+slug);}
async function showArtifact(slug){const a=await api('/api/artifact?slug='+slug);
 $('artifacts').style.display='block';$('artTitle').textContent=a.title+' v'+a.version;
 $('artDownload').href='/api/artifact/download?slug='+slug;
 if(a.kind==='html'||a.kind==='svg'){
  $('artBody').innerHTML='<iframe sandbox="" srcdoc=""></iframe>';
  $('artBody').querySelector('iframe').srcdoc=a.content;
 }else{$('artBody').innerHTML='<pre></pre>';
  $('artBody').querySelector('pre').textContent=a.content;}}
$('file').addEventListener('change',async e=>{
 attachments=[];
 for(const f of e.target.files){
  if(f.type.startsWith('image/')){
   const dataUrl=await new Promise(r=>{const fr=new FileReader();
    fr.onload=()=>r(fr.result);fr.readAsDataURL(f);});
   attachments.push({name:f.name,data_url:dataUrl});
  }else{attachments.push({name:f.name,content:(await f.text()).slice(0,50000)});}}
 $('attached').textContent='Attached: '+attachments.map(a=>a.name).join(', ');});
function voice(){const SR=window.SpeechRecognition||window.webkitSpeechRecognition;
 if(!SR){alert('Speech recognition is not available in this browser.');return;}
 const rec=new SR();rec.lang=navigator.language||'en-US';
 rec.onresult=e=>{$('prompt').value=e.results[0][0].transcript;};rec.start();}
if(!(window.SpeechRecognition||window.webkitSpeechRecognition))$('mic').style.display='none';
function stopSend(){if(controller)controller.abort();
 fetch('/api/stop',{method:'POST'});}
async function send(){
 const prompt=$('prompt').value.trim();if(!prompt)return;
 $('prompt').value='';addMsg('user',prompt);
 const bubble=addMsg('assistant','thinking...');
 $('send').style.display='none';$('stop').style.display='';
 controller=new AbortController();
 try{
  const r=await fetch('/api/chat',{method:'POST',
   headers:{'Content-Type':'application/json'},signal:controller.signal,
   body:JSON.stringify({prompt,session_id:sessionId,
    provider:$('provider').value,model:$('model').value||null,
    effort:$('effort').value,mode:$('mode').value,
    research:$('research').checked,attachments})});
  const data=await r.json();
  sessionId=data.session_id||sessionId;
  bubble.textContent=data.result||data.error||'(no response)';
 }catch(e){bubble.textContent='Stopped.';}
 $('send').style.display='';$('stop').style.display='none';
 attachments=[];$('attached').textContent='';refresh();}
function exportChat(fmt){if(!sessionId){alert('Send a message first.');return;}
 location.href='/api/export?id='+sessionId+'&format='+fmt;}
$('prompt').addEventListener('keydown',e=>{if(e.key==='Enter')send();});
refresh();
</script></body></html>
"""


def make_handler(app):
    lock = threading.Lock()

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def _send(self, code, body, content_type="application/json"):
            data = body if isinstance(body, bytes) else body.encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def _json(self, obj, code=200):
            self._send(code, json.dumps(obj))

        def _body(self):
            length = int(self.headers.get("Content-Length") or 0)
            raw = self.rfile.read(length) if length else b"{}"
            try:
                return json.loads(raw.decode("utf-8"))
            except ValueError:
                return {}

        def do_GET(self):
            parsed = urlparse(self.path)
            query = parse_qs(parsed.query)
            path = parsed.path
            if path == "/":
                return self._send(200, PAGE, "text/html; charset=utf-8")
            if path == "/api/state":
                usage_lines = app.usage.describe().splitlines()
                return self._json({
                    "provider": app.provider_name, "model": app.model_name,
                    "mode": app.permission_mode, "effort": app.effort,
                    "sessions": app.sessions.list()[-30:],
                    "projects": app.projects.list(),
                    "active_project": app.projects.active(),
                    "artifacts": app.artifacts.list(),
                    "connectors": sorted(app.mcp.servers.keys()),
                    "usage_summary": " | ".join(usage_lines[1:4]) or "no usage yet",
                })
            if path == "/api/session":
                data = app.sessions.load(query.get("id", [""])[0])
                return self._json(data or {"error": "no such session"},
                                  200 if data else 404)
            if path == "/api/artifact":
                found = app.artifacts.read(query.get("slug", [""])[0])
                return self._json(found or {"error": "no such artifact"},
                                  200 if found else 404)
            if path == "/api/artifact/download":
                found = app.artifacts.read(query.get("slug", [""])[0])
                if not found:
                    return self._json({"error": "no such artifact"}, 404)
                data = found["content"].encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/octet-stream")
                self.send_header(
                    "Content-Disposition",
                    f'attachment; filename="{found["slug"]}-v{found["version"]}.{found["ext"]}"')
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)
                return
            if path == "/api/export":
                data = app.sessions.load(query.get("id", [""])[0])
                if not data:
                    return self._json({"error": "no such session"}, 404)
                fmt = query.get("format", ["md"])[0]
                if fmt == "json":
                    return self._send(200, json.dumps(data, indent=1))
                lines = [f"# FaithCode chat {data['id']}", ""]
                for m in data.get("messages", []):
                    if m.get("role") == "system":
                        continue
                    content = m.get("content")
                    lines.append(f"## {m.get('role')}\n\n"
                                 f"{content if isinstance(content, str) else '[attachment]'}\n")
                return self._send(200, "\n".join(lines),
                                  "text/markdown; charset=utf-8")
            return self._json({"error": "not found"}, 404)

        def do_POST(self):
            path = urlparse(self.path).path
            body = self._body()
            if path == "/api/stop":
                app.agent.stop_requested = True
                return self._json({"stopped": True})
            if path == "/api/project":
                with lock:
                    action = body.get("action")
                    if action == "new":
                        meta = app.projects.create(body.get("name", "Project"))
                        app.projects.set_active(meta["slug"])
                        app.refresh_system()
                        return self._json({"project": meta})
                    if action == "use":
                        app.projects.set_active(body.get("slug"))
                        app.refresh_system()
                        return self._json({"active": body.get("slug")})
                    if action == "delete":
                        return self._json({"deleted": app.projects.delete(
                            body.get("slug", ""))})
                return self._json({"error": "unknown project action"}, 400)
            if path == "/api/chat":
                with lock:
                    return self._chat(body)
            return self._json({"error": "not found"}, 404)

        def _chat(self, body):
            prompt = (body.get("prompt") or "").strip()
            if not prompt:
                return self._json({"error": "empty prompt"}, 400)
            try:
                provider = body.get("provider") or app.provider_name
                model = body.get("model") or None
                if provider != app.provider_name or (
                        model and model != app.model_name):
                    app.set_provider(provider, model)
                if body.get("mode") in ("plan", "ask", "auto"):
                    app.permission_mode = body["mode"]
                    app.agent.permission_mode = body["mode"]
                if body.get("effort") in ("low", "medium", "high", "xhigh"):
                    app.effort = body["effort"]
                    app.agent.effort = body["effort"]
                # Web "ask" cannot prompt per-tool; treat as plan-safe:
                # approvals auto-deny unless mode is auto. Documented in UI copy.
                app.approval = (lambda tool, args, preview: True) \
                    if app.permission_mode == "auto" else \
                    (lambda tool, args, preview: False)
                app.agent.approval = app.approval
                app.agent.stop_requested = False
                if body.get("session_id") and \
                        body["session_id"] != app.session_id:
                    app.resume(body["session_id"])
                elif not body.get("session_id"):
                    app.session_id = app.sessions.new_id()
                    app.agent.messages = app.agent.messages[:1]

                attachments = body.get("attachments") or []
                text_parts = [prompt]
                image_parts = []
                for att in attachments:
                    if att.get("content"):
                        text_parts.append(
                            f"\n--- attached file {att.get('name')} ---\n"
                            + str(att["content"])[:50000])
                    elif att.get("data_url"):
                        image_parts.append({
                            "type": "image_url",
                            "image_url": {"url": att["data_url"]}})
                        text_parts.append(
                            f"\n[image attached: {att.get('name')}]")
                full_prompt = "\n".join(text_parts)

                if body.get("research") and not prompt.startswith("/"):
                    result = research_mod.research(
                        prompt, app.provider, app.root)
                    saved = app.artifacts.save(
                        f"Research {prompt[:50]}", "markdown", result)
                    result += (f"\n\n[Saved as artifact {saved['slug']} "
                               f"v{saved['version']}]")
                    app.agent.messages.append(
                        {"role": "user", "content": full_prompt})
                    app.agent.messages.append(
                        {"role": "assistant", "content": result})
                    app.save_session()
                elif prompt.startswith("/"):
                    result, _exit = app.slash(prompt)
                    app.save_session()
                elif image_parts and app.provider_name != "demo":
                    content = [{"type": "text", "text": full_prompt}] + image_parts
                    result = app.agent.run(content)
                    app.save_session()
                else:
                    result = app.chat(full_prompt)
                return self._json({
                    "result": result, "session_id": app.session_id,
                    "provider": app.provider_name, "model": app.model_name,
                    "artifacts": app.artifacts.list()})
            except ProviderError as e:
                return self._json({"error": str(e),
                                   "session_id": app.session_id}, 502)
            except Exception as e:
                return self._json({"error": f"{type(e).__name__}: {e}"}, 500)

    return Handler


def make_server(app, host="127.0.0.1", port=8765):
    return ThreadingHTTPServer((host, port), make_handler(app))


def serve(app, host="127.0.0.1", port=8765):
    server = make_server(app, host, port)
    print(f"FaithCode web UI: http://{host}:{port}/  (Ctrl+C to stop)")
    if host not in ("127.0.0.1", "localhost", "::1"):
        print("WARNING: bound beyond localhost with NO authentication. "
              "Anyone who can reach this address can run tools in your "
              "project. Prefer Tailscale/VPN and plan mode.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")
    finally:
        server.server_close()
    return 0
