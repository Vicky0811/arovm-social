"""
ArovmV5 - Local Frontend Server
=================================
Serves your HTML pages locally. No S3 needed.
Backend (Lambda + API Gateway) stays on AWS.

Run: python serve_local.py
Open: http://localhost:8080
"""
import http.server, socketserver, os, sys

PORT = 8080

script_dir = os.path.dirname(os.path.abspath(__file__))
os.chdir(script_dir)

if not os.path.exists('index.html'):
    print("❌  index.html not found.")
    print(f"   Place serve_local.py in the same folder as your HTML files.")
    sys.exit(1)

class Handler(http.server.SimpleHTTPRequestHandler):

    def end_headers(self):
        self.send_header('Cache-Control', 'no-cache, no-store, must-revalidate')
        self.send_header('Pragma', 'no-cache')
        self.send_header('Expires', '0')
        self.send_header('Access-Control-Allow-Origin', '*')
        super().end_headers()

    def log_message(self, format, *args):
        # Python 3.9 safe — args[0] can be an HTTPStatus object on 404s
        try:
            raw    = str(args[0]) if args else ''
            parts  = raw.split(' ')
            path   = parts[1] if len(parts) > 1 else raw
            status = str(args[1]) if len(args) > 1 else ''
            # Silently drop favicon and asset requests
            if any(path.endswith(ext) for ext in ('.ico', '.png', '.jpg', '.css', '.js')):
                return
            print(f"  [{status}]  {path}")
        except Exception:
            pass  # Never let logging crash the server

    def do_GET(self):
        if self.path == '/':
            self.path = '/index.html'
        super().do_GET()


print("=" * 55)
print("🌐  AROVM — Local Frontend Server")
print("=" * 55)
print(f"""
  Folder : {script_dir}

  Pages:
    Home    →  http://localhost:{PORT}/index.html
    Music   →  http://localhost:{PORT}/ArovmMusic.html
    Videos  →  http://localhost:{PORT}/ArovmVideo.html
    Posts   →  http://localhost:{PORT}/ArovmPosts.html
    Gossip  →  http://localhost:{PORT}/ArovmGossip.html
    Profile →  http://localhost:{PORT}/profile.html

  Press Ctrl+C to stop.
""")
print("=" * 55)

try:
    socketserver.TCPServer.allow_reuse_address = True
    with socketserver.TCPServer(("", PORT), Handler) as httpd:
        print(f"✅  Listening on http://localhost:{PORT}\n")
        httpd.serve_forever()
except KeyboardInterrupt:
    print("\n🛑  Server stopped.")
except OSError as e:
    if 'Address already in use' in str(e):
        print(f"❌  Port {PORT} is busy. Change PORT = {PORT} to PORT = 8081 and retry.")
    else:
        raise