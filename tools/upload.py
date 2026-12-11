"""Copy an app to /apps/<name> on the dock over the USB REPL.

    python tools/upload.py CYGM_Vobot            # files listed in manifest.yml
    python tools/upload.py unpacked_vbt/CYGM_Vobot --all

--all copies every file in the folder (an unpacked .vbt, say) and clears the
old .py/.mpy files first. Run tools/reset.py afterwards.
"""
import binascii
import os
import re
import sys

from _common import interrupt, open_port, run

CHUNK = 384


def manifest_files(app):
    if "--all" in sys.argv:
        return sorted(os.path.relpath(os.path.join(r, f), app) for r, _, fs in os.walk(app) for f in fs)
    text = open(os.path.join(app, "manifest.yml")).read()
    return ["manifest.yml"] + re.findall(r"^\s*-\s*(\S+)\s*$", text.split("include:", 1)[1], re.M)


def main():
    app = sys.argv[1].rstrip("/")
    name = os.path.basename(app)
    base = "/apps/" + name
    files = manifest_files(app)

    s = open_port()
    interrupt(s)
    run(s, "import os, binascii")
    for d in [""] + sorted({os.path.dirname(f) for f in files if os.path.dirname(f)}):
        p = base + ("/" + d if d else "")
        run(s, "%r in os.listdir(%r) or os.mkdir(%r)" % (os.path.basename(p), os.path.dirname(p), p))
    if "--all" in sys.argv:
        run(s, "[os.remove(%r + '/' + f) for f in os.listdir(%r) if f.endswith('.py') or f.endswith('.mpy')]" % (base, base))

    total = 0
    for f in files:
        data = open(os.path.join(app, f), "rb").read()
        run(s, "_f = open(%r, 'wb')" % (base + "/" + f))
        for i in range(0, len(data), CHUNK):
            b64 = binascii.b2a_base64(data[i:i + CHUNK], newline=False).decode()
            run(s, "_f.write(binascii.a2b_base64(%r))" % b64)
        run(s, "_f.close()")
        size = int(re.search(r"(\d+)\r\n>>> $", run(s, "print(os.stat(%r)[6])" % (base + "/" + f))).group(1))
        if size != len(data):
            raise SystemExit("%s: wrote %d bytes, expected %d" % (f, size, len(data)))
        total += size
        print("%-24s %6d" % (f, size))
    print("%d bytes in %s" % (total, base))


main()
