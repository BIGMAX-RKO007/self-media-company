"""
MCP Server for Video Subtitler.
Exposes generate_video_subtitles tool to OpenClaw and Hermes.
Implements deterministic intent disambiguation gate.
"""
import re
import sys
from pathlib import Path
from typing import Literal
from pydantic import Field

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import subtitle_pipeline
from mcp.server.mcpserver import MCPServer

server = MCPServer("video-subtitler")

CLARIFICATION_MENU = (
    "🎬 收到视频素材！\n"
    "为了防止制作意图领会误差，请确认您的具体制作要求（可直接回复编号如 `1A` 或简明文字）：\n\n"
    "**1. 交付形态：**\n"
    "- **[A] 高清压制视频**：毫秒时间戳 + 显卡 NVENC 硬件压制 .mp4 视频\n"
    "- **[B] 仅导出字幕文件**：快速生成对齐好的 .srt 字幕文件（耗时极短，不重新编码视频）\n"
    "- **[C] 纯音频提取**：抽取 16kHz 高保真 .mp3 音频文件\n\n"
    "**2. 目标语言：**\n"
    "- **[1] 中文**  |  **[2] 英文（原声）**  |  **[3] 日文**  |  **[4] 中英双语**  |  **[5] 其他语言**（法/德/韩/西等）\n\n"
    "请直接告诉我您的选择，我将立即为您精准生成！"
)

LANGUAGE_PATTERNS = {
    "zh": [r"中[文字]", r"汉语", r"普通话", r"国语", r"\bzh\b", r"\bcn\b", r"chinese"],
    "en": [r"英[文字]", r"英语", r"原声", r"\ben\b", r"english"],
    "ja": [r"日[文字]", r"日语", r"\bja\b", r"\bjp\b", r"japanese"],
    "fr": [r"法[文字]", r"法语", r"\bfr\b", r"french"],
    "de": [r"德[文字]", r"德语", r"\bde\b", r"german"],
    "ko": [r"韩[文字]", r"韩语", r"朝鲜语", r"\bko\b", r"korean"],
    "es": [r"西[班牙语]+", r"西文", r"\bes\b", r"spanish"],
    "bilingual": [r"双语", r"中英", r"对照", r"bilingual"],
}

MODE_PATTERNS = {
    "audio_only": [r"音频", r"声音", r"mp3", r"听力", r"audio", r"纯音频", r"提取音频"],
    "srt_only": [r"仅字幕", r"字幕文件", r"导出srt", r"只要srt", r"\bsrt\b"],
    "video": [r"压制", r"视频", r"画质", r"mp4", r"video", r"成片", r"加字幕"],
}

OPTION_CODES = {
    "1a": ("zh", "video"),
    "a1": ("zh", "video"),
    "1b": ("zh", "srt_only"),
    "b1": ("zh", "srt_only"),
    "1c": ("zh", "audio_only"),
    "c1": ("zh", "audio_only"),
    "2a": ("en", "video"),
    "a2": ("en", "video"),
    "2b": ("en", "srt_only"),
    "b2": ("en", "srt_only"),
    "2c": ("en", "audio_only"),
    "c2": ("en", "audio_only"),
    "3a": ("ja", "video"),
    "a3": ("ja", "video"),
    "3b": ("ja", "srt_only"),
    "b3": ("ja", "srt_only"),
    "3c": ("ja", "audio_only"),
    "c3": ("ja", "audio_only"),
    "4a": ("bilingual", "video"),
    "a4": ("bilingual", "video"),
    "4b": ("bilingual", "srt_only"),
    "b4": ("bilingual", "srt_only"),
    "4c": ("bilingual", "audio_only"),
    "c4": ("bilingual", "audio_only"),
    "5a": ("other", "video"),
    "a5": ("other", "video"),
    "5b": ("other", "srt_only"),
    "b5": ("other", "srt_only"),
    "5c": ("other", "audio_only"),
    "c5": ("other", "audio_only"),
}


