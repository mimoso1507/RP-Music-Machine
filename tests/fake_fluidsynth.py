#!/usr/bin/env python3
"""FluidSynth falso para probar en una PC: abre la consola TCP y responde comandos básicos."""
import os
import socketserver
import sys
import threading

port = 9800
for a in sys.argv:
    if a.startswith("shell.port="):
        port = int(a.split("=")[1])
LOG = []
fonts = {}


class H(socketserver.StreamRequestHandler):
    def handle(self):
        for raw in self.rfile:
            line = raw.decode().strip()
            LOG.append(line)
            parts = line.split()
            if not parts:
                continue
            out = ""
            if parts[0] == "echo" and not os.environ.get("FAKE_NO_ECHO"):
                out = " ".join(parts[1:]) + "\n"
            elif parts[0] == "load":
                fid = len(fonts) + 1
                fonts[fid] = parts[1]
                out = f"loaded SoundFont has ID {fid}\n"
            elif parts[0] == "fonts":
                out = "ID  Name\n" + "".join(f"  {k}  {v}\n" for k, v in fonts.items())
            elif parts[0] == "inst":
                out = "000-000 Piano de prueba\n000-001 Piano brillante\n000-004 Piano eléctrico\n128-000 Batería estándar\n"
            elif parts[0] == "quit":
                return
            self.wfile.write(out.encode())


class S(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True


if __name__ == "__main__":
    S(("127.0.0.1", port), H).serve_forever()
