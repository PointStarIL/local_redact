# -*- coding: utf-8 -*-
r"""בדיקת מצב שרת מרוחק מול שרת OpenAI מדומה (ללא רשת אמיתית).

מוודא שהטקסט שיוצא מהמחשב עבר חיטוי: אף ת"ז/טלפון/דוא"ל/שם שהוזן אינם מופיעים
בבקשות, שהפרופיל ההקשרי מגיע לפרומפט של כל עמוד, ושישויות-תגית מסוננות.

הרצה:  .venv\Scripts\python.exe tests\test_remote_detect.py
"""
import json
import os
import sys
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = os.path.join(ROOT, "backend", "engine", "redact", "scripts")
sys.path.insert(0, SCRIPTS)

REQUESTS = []
FAIL_FIRST = {"n": 1}   # שגיאת 503 אחת בתחילה — בודק retry


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if FAIL_FIRST["n"] > 0:
            FAIL_FIRST["n"] -= 1
            self.send_response(503)
            self.end_headers()
            return
        REQUESTS.append(body)
        system = body["messages"][0]["content"]
        if "מנתח מסמך" in system:
            out = {"parties": [{"role": "client", "forms": ["דוד כהן", "דוד", "[שם-1]"]},
                               {"role": "relative", "forms": ["רחל כהן"]}]}
        else:
            out = {"entities": [{"text": "רחל כהן", "type": "name"},
                                {"text": "[טלפון]", "type": "phone"},
                                {"text": "[טלפון-1]", "type": "phone", "context": "טלפון [טלפון-1] דוא"}]}
        content = json.dumps(out, ensure_ascii=False)
        if "entities" in out:
            # מודל חשיבה בלי reasoning parser: בלוק <think> עם סוגריים מסולסלים לפני ה-JSON
            content = "<think>אולי {\"entities\":[{\"text\":\"שגוי\"}]}</think>\n" + content
        resp = json.dumps({"choices": [{"message": {"content": content}}]})
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(resp.encode("utf-8"))


def main():
    srv = HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    os.environ.update({
        "REDACT_REMOTE": "1",
        "GEMMA_BASE_URL": f"http://127.0.0.1:{srv.server_port}/v1",
        "GEMMA_MODEL": "test-model",
        "LMSTUDIO_API_KEY": "k",
        "REDACT_HTTP_BACKOFF": "0.01",
    })
    import detect_entities as de

    out_dir = tempfile.mkdtemp()
    key = "doc1"
    os.makedirs(os.path.join(out_dir, key))
    page1 = "התובע דוד כהן ת.ז. 123456782 טלפון 050-1234567 דוא\"ל dc@example.com"
    page2 = "לדוד כהן אשה רחל כהן. ברח' הרצל 5 תל אביב"
    with open(os.path.join(out_dir, key, "text.txt"), "w", encoding="utf-8") as f:
        f.write(page1 + "\f" + page2)
    doc = {"key": key, "filename": "x.pdf"}

    meta = de.detect_document(out_dir, doc, names=["דוד כהן"])
    sent = "\n".join(m["content"] for r in REQUESTS for m in r["messages"])

    for secret in ["123456782", "050-1234567", "dc@example.com", "דוד כהן"]:
        assert secret not in sent, f"דליפה לשרת: {secret}"
    assert "[שם-1]" in sent and "[ת\"ז-1]" in sent and "[טלפון-1]" in sent, "חסרות תגיות חיטוי"
    # פרופיל הועבר לפרומפט של עמוד
    page_prompts = [r["messages"][0]["content"] for r in REQUESTS
                    if "מנתח מסמך" not in r["messages"][0]["content"]]
    assert len(page_prompts) == 2 and all("רחל כהן" in p for p in page_prompts), "הפרופיל לא הגיע לעמודים"

    ents = json.load(open(os.path.join(out_dir, key, "entities.json"), encoding="utf-8"))
    texts = [e["text"] for p in ents["pages"].values() for e in p]
    assert "[טלפון]" not in texts, "ישות-תגית לא סוננה"
    assert "050-1234567" in texts, "תגית ממוספרת שהמודל החזיר לא מופתה חזרה לערך"
    assert "רחל כהן" in texts and "שגוי" not in texts, "בלוק <think> לא הוסר"
    forms = [f for p in ents["profile"] for f in p["forms"]]
    assert "[שם-1]" not in forms and "דוד" in forms, "פרופיל לא סונן כראוי"
    assert FAIL_FIRST["n"] == 0 and meta["sanitized"]["name"] >= 2, meta
    print("OK — חיטוי, פרופיל, סינון תגיות הסרת <think> ו-retry עברו.", meta)


if __name__ == "__main__":
    main()