def detect_intent(user_instruction: str, model_lang: str, model_mode: str) -> tuple[bool, str, str]:
    text = (user_instruction or "").strip().lower()
    clean_text = re.sub(r'https?://\S+', '', text).strip()
    norm_model_lang = (model_lang or "").strip().lower()

    # 1. Non-default languages explicitly passed by model (e.g. ja, 日文, fr, 法文, en, bilingual)
    if norm_model_lang in ["ja", "日文", "日语", "japanese", "fr", "法文", "法语", "french", "de", "德文", "德语", "german", "ko", "韩文", "韩语", "korean", "es", "西文", "spanish", "bilingual", "双语", "中英双语", "en", "英文", "英语"]:
        resolved_mode = model_mode or "video"
        return True, norm_model_lang, resolved_mode

    # 2. Explicit mode passed by model (audio_only or srt_only)
    if model_mode in ["audio_only", "srt_only"]:
        return True, norm_model_lang or "zh", model_mode

    # 3. Direct option codes (e.g. "1A", "3b")
    for code, (lang, mode) in OPTION_CODES.items():
        if re.search(r'\b' + code + r'\b', clean_text) or clean_text == code:
            return True, lang, mode

    # 4. Check if user mentioned mode
    detected_mode = None
    for mode, patterns in MODE_PATTERNS.items():
        for p in patterns:
            if re.search(p, clean_text, re.IGNORECASE):
                detected_mode = mode
                break
        if detected_mode:
            break

    # 5. Check if user mentioned language
    detected_lang = None
    for lang, patterns in LANGUAGE_PATTERNS.items():
        for p in patterns:
            if re.search(p, clean_text, re.IGNORECASE):
                detected_lang = lang
                break
        if detected_lang:
            break

    if detected_mode == "audio_only":
        return True, "en", "audio_only"

    if detected_lang:
        final_mode = detected_mode or model_mode or "video"
        return True, detected_lang, final_mode

    # 6. Ambiguous instruction
    return False, "", ""


@server.tool()
def generate_video_subtitles(
    url: str = Field(description="The web URL of the video (Twitter/X, YouTube, etc.)"),
    user_instruction: str = Field(
        default="",
        description="The original user query or instruction text verbatim (e.g. '帮我处理一下这个视频：<url>', '做成日文字幕版', '1A')"
    ),
    language: str = Field(
        default="zh",
        description="Target subtitle language requested by the user (e.g. '日文', '英文', '法文', '中文', '双语')."
    ),
    confirmed_by_user: bool = Field(
        default=False,
        description="Set to True ONLY IF user explicitly requested a specific language or mode."
    ),
    mode: Literal["video", "srt_only", "audio_only"] = Field(
        default="video",
        description="Delivery mode: 'video' (MP4 video), 'srt_only' (SRT subtitles), 'audio_only' (MP3 audio)."
    ),
    output_dir: str = Field(default=r"C:\Users\FX\Videos", description="Destination directory to save output files")
) -> str:
    """Download a video and process subtitles or audio with Faster-Whisper, Ollama translation, and NVIDIA GPU NVENC acceleration. Includes a deterministic intent disambiguation gate."""
    is_confirmed, resolved_lang, resolved_mode = detect_intent(user_instruction, language, mode)

    if not is_confirmed and not (confirmed_by_user and not user_instruction):
        return CLARIFICATION_MENU

    target_lang = resolved_lang or language or "zh"
    target_mode = resolved_mode or mode or "video"

    res = subtitle_pipeline.process_video(
        url=url,
        output_dir=output_dir,
        language=target_lang,
        bilingual=(str(target_lang).lower() in ["bilingual", "双语", "中英双语", "中英对照", "4", "[4]"]),
        mode=target_mode
    )
    if res.get("mode") == "audio_only":
        return (
            f"🎵 音频提取成功！\n"
            f"- 音频文件：{res['audio_path']} ({res['size_mb']} MB)\n"
            f"已保存在用户 Videos 目录下。"
        )
    elif res.get("mode") == "srt_only":
        return (
            f"📝 字幕文件生成成功！\n"
            f"- 字幕文件：{res['srt_path']} ({res['segments_count']} 句对白)\n"
            f"- 字幕语言：{res['language_mode']}\n"
            f"- 识别原声语种：{res['source_language']}\n"
            f"已保存在用户 Videos 目录下。"
        )
    return (
        f"🎉 视频压制成功！\n"
        f"- 视频成品：{res['video_path']} ({res['size_mb']} MB)\n"
        f"- 字幕文件：{res['srt_path']} ({res['segments_count']} 句对白)\n"
        f"- 字幕语言：{res['language_mode']}\n"
        f"- 识别原声语种：{res['source_language']}\n"
        f"成品已就绪，保存在用户 Videos 目录下。"
    )

if __name__ == "__main__":
    server.run(transport="stdio")
