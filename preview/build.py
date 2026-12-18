import base64
import json
import sys
from pathlib import Path

src = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(src))
from classroom.examples import answer, question, samples

read = lambda file: (src / file).read_text()


def embed(file, mime):
    return (
        "data:"
        + mime
        + ";base64,"
        + base64.b64encode((src / file).read_bytes()).decode()
    )


css = read("static/style.css").replace(
    "dm.woff2", embed("static/dm.woff2", "font/woff2")
)
data = (
    "const examples="
    + json.dumps(samples)
    + ",exampleReply="
    + json.dumps(answer)
    + ",exampleQuestion="
    + json.dumps(question)
    + ";"
)
from classroom.audio import generate

clips = {
    i + 1: [
        "data:audio/mpeg;base64," + base64.b64encode(generate(h + ". " + t)).decode()
        for h, t in row[4]
    ]
    for i, row in enumerate(samples)
}
data += "const audioExamples=" + json.dumps(clips) + ";"
js = "\n".join(
    [read("static/icons.js"), data, read("preview/simulate.js"), read("static/app.js")]
)
html = (
    read("templates/index.html")
    .replace("{% csrf_token %}", "")
    .replace('<script src="/static/basic.js"></script>', "")
    .replace('<link rel="manifest" href="/static/manifest.webmanifest">', "")
    .replace(
        '<link rel="stylesheet" href="/static/style.css">', "<style>" + css + "</style>"
    )
)
html = html[: html.index("<script")] + "<script>" + js + "</script></body></html>"
for svg in ["mark", "study"]:
    html = html.replace(
        "/static/" + svg + ".svg", embed("static/" + svg + ".svg", "image/svg+xml")
    )
html = html.replace(
    '<a href="/text/">Use the text-only library</a>',
    "<p>Open this interactive demo in a browser with JavaScript enabled.</p>",
)
for license in ["Lucide", "DM-Sans"]:
    html += (
        "\n<!-- "
        + read("static/" + license + "-LICENSE.txt").replace("--", "- -")
        + " -->"
    )
Path(sys.argv[1]).write_text(html)
