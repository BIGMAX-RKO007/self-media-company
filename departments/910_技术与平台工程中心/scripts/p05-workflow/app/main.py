from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi import FastAPI, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from p05_workflow.config import settings
from p05_workflow.jobs import list_jobs, read_job
from p05_workflow.service import launch_job

app = FastAPI(title="P0-5 Workflow", version="0.1.0")

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"
STATIC_DIR.mkdir(parents=True, exist_ok=True)
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


def _html_page() -> str:
    default_out = str(settings.default_output_dir)
    return f"""<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>P0-5 视频字幕翻译与硬字幕</title>
  <style>
    :root {{ --bg:#f6f7fb; --card:#fff; --line:#d9deea; --text:#1f2937; --muted:#6b7280; --accent:#1f6feb; --ok:#1a7f37; --err:#d1242f; }}
    * {{ box-sizing: border-box; }}
    body {{ margin:0; font-family: "Segoe UI","PingFang SC","Microsoft YaHei",sans-serif; background:var(--bg); color:var(--text); }}
    .wrap {{ max-width: 980px; margin: 32px auto; padding: 0 16px; }}
    .card {{ background:var(--card); border:1px solid var(--line); border-radius:12px; padding:20px; box-shadow:0 1px 2px rgba(0,0,0,.04); }}
    h1 {{ margin:0 0 8px; font-size:24px; }}
    p.sub {{ margin:0 0 20px; color:var(--muted); }}
    label {{ display:block; font-size:14px; margin:12px 0 6px; color:#374151; }}
    input[type=text] {{ width:100%; padding:12px 12px; border:1px solid #cfd7e6; border-radius:8px; font-size:14px; }}
    input[type=text]:focus {{ outline:2px solid #dbeafe; border-color:#93c5fd; }}
    .row {{ display:flex; gap:12px; align-items:center; margin-top:16px; flex-wrap:wrap; }}
    button {{ background:var(--accent); color:#fff; border:0; padding:10px 16px; border-radius:8px; font-size:14px; cursor:pointer; }}
    button:disabled {{ opacity:.6; cursor:not-allowed; }}
    .muted {{ color:var(--muted); font-size:13px; }}
    .status {{ margin-top:18px; padding:14px; border:1px solid var(--line); border-radius:8px; background:#fbfcff; }}
    .badge {{ display:inline-block; padding:2px 8px; border-radius:999px; font-size:12px; background:#eef2ff; color:#3730a3; }}
    .badge.ok {{ background:#e8f7ee; color:var(--ok); }}
    .badge.err {{ background:#fdebec; color:var(--err); }}
    pre {{ white-space:pre-wrap; word-break:break-word; background:#f8fafc; border:1px solid #e5e7eb; padding:10px; border-radius:8px; font-size:12px; max-height:260px; overflow:auto; }}
    code {{ background:#f3f4f6; padding:1px 4px; border-radius:4px; }}
    .grid {{ display:grid; grid-template-columns: 1fr; gap:16px; margin-top:16px; }}
    table {{ width:100%; border-collapse: collapse; font-size:13px; }}
    th, td {{ text-align:left; padding:8px 6px; border-bottom:1px solid #eef2f7; vertical-align:top; }}
    th {{ color:#6b7280; font-weight:600; }}
    .small {{ font-size:12px; color:var(--muted); }}
    a {{ color:#1f6feb; text-decoration:none; }}
  </style>
</head>
<body>
  <div class="wrap">
    <div class="card">
      <h1>P0-5 视频字幕翻译与硬字幕</h1>
      <p class="sub">粘贴视频链接（支持 X/Twitter/YouTube/直链）或本地视频路径，点击开始后后台执行（Prefect）。</p>

      <label for="video_path">视频 URL / 本地路径</label>
      <input id="video_path" type="text" placeholder="https://x.com/... 或 C:\\Videos\\demo.mp4" />

      <label for="output_dir">输出目录（可选）</label>
      <input id="output_dir" type="text" value="{default_out}" />

      <div class="row">
        <button id="runBtn" onclick="startJob()">开始处理</button>
        <span class="muted">提交后立即返回任务 ID；处理耗时较长（下载/转写/翻译/压制）。</span>
      </div>

      <div class="status">
        <div><strong>当前任务：</strong> <span id="jobId" class="muted">无</span></div>
        <div style="margin-top:8px;"><strong>状态：</strong> <span id="jobStatus" class="badge">idle</span> <span id="jobStage" class="muted"></span></div>
        <div style="margin-top:8px;"><strong>消息：</strong> <span id="jobMsg" class="muted">等待提交</span></div>
        <div id="resultBox" style="margin-top:10px; display:none;">
          <div><strong>输出文件</strong></div>
          <pre id="resultPre"></pre>
        </div>
        <div id="errorBox" style="margin-top:10px; display:none;">
          <div><strong style="color:#d1242f;">错误</strong></div>
          <pre id="errorPre"></pre>
        </div>
      </div>
    </div>

    <div class="grid">
      <div class="card">
        <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;">
          <h2 style="margin:0;font-size:18px;">最近任务</h2>
          <button onclick="loadJobs()" style="background:#475569;">刷新</button>
        </div>
        <div style="margin-top:10px; overflow:auto;">
          <table>
            <thead><tr><th>时间</th><th>任务ID</th><th>状态</th><th>阶段</th><th>输入</th></tr></thead>
            <tbody id="jobsBody"><tr><td colspan="5" class="muted">加载中...</td></tr></tbody>
          </table>
        </div>
      </div>
      <div class="card">
        <h2 style="margin:0 0 8px;font-size:18px;">说明</h2>
        <div class="small">
          <div>• 本地 LLM 翻译依赖：<code>http://127.0.0.1:8080</code>（llama.cpp）</div>
          <div>• 依赖工具：<code>ffmpeg</code>、<code>ffprobe</code>、<code>yt-dlp</code>、<code>faster-whisper</code></div>
          <div>• 每次任务会在 <code>data/jobs/&lt;job_id&gt;/</code> 下保存日志和中间产物</div>
          <div>• API：<code>POST /api/run</code>，<code>GET /api/jobs/:id</code></div>
        </div>
      </div>
    </div>
  </div>

<script>
let currentJobId = null;
let pollTimer = null;

function esc(s) {{
  return String(s ?? '').replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;');
}}

function setStatus(status, stage, msg) {{
  const el = document.getElementById('jobStatus');
  el.textContent = status || 'unknown';
  el.className = 'badge' + (status === 'succeeded' ? ' ok' : status === 'failed' ? ' err' : '');
  document.getElementById('jobStage').textContent = stage ? ` / ${{stage}}` : '';
  document.getElementById('jobMsg').textContent = msg || '';
}}

async function startJob() {{
  const videoPath = document.getElementById('video_path').value.trim();
  const outputDir = document.getElementById('output_dir').value.trim();
  if (!videoPath) {{
    alert('请输入视频 URL 或本地路径');
    return;
  }}
  const btn = document.getElementById('runBtn');
  btn.disabled = true;
  setStatus('submitting', '', '正在提交任务...');
  document.getElementById('errorBox').style.display = 'none';
  document.getElementById('resultBox').style.display = 'none';
  try {{
    const resp = await fetch('/api/run', {{
      method: 'POST',
      headers: {{ 'Content-Type': 'application/json' }},
      body: JSON.stringify({{ video_path: videoPath, output_dir: outputDir || null }})
    }});
    const data = await resp.json();
    if (!resp.ok) throw new Error(data.detail || JSON.stringify(data));
    currentJobId = data.job_id;
    document.getElementById('jobId').textContent = currentJobId;
    setStatus(data.status || 'queued', 'queued', '任务已接收，后台处理中...');
    if (pollTimer) clearInterval(pollTimer);
    pollTimer = setInterval(pollJob, 2000);
    pollJob();
    loadJobs();
  }} catch (e) {{
    setStatus('failed', 'submit', '提交失败');
    document.getElementById('errorBox').style.display = 'block';
    document.getElementById('errorPre').textContent = String(e);
  }} finally {{
    btn.disabled = false;
  }}
}}

async function pollJob() {{
  if (!currentJobId) return;
  try {{
    const resp = await fetch(`/api/jobs/${{currentJobId}}`);
    const job = await resp.json();
    if (!resp.ok) throw new Error(job.detail || '查询失败');
    document.getElementById('jobId').textContent = job.job_id;
    const msg = job.status === 'succeeded' ? '处理完成' :
                job.status === 'failed' ? '处理失败' :
                '后台处理中（可稍后刷新/等待）';
    setStatus(job.status, job.stage, msg);

    if (job.result) {{
      document.getElementById('resultBox').style.display = 'block';
      document.getElementById('resultPre').textContent = JSON.stringify(job.result.exported || job.result, null, 2);
    }}
    if (job.error) {{
      document.getElementById('errorBox').style.display = 'block';
      document.getElementById('errorPre').textContent = job.error + (job.log_tail ? "\\n\\n--- log tail ---\\n" + job.log_tail : "");
    }}
    if (job.status === 'succeeded' || job.status === 'failed') {{
      clearInterval(pollTimer);
      pollTimer = null;
      loadJobs();
    }}
  }} catch (e) {{
    document.getElementById('jobMsg').textContent = '状态轮询失败：' + String(e);
  }}
}}

async function loadJobs() {{
  try {{
    const resp = await fetch('/api/jobs');
    const jobs = await resp.json();
    const body = document.getElementById('jobsBody');
    if (!Array.isArray(jobs) || jobs.length === 0) {{
      body.innerHTML = '<tr><td colspan="5" class="muted">暂无任务</td></tr>';
      return;
    }}
    body.innerHTML = jobs.map(j => `
      <tr>
        <td class="small">${{esc(j.created_at || '')}}</td>
        <td><a href="#" onclick="selectJob('${{esc(j.job_id)}}');return false;"><code>${{esc(j.job_id)}}</code></a></td>
        <td>${{esc(j.status || '')}}</td>
        <td class="small">${{esc(j.stage || '')}}</td>
        <td class="small" title="${{esc(j.video_path || '')}}">${{esc((j.video_path || '').slice(0, 70))}}</td>
      </tr>`).join('');
  }} catch (e) {{
    document.getElementById('jobsBody').innerHTML = `<tr><td colspan="5" class="muted">加载失败：${{esc(String(e))}}</td></tr>`;
  }}
}}

async function selectJob(jobId) {{
  currentJobId = jobId;
  document.getElementById('jobId').textContent = jobId;
  await pollJob();
  if (pollTimer) clearInterval(pollTimer);
  pollTimer = setInterval(pollJob, 2000);
}}

loadJobs();
</script>
</body>
</html>"""


