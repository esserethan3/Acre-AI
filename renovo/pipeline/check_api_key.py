"""Check that ANTHROPIC_API_KEY works (lists models; free, sends no lease text). Writes logs/api_key_check.txt."""
import json, os, sys, urllib.request, urllib.error, datetime
HERE = os.path.dirname(os.path.abspath(__file__))
out = os.path.join(HERE, "logs", "api_key_check.txt")
key = os.environ.get("ANTHROPIC_API_KEY", "")
lines = ["%s  key present: %s  prefix: %s" % (datetime.datetime.now().isoformat(timespec="seconds"), bool(key), key[:13])]
if key:
    req = urllib.request.Request("https://api.anthropic.com/v1/models", headers={"x-api-key": key, "anthropic-version": "2023-06-01"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            ids = [m["id"] for m in json.load(r).get("data", [])]
            lines.append("OK status %s; models: %s" % (r.status, ", ".join(ids[:12])))
    except urllib.error.HTTPError as e:
        lines.append("FAILED status %s: %s" % (e.code, e.read().decode()[:300]))
    except Exception as e:
        lines.append("FAILED %s" % e)
open(out, "a", encoding="utf-8").write("\n".join(lines) + "\n")
print("\n".join(lines))
