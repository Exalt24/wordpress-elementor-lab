# LIFESPAN: permanent
"""Offline tests for the AI answer visibility script. Both engines are tested against a local stand-in server.

    python tests/test_ai_visibility.py
"""
import json
import os
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "scripts"))
import ai_visibility as av  # noqa: E402

results = []


def check(name, cond):
    results.append(bool(cond))
    print(("PASS  " if cond else "FAIL  ") + name)


class StandIn(BaseHTTPRequestHandler):
    answers = []   # a list consumed in order; "ERR" makes the server answer 500
    extra = []     # fields merged into the next reply, one dict per answer, in order (Perplexity's citations and search_results)
    seen = []

    def log_message(self, *a):
        pass

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
        StandIn.seen.append((self.path, self.headers.get("Authorization"), body))
        text = StandIn.answers.pop(0) if StandIn.answers else ""
        more = StandIn.extra.pop(0) if StandIn.extra else {}
        if text == "ERR":
            self.send_response(500)
            self.end_headers()
            return
        payload = {"message": {"content": text}} if self.path == "/api/chat" else dict({"choices": [{"message": {"content": text}}]}, **more)
        raw = json.dumps(payload).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)


def serve():
    srv = HTTPServer(("127.0.0.1", 0), StandIn)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, "http://127.0.0.1:%d" % srv.server_port


def test_wilson():
    lo, hi = av.wilson(0, 10)
    check("0 of 10 starts at 0 and stays under 0.31", lo == 0.0 and 0.2 < hi < 0.31)
    lo, hi = av.wilson(5, 10)
    check("5 of 10 is centred on 0.5 with the textbook bounds", abs(lo - 0.2366) < 0.001 and abs(hi - 0.7634) < 0.001)
    lo, hi = av.wilson(10, 10)
    check("10 of 10 ends at 1", hi > 0.9999 and 0.72 < lo < 0.73)
    check("no trials is the whole range", av.wilson(0, 0) == (0.0, 1.0))
    check("more trials narrow the interval", (av.wilson(50, 100)[1] - av.wilson(50, 100)[0]) < (av.wilson(5, 10)[1] - av.wilson(5, 10)[0]))


def test_mentioned():
    check("a name is found ignoring case", av.mentioned("Try the ACEP site", "acep"))
    check("a name inside another word is not found", not av.mentioned("the pacepoint", "ACEP") and not av.mentioned("the PACEP site", "ACEP") and not av.mentioned("ACEPS", "ACEP"))
    check("a name with punctuation is found", av.mentioned("Listen to EM:RAP weekly.", "EM:RAP"))
    check("a name at the start and end of the text is found", av.mentioned("ACEP", "acep") and av.mentioned("see acep", "ACEP"))
    check("a regex character in a name is taken literally", av.mentioned("the C++ course", "c++") and not av.mentioned("the cc course", "c+"))
    check("no mention is no mention", not av.mentioned("nothing here", "ACEP"))


def test_engines():
    srv, base = serve()
    StandIn.seen.clear()
    StandIn.answers = ["ACEP and Medscape offer it.", "Try medscape.", "No names at all.", "ERR", "ACEP again"]
    engine = av.OllamaEngine("m1", base)
    res = av.run(["q1", "q2"], engine, ["ACEP", "Medscape", "Other"], repeats=3)
    q1, q2 = res["q1"], res["q2"]
    check("answers are counted per question", q1["answers"] == 3 and q1["counts"] == {"ACEP": 1, "Medscape": 2, "Other": 0})
    check("an engine error is an error and never a miss", q2["answers"] == 2 and q2["errors"] == 1 and q2["counts"]["ACEP"] == 1)
    check("the ollama request names the model, turns streaming off and sends the system prompt", StandIn.seen[0][0] == "/api/chat" and StandIn.seen[0][2]["model"] == "m1" and StandIn.seen[0][2]["stream"] is False and StandIn.seen[0][2]["messages"][0]["content"] == av.SYSTEM)

    StandIn.seen.clear()
    StandIn.answers = ["Use ACEP."]
    out = av.OpenAIEngine("m2", base + "/v1", "sekret").ask("q")
    check("the OpenAI compatible engine sends the key and reads the choice", out == "Use ACEP." and StandIn.seen[0][1] == "Bearer sekret" and StandIn.seen[0][0] == "/v1/chat/completions")
    srv.shutdown()


def test_cited_domains():
    check("a site is kept once with www removed and the name folded to lower case",
          av.cited_domains({"citations": ["https://www.ACEP.org/a", "https://acep.org/b", "http://medscape.com/c"]}) == ["acep.org", "medscape.com"])
    check("an entry that is not a web address is dropped", av.cited_domains({"citations": ["acep.org", 7, None, "ftp://x.org/f", "https://ok.org/p"]}) == ["ok.org"])
    check("search_results are read when there are no citations", av.cited_domains({"search_results": [{"url": "https://a.org/x"}, "junk", {"title": "no url"}]}) == ["a.org"])
    check("citations win over search_results", av.cited_domains({"citations": ["https://a.org/x"], "search_results": [{"url": "https://b.org/y"}]}) == ["a.org"])
    check("a reply with neither cites nothing", av.cited_domains({}) == [] and av.cited_domains({"citations": []}) == [])
    check("a port or a user name does not change the site", av.cited_domains({"citations": ["https://user@Example.com:8443/p"]}) == ["example.com"])


