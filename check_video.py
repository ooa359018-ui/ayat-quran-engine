# Pre-upload check: python check_video.py FILE.mp4 [MAX_MIN=15] [MAX_MB=25]
# Fails if the video is too long for an unverified YouTube account or too big for browser upload.
import subprocess, sys, os
f = sys.argv[1]
max_min = float(sys.argv[2]) if len(sys.argv) > 2 else 15
max_mb = float(sys.argv[3]) if len(sys.argv) > 3 else 25
dur = float(subprocess.check_output(['ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of', 'csv=p=0', f]))
mb = os.path.getsize(f) / 1048576
print(f'{f}: {dur/60:.2f} min, {mb:.1f} MB')
ok = dur / 60 < max_min and mb < max_mb
print('OK' if ok else 'TOO LONG OR TOO BIG')
sys.exit(0 if ok else 1)
