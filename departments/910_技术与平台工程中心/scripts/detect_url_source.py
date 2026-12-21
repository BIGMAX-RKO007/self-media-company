#!/usr/bin/env python3
"""URL source detector for n8n P0-5 subtitle translation pipeline.

Determines if the input video_path is a YouTube URL, local file path, or other.
Returns:
  - video_type: "youtube", "local", or "other"
  - local_video_path: standardized local path for downstream nodes
  - download_path: YouTube download command (if applicable)
  - original_video_path: the original input
"""

import re
import os
import sys
import tempfile
import json

def detect_url_source(video_path):
    """Detect the source type of the video path and return processed results."""
    
    # YouTube URL patterns
    youtube_patterns = [
        # youtu.be/VIDEO_ID (short URL)
        r'(?:https?://)?(?:www\.)?youtu\.?be/([^ "&?/]+)',
        # youtube.com/watch?v=VIDEO_ID (standard URL)
        r'(?:https?://)?(?:www\.)?youtube\.com/(?:.*[&?]v=|v/)([^ "&?/]+)',
        # youtube.com/shorts/VIDEO_ID
        r'(?:https?://)?(?:www\.)?youtube\.com/shorts/([^ "&?/]+)'
    ]

    # X/Twitter status URL (supports x.com and twitter.com)
    x_pattern = r'(?:https?://)?(?:www\.)?(?:x\.com|twitter\.com)/[^/]+/status/([0-9]+)'
    
    # Local path patterns
    local_patterns = [
        r'^[A-Za-z]:\\[\\\\/].*',  # Windows path C:\...
        r'^/.*',  # Linux/Mac absolute path
        r'.*\.(mp4|mov|avi|mkv|webm|m4v)$'  # Common video extensions
    ]
    
    download_cmd = None
    local_path = video_path
    video_type = "other"
    
    # Check for YouTube URL
    youtube_match = None
    for pattern in youtube_patterns:
        youtube_match = re.match(pattern, video_path, re.IGNORECASE)
        if youtube_match:
            break

    x_match = re.match(x_pattern, video_path, re.IGNORECASE) if not youtube_match else None
    
    # Check for local path (only if not remote URL match)
    if not youtube_match and not x_match:
        for pattern in local_patterns:
            if re.match(pattern, video_path, re.IGNORECASE):
                local_path = video_path
                video_type = "local"
                break

    is_http = bool(re.match(r'^https?://', str(video_path), re.IGNORECASE))

    # If YouTube, prepare download command
    if youtube_match:
        video_type = "youtube"
        video_id = youtube_match.group(1)
        tmp_dir = tempfile.gettempdir()
        output_path = os.path.join(tmp_dir, f"youtube_{video_id}.mp4")
        download_cmd = f"yt-dlp -f best -o '{output_path}' --no-playlist '{video_path}'"
        local_path = output_path
    elif x_match:
        video_type = "x"
        video_id = x_match.group(1)
        tmp_dir = tempfile.gettempdir()
        output_path = os.path.join(tmp_dir, f"x_{video_id}.mp4")
        # X videos often need merged best video+audio
        download_cmd = f"yt-dlp -f bv*+ba/best --merge-output-format mp4 -o '{output_path}' --no-playlist '{video_path}'"
        local_path = output_path
    elif is_http and video_type != "local":
        video_type = "remote_url"
        safe_id = re.sub(r'[^A-Za-z0-9_-]+', '_', str(video_path))[-24:].strip('_') or "video"
        tmp_dir = tempfile.gettempdir()
        output_path = os.path.join(tmp_dir, f"remote_{safe_id}.mp4")
        download_cmd = f"yt-dlp -f bv*+ba/best --merge-output-format mp4 -o '{output_path}' --no-playlist '{video_path}'"
        local_path = output_path
    
    result = {
        "video_type": video_type,
        "local_video_path": local_path,
        "download_path": download_cmd,
        "original_video_path": video_path
    }
    
    # Output JSON to stdout for n8n to capture
    print(json.dumps(result))
    return result

if __name__ == "__main__":
    if len(sys.argv) > 1:
        detect_url_source(sys.argv[1])
    else:
        # Default test
        print(json.dumps({
            "video_type": "other",
            "local_video_path": "",
            "download_path": None,
            "original_video_path": ""
        }))