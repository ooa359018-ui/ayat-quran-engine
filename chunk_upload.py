#!/usr/bin/env python3
"""Prepare a video for in-page upload when the cloud browser's upload-file tool
attaches a file that YouTube Studio cannot read ("File unreadable").

Why this exists: on Dec 5 2026 every `cloud_browser upload-file` into Studio
failed after selection (even a 1 MB file). Building the File inside the page
works every time.

Usage:  python3 chunk_upload.py VIDEO.mp4 OUTDIR [NAME.mp4]
Writes OUTDIR/c000.js ... cNNN.js (each <= ~190 KB, under the 256 KB limit
of --script-file) and OUTDIR/fin.js.

Then, with the Studio "Upload videos" dialog open on a lease:
  tools cloud_browser execute-js --lease-id L --script 'window.__b="";return 1'
  for each cNNN.js in order:
      tools cloud_browser execute-js --lease-id L --script-file OUTDIR/cNNN.js
  tools cloud_browser execute-js --lease-id L --script-file OUTDIR/fin.js
fin.js builds a File + DataTransfer, sets it on input[type=file] and fires
change. Studio then uploads normally (24.6 MB = 173 chunks, about 1 minute).
Note: the loop must run where the `tools` CLI is, but the .js files live in
the workspace; --script-file reads from the workspace path.
"""
import base64, os, sys

CHUNK = 190000

def main():
    src, out = sys.argv[1], sys.argv[2]
    name = sys.argv[3] if len(sys.argv) > 3 else os.path.basename(src)
    os.makedirs(out, exist_ok=True)
    b = base64.b64encode(open(src, 'rb').read()).decode()
    parts = [b[i:i + CHUNK] for i in range(0, len(b), CHUNK)]
    for i, p in enumerate(parts):
        open(f'{out}/c{i:03d}.js', 'w').write(
            "window.__b=(window.__b||'')+'" + p + "';return window.__b.length")
    open(f'{out}/fin.js', 'w').write(
        "const bin=atob(window.__b);const u=new Uint8Array(bin.length);"
        "for(let i=0;i<bin.length;i++)u[i]=bin.charCodeAt(i);"
        f"const f=new File([u],'{name}',{{type:'video/mp4'}});window.__b=null;"
        "const dt=new DataTransfer();dt.items.add(f);"
        "const x=document.querySelector('input[type=file]');x.files=dt.files;"
        "x.dispatchEvent(new Event('change',{bubbles:true}));return [x.files.length,f.size]")
    print(len(parts), 'chunks in', out)

if __name__ == '__main__':
    main()
