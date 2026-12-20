"""File types and frame bounds shared by the UI, IPC and video worker."""
# Single-file demuxers only. No playlists, devices or protocol URLs.
DEMUXERS = {
    ".mp4": "mov", ".mov": "mov", ".m4v": "mov", ".3gp": "mov",
    ".webm": "matroska", ".mkv": "matroska", ".avi": "avi", ".wmv": "asf",
    ".mpeg": "mpeg", ".mpg": "mpeg", ".ts": "mpegts", ".m2ts": "mpegts",
}
MAX_SIDE = 1280
MAX_BYTES = MAX_SIDE * MAX_SIDE * 3
EDGES = {"low": 640, "balanced": 960, "high": MAX_SIDE}