def test_perplexity():
    srv, base = serve()
    StandIn.seen.clear()
    StandIn.answers = ["ACEP and Medscape.", "Only Medscape.", "ERR", "ACEP"]
    StandIn.extra = [{"citations": ["https://www.acep.org/x", "https://medscape.com/y"]},
                     {"citations": ["https://medscape.com/z"], "search_results": [{"url": "https://other.org/q"}]},
                     {}, {"search_results": [{"url": "https://acep.org/w"}]}]
    engine = av.PerplexityEngine("sonar", "pplx-secret", base)
    check("the engine names itself and the model", engine.label == "Perplexity Sonar API, model sonar")
    res = av.run(["q1", "q2"], engine, ["ACEP", "Medscape"], repeats=2)
    check("the request goes to chat completions with the key and the model", StandIn.seen[0][0] == "/chat/completions" and StandIn.seen[0][1] == "Bearer pplx-secret" and StandIn.seen[0][2]["model"] == "sonar")
    check("the request carries the system prompt and the question", StandIn.seen[0][2]["messages"][0]["content"] == av.SYSTEM and StandIn.seen[0][2]["messages"][1] == {"role": "user", "content": "q1"})
    check("names are counted as for any engine", res["q1"]["counts"] == {"ACEP": 1, "Medscape": 2})
    check("cited sites are counted per answer", res["q1"]["domains"] == {"acep.org": 1, "medscape.com": 2})
    check("a failed call is an error with no citations", res["q2"]["errors"] == 1 and res["q2"]["answers"] == 1 and res["q2"]["domains"] == {"acep.org": 1})
    srv.shutdown()


def test_report():
    results_ = {"q1": {"answers": 3, "errors": 0, "counts": {"A": 3, "B": 0}}, "q2": {"answers": 2, "errors": 1, "counts": {"A": 1, "B": 0}}}
    text = av.report(results_, ["A", "B"], "a test engine", "2000-01-01", 3)
    check("the report totals answers and errors", "5 answers, 1 errors" in text)
    check("the report gives the rate and the interval", "| A | 4 of 5 | 80% |" in text and "| B | 0 of 5 | 0% | 0% to 43% |" in text)
    check("the report names the engine honestly and the per question counts", "a test engine" in text and "| q2 | 2 | 1 | 0 |" in text)
    empty = av.report({"q": {"answers": 0, "errors": 3, "counts": {"A": 0}}}, ["A"], "e", "2000-01-01", 3)
    check("no answers gives n/a and not a rate of zero", "n/a" in empty)
    check("an engine that cites nothing gets no sources table", "Sites the engine cited" not in text)
    cited = av.report({"q1": {"answers": 4, "errors": 0, "counts": {"A": 0}, "domains": {"b.org": 3, "a.org": 1}}, "q2": {"answers": 1, "errors": 0, "counts": {"A": 0}, "domains": {"b.org": 1, "a.org": 1}}},
                      ["A"], "e", "2000-01-01", 3)
    check("the sources table counts across questions, most cited first", "| b.org | 4 of 5 | 80% |" in cited and "| a.org | 2 of 5 | 40% |" in cited and cited.index("b.org") < cited.index("a.org"))
    many = av.report({"q": {"answers": 20, "errors": 0, "counts": {"A": 0}, "domains": {"s%02d.org" % i: 20 - i for i in range(20)}}}, ["A"], "e", "2000-01-01", 3)
    check("the sources table stops at fifteen sites", "s14.org" in many and "s15.org" not in many)


def test_cli():
    import contextlib
    import io
    import tempfile
    qf = os.path.join(tempfile.mkdtemp(prefix="avq_"), "q.txt")
    open(qf, "w", encoding="utf-8").write("q1\n")
    saved = os.environ.pop("PERPLEXITY_API_KEY", None)
    err = io.StringIO()
    code = None
    with contextlib.redirect_stderr(err):
        try:
            av.main(["--questions", qf, "--entities", "A", "--engine", "perplexity", "--model", "sonar"])
        except SystemExit as e:
            code = e.code
    check("the perplexity engine refuses to start without a key", code == 2 and "PERPLEXITY_API_KEY" in err.getvalue())
    srv, base = serve()
    StandIn.seen.clear()
    StandIn.answers = ["A is named."]
    StandIn.extra = [{"citations": ["https://a.org/p"]}]
    os.environ["PERPLEXITY_API_KEY"] = "pplx-env"
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        av.main(["--questions", qf, "--entities", "A", "--engine", "perplexity", "--model", "sonar", "--base-url", base, "--repeats", "1"])
    check("the key comes from PERPLEXITY_API_KEY and the report lists the cited site", StandIn.seen[0][1] == "Bearer pplx-env" and "| a.org | 1 of 1 | 100% |" in out.getvalue())
    srv.shutdown()
    os.environ.pop("PERPLEXITY_API_KEY", None)
    if saved is not None:
        os.environ["PERPLEXITY_API_KEY"] = saved


def main():
    test_wilson()
    test_mentioned()
    test_engines()
    test_cited_domains()
    test_perplexity()
    test_report()
    test_cli()
    ok = all(results)
    print("\n%d checks, %s" % (len(results), "all passed" if ok else "SOME FAILED"))
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
