"""
AutoCurate — alternative to AfterQuery's expert data curation,
powered by Karpathy's autoresearch autonomous loop pattern.
"""
import json
import time

from flask import Flask, Response, jsonify, render_template, request

import research_loop as rl

app = Flask(__name__)


# --------------------------------------------------------------------------- #
# Routes                                                                        #
# --------------------------------------------------------------------------- #

@app.route("/")
def index():
    return render_template("index.html")


@app.route("/api/sessions", methods=["POST"])
def create_session():
    body = request.get_json(force=True)
    domain = (body.get("domain") or "").strip()
    task = (body.get("task") or "").strip()
    if not domain or not task:
        return jsonify({"error": "domain and task are required"}), 400

    criteria = [c.strip() for c in body.get("quality_criteria", []) if c.strip()]
    target = max(1, min(int(body.get("target_count", 10)), 100))
    model = body.get("model", "claude-sonnet-4-6")

    session = rl.create_session(
        domain=domain,
        task=task,
        quality_criteria=criteria,
        target_count=target,
        model=model,
    )
    return jsonify({"session_id": session.session_id}), 201


@app.route("/api/sessions/<sid>")
def get_session(sid: str):
    session = rl.get_session(sid)
    if session is None:
        return jsonify({"error": "not found"}), 404
    return jsonify(session.snapshot())


@app.route("/api/sessions/<sid>/stream")
def stream_session(sid: str):
    """Server-Sent Events endpoint — pushes loop events to the browser."""
    session = rl.get_session(sid)
    if session is None:
        return jsonify({"error": "not found"}), 404

    def generate():
        cursor = 0
        while True:
            with session._lock:
                events = session.events[cursor:]
                done = session.completed
                cursor += len(events)

            for ev in events:
                yield f"data: {json.dumps(ev)}\n\n"

            if done and not events:
                yield "data: {\"type\": \"eof\"}\n\n"
                break

            time.sleep(0.1)

    return Response(
        generate(),
        mimetype="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@app.route("/api/sessions/<sid>/export")
def export_session(sid: str):
    session = rl.get_session(sid)
    if session is None:
        return jsonify({"error": "not found"}), 404

    fmt = request.args.get("format", "jsonl")
    examples = [
        {k: v for k, v in ex.items() if not k.startswith("_")}
        for ex in session.accepted
    ]

    if fmt == "json":
        return Response(
            json.dumps(examples, indent=2),
            mimetype="application/json",
            headers={"Content-Disposition": f'attachment; filename="dataset_{sid[:8]}.json"'},
        )

    # default: JSONL (one example per line — standard for LLM fine-tuning)
    lines = "\n".join(json.dumps(ex) for ex in examples)
    return Response(
        lines,
        mimetype="application/x-ndjson",
        headers={"Content-Disposition": f'attachment; filename="dataset_{sid[:8]}.jsonl"'},
    )


if __name__ == "__main__":
    app.run(debug=True, port=5000)
