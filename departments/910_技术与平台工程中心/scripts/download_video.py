import sys, json, os, subprocess, re

def run(cmd):
    return subprocess.run(cmd, capture_output=True, text=True)

def detect_language(local_video_path):
    cmd = ['ffprobe','-v','error','-show_entries','stream=index,codec_type:stream_tags=language','-of','json', local_video_path]
    p = run(cmd)
    if p.returncode != 0:
        return ''
    try:
        data = json.loads(p.stdout or '{}')
        streams = data.get('streams', [])
        for t in ['audio','video']:
            for s in streams:
                if s.get('codec_type') == t:
                    lang = (s.get('tags') or {}).get('language')
                    if lang:
                        return lang
        for s in streams:
            lang = (s.get('tags') or {}).get('language')
            if lang:
                return lang
    except Exception:
        pass
    return ''

def main():
    arg = (sys.argv[1] if len(sys.argv) > 1 else '').strip()
    video_path = ''
    if arg == '--b64' and len(sys.argv) > 2:
        import base64
        video_path = base64.b64decode(sys.argv[2]).decode('utf-8', errors='ignore').strip()
    else:
        video_path = arg
    if not video_path:
        video_path = (os.environ.get('VIDEO_PATH') or '').strip()
    if not video_path:
        print(json.dumps({"ok": False, "error": "missing video_path"}, ensure_ascii=False))
        sys.exit(1)

    here = os.path.dirname(os.path.abspath(__file__))
    detect = os.path.join(here, 'detect_url_source.py')
    r = run([sys.executable, detect, video_path])
    if r.returncode != 0:
        print(json.dumps({'ok': False, 'error': (r.stderr or r.stdout)[-2000:], 'video_path': video_path, 'local_video_path': video_path}, ensure_ascii=False))
        sys.exit(1)

    line = (r.stdout or '').strip().splitlines()[-1] if (r.stdout or '').strip() else '{}'
    data = json.loads(line)
    local = data.get('local_video_path') or video_path
    vtype = data.get('video_type')
    # normalize keys
    data['video_path'] = video_path
    data['original_video_path'] = data.get('original_video_path') or video_path
    data['local_video_path'] = local

    downloaded = False
    is_http = bool(re.match(r'^https?://', str(video_path), re.IGNORECASE))

    # Local file
    if vtype == 'local' or (os.path.exists(local) and not is_http):
        if not os.path.exists(local):
            print(json.dumps({**data, 'ok': False, 'downloaded': False, 'error': f'local video not found: {local}'}, ensure_ascii=False))
            sys.exit(1)
    else:
        # Remote URL: download with yt-dlp (supports YouTube/X/Twitter and many sites)
        os.makedirs(os.path.dirname(local) or '.', exist_ok=True)
        if not os.path.exists(local):
            cmd = ['yt-dlp', '-f', 'bv*+ba/best', '--merge-output-format', 'mp4', '-o', local, '--no-playlist', video_path]
            proc = run(cmd)
            if proc.returncode != 0:
                proc2 = run(['yt-dlp', '-o', local, '--no-playlist', video_path])
                if proc2.returncode != 0:
                    print(json.dumps({
                        **data,
                        'ok': False,
                        'downloaded': False,
                        'error': ((proc.stderr or proc.stdout or '') + '\n' + (proc2.stderr or proc2.stdout or ''))[-4000:]
                    }, ensure_ascii=False))
                    sys.exit(1)
            downloaded = True

    if not os.path.exists(local):
        print(json.dumps({**data, 'ok': False, 'downloaded': downloaded, 'error': f'local video not found after download: {local}'}, ensure_ascii=False))
        sys.exit(1)

    data['detected_lang'] = detect_language(local)
    data['ok'] = True
    data['downloaded'] = downloaded
    data['local_video_path'] = local
    print(json.dumps(data, ensure_ascii=False))

if __name__ == '__main__':
    main()
