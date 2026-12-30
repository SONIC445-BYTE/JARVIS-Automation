"""One HTML file of the whole app, to look at it in a browser: python phone/preview.py out.html"""
import base64, re, subprocess, sys
from pathlib import Path
subprocess.run([sys.executable, str(Path(__file__).resolve().parent.parent / "tools" / "phone_rules.py")], check=True)
web = Path(__file__).resolve().parent / "web"
page = (web / "index.html").read_text(encoding="utf-8")
css = re.sub(r"url\((fonts/[^)]+)\)", lambda m: "url(data:font/woff2;base64," + base64.b64encode((web / m.group(1)).read_bytes()).decode() + ")", (web / "app.css").read_text(encoding="utf-8"))
page = page.replace('<link rel="stylesheet" href="app.css">', f"<style>{css}</style>")
page = re.sub(r'<script src="([^"]+)"></script>', lambda m: "<script>" + (web / m.group(1)).read_text(encoding="utf-8").replace("</script", "<\\/script") + "</script>", page)
Path(sys.argv[1]).write_text(page.replace("<title>JARVIS</title>", "<title>JARVIS phone app</title>"), encoding="utf-8")