@app.get("/", response_class=HTMLResponse)
def index() -> str:
    return _html_page()


@app.get("/api/health")
def health() -> dict[str, Any]:
    return {"ok": True, "service": "p05-workflow", "output_dir": str(settings.default_output_dir)}


@app.post("/api/run")
async def run_pipeline(request: Request) -> JSONResponse:
    content_type = request.headers.get("content-type", "")
    payload: dict[str, Any] = {}
    if "application/json" in content_type:
        payload = await request.json()
    else:
        form = await request.form()
        payload = dict(form)

    video_path = str(payload.get("video_path") or "").strip()
    output_dir = payload.get("output_dir")
    output_dir_str = str(output_dir).strip() if output_dir else None
    if not video_path:
        raise HTTPException(status_code=400, detail="video_path is required")

    job = launch_job(video_path=video_path, output_dir=output_dir_str)
    return JSONResponse({"ok": True, "job_id": job["job_id"], "status": job["status"], "job": job})


@app.get("/api/jobs")
def jobs() -> list[dict[str, Any]]:
    return list_jobs(limit=30)


@app.get("/api/jobs/{job_id}")
def job_detail(job_id: str) -> dict[str, Any]:
    job = read_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="job not found")
    # attach log tail for quick diagnosis
    try:
        logp = settings.jobs_dir / job_id / "pipeline.log"
        if logp.exists():
            text = logp.read_text(encoding="utf-8", errors="replace")
            job["log_tail"] = text[-4000:]
    except Exception:
        pass
    return job
