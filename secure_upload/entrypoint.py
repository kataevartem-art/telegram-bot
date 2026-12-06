"""Fix mounted-volume ownership as root, then permanently drop privileges."""
import os
import pwd

user = pwd.getpwnam("upload")
mount = os.getenv("UPLOAD_GATEWAY_VOLUME_MOUNT", "/data")
if mount == "/data" and os.path.isdir(mount):
    os.chown(mount, user.pw_uid, user.pw_gid)
os.setgroups([])
os.setgid(user.pw_gid)
os.setuid(user.pw_uid)
os.execvp("uvicorn", [
    "uvicorn", "server:app", "--host", "0.0.0.0",
    "--port", os.getenv("PORT", "8080"), "--no-access-log", "--workers", "1"
])
