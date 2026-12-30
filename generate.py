"""Génère dark.svg et light.svg à partir de config.toml, du dossier art et de l'API GitHub.

Sans GITHUB_TOKEN, le script réutilise les derniers chiffres connus (stats.json).
Aucune dépendance : Python 3.11 ou plus suffit.
"""
import json
import os
import tomllib
import urllib.request
from datetime import date
from html import escape
from itertools import groupby
from pathlib import Path

ROOT = Path(__file__).parent
CW, LH = 9.0, 28          # largeur d'un caractère, hauteur d'une ligne
PAD, ART, GAP, INFO = 24, 50, 3, 56   # marges (px), puis largeurs en caractères
ART_PAD = 12              # marge au-dessus et en dessous du dessin (px)


# ---------- Statistiques ----------
def gql(query, **variables):
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": query, "variables": variables}).encode(),
        headers={"Authorization": f"Bearer {os.environ['GITHUB_TOKEN']}"},
    )
    with urllib.request.urlopen(req, timeout=60) as r:
        body = json.load(r)
    if body.get("errors"):
        raise RuntimeError(body["errors"])
    return body["data"]


def fetch_stats(login, ignore):
    user = gql("""query($login:String!){ user(login:$login){
        id createdAt followers{totalCount}
        repositoriesContributedTo(first:1, contributionTypes:[COMMIT,PULL_REQUEST]){totalCount}
        repositories(first:100, ownerAffiliations:OWNER, privacy:PUBLIC){
          totalCount nodes{name isFork stargazerCount}}}}""", login=login)["user"]
    own = [r for r in user["repositories"]["nodes"] if not r["isFork"]]
    commits = add = rem = 0
    for repo in own:
        cursor = None
        while True:
            ref = gql("""query($o:String!,$n:String!,$id:ID!,$c:String){
                repository(owner:$o,name:$n){defaultBranchRef{target{... on Commit{
                  history(first:100,after:$c,author:{id:$id}){
                    totalCount pageInfo{hasNextPage endCursor}
                    nodes{additions deletions}}}}}}}""",
                      o=login, n=repo["name"], id=user["id"], c=cursor
                      )["repository"]["defaultBranchRef"]
            if not ref:                      # dépôt vide
                break
            h = ref["target"]["history"]
            if cursor is None:
                commits += h["totalCount"]
            if repo["name"] not in ignore:
                add += sum(c["additions"] for c in h["nodes"])
                rem += sum(c["deletions"] for c in h["nodes"])
            if not h["pageInfo"]["hasNextPage"]:
                break
            cursor = h["pageInfo"]["endCursor"]
    return {
        "created": user["createdAt"][:10],
        "repos": user["repositories"]["totalCount"],
        "contributed": user["repositoriesContributedTo"]["totalCount"],
        "stars": sum(r["stargazerCount"] for r in own),
        "commits": commits,
        "followers": user["followers"]["totalCount"],
        "add": add,
        "del": rem,
    }


def uptime(created, today=None):
    if not created:
        return "..."
    a, b = date.fromisoformat(created), today or date.today()
    months = (b.year - a.year) * 12 + b.month - a.month - (b.day < a.day)
    y, m = (a.year * 12 + a.month - 1 + months) // 12, (a.month - 1 + months) % 12 + 1
    day = a.day
    while True:
        try:
            anchor = date(y, m, day)
            break
        except ValueError:                   # ex. 31 février
            day -= 1
    parts = [(months // 12, "year"), (months % 12, "month"), ((b - anchor).days, "day")]
    return ", ".join(f"{n} {u}{'s' if n != 1 else ''}" for n, u in parts)


# ---------- Dessin ----------
class Card:
    def __init__(self):
        self.out = []

    def put(self, col, row, text, cls):
        """Place un texte sur la grille. textLength garde l'alignement quelle que soit la police."""
        body = text.lstrip(" ")
        col += len(text) - len(body)
        body = body.rstrip(" ")
        if body:
            self.out.append(
                f'<text x="{PAD + col * CW:g}" y="{PAD + 15 + row * LH}" class="{cls}" '
                f'textLength="{len(body) * CW:g}" lengthAdjust="spacingAndGlyphs">{escape(body)}</text>')


def field(card, col, row, width, key, value):
    """Clé: ........ valeur (alignée à droite)"""
    dots = width - len(key) - len(value) - 3
    if dots < 0:
        raise SystemExit(f"Ligne trop longue de {-dots} caractère(s) : {key}: {value}")
    card.put(col, row, key + ":", "k")
    card.put(col + len(key) + 2, row, "." * dots, "d")
    card.put(col + width - len(value), row, value, "v")


def shade(bg, fg, level):
    """Mélange fond / encre : 0 = discret, 7 = plein."""
    k = 0.30 + 0.70 * level / 7
    a, b = (tuple(int(c[i:i + 2], 16) for i in (1, 3, 5)) for c in (bg, fg))
    return "#" + "".join(f"{round(x + (y - x) * k):02x}" for x, y in zip(a, b))


def portrait(theme, height):
    """Le dessin : un fichier de caractères, et un fichier de nuances (0-7, ou a-h pour l'accent)."""
    chars = (ROOT / "art" / f"{theme}.txt").read_text(encoding="utf-8").splitlines()
    tones = (ROOT / "art" / f"{theme}.tones.txt").read_text(encoding="utf-8").splitlines()
    cols = max(map(len, chars))
    cw = min(ART * CW / cols, (height - 2 * ART_PAD) / len(chars) / 2)
    x0, y0 = PAD + (ART * CW - cols * cw) / 2, (height - len(chars) * cw * 2) / 2
    out = [f'<style>.art text{{font-size:{cw / 0.6:.2f}px}}</style><g class="art">']
    for i, (line, tone) in enumerate(zip(chars, tones)):
        cells = [(j, c, t) for j, (c, t) in enumerate(zip(line, tone)) if c != " "]
        if not cells:
            continue
        xs = " ".join(f"{x0 + j * cw:.1f}" for j, _, _ in cells)   # un x par caractère
        spans = "".join(f'<tspan class="g{t}">{escape("".join(c for _, c, _ in run))}</tspan>'
                        for t, run in ((t, list(r)) for t, r in groupby(cells, lambda c: c[2])))
        out.append(f'<text x="{xs}" y="{y0 + (i + 0.78) * cw * 2:.1f}">{spans}</text>')
    return "\n".join(out + ["</g>"])


def render(cfg, stats, theme):
    num = lambda k: "..." if stats[k] is None else f"{stats[k]:,}"
    values = {k: num(k) for k in ("repos", "contributed", "stars", "commits", "followers")}
    values["uptime"] = uptime(stats["created"])

    def fill(s):
        for k, v in values.items():
            s = s.replace("{" + k + "}", v)
        return s

    card, x0, right = Card(), ART + GAP, ART + GAP + INFO
    lines = cfg["lines"]
    rows = len(lines) + 2

    def heading(row, title):
        card.put(x0, row, title, "t")
        a, b = PAD + (x0 + len(title) + 1) * CW, PAD + right * CW
        card.out.append(f'<path d="M{a:g} {PAD + 10 + row * LH}H{b:g}" class="r"/>')

    row = 0.5
    heading(row, cfg["title"])
    for line in lines:
        row += 1
        if not line:
            continue
        if line[0].startswith("# "):
            heading(row, "- " + line[0][2:])
            continue
        card.put(x0, row, ".", "d")
        x, width = x0 + 2, INFO - 2
        if line[0] == "@loc":
            total = "..." if stats["add"] is None else f"{stats['add'] - stats['del']:,}"
            plus, minus = num("add") + "++", num("del") + "--"
            tail = len(plus) + len(minus) + 7
            field(card, x, row, width - tail, "Lines of Code", total)
            c = right - tail + 1
            card.put(c, row, "(", "t")
            card.put(c + 2, row, plus, "p")
            card.put(c + 2 + len(plus), row, ",", "t")
            card.put(c + 4 + len(plus), row, minus, "m")
            card.put(right - 1, row, ")", "t")
        elif len(line) == 4:                 # deux champs sur la même ligne
            half = 33
            field(card, x, row, half, line[0], fill(line[1]))
            card.put(x + half + 1, row, "|", "t")
            field(card, x + half + 3, row, width - half - 3, line[2], fill(line[3]))
        else:
            field(card, x, row, width, line[0], fill(line[1]))

    w, h, t = PAD * 2 + right * CW, PAD * 2 + rows * LH, cfg[theme]
    shades = "".join(f".g{n}{{fill:{shade(t['bg'], t['ink'], n)}}}.g{c}{{fill:{shade(t['bg'], t['accent'], n)}}}"
                     for n, c in enumerate("abcdefgh"))
    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w:g} {h}" width="{w:g}" height="{h}">
<style>
text{{font:15px ui-monospace,SFMono-Regular,"SF Mono",Menlo,Consolas,"Liberation Mono","DejaVu Sans Mono",monospace;white-space:pre}}
.t{{fill:{t['text']}}}.k{{fill:{t['key']}}}.v{{fill:{t['value']}}}.d{{fill:{t['dots']}}}
.p{{fill:{t['add']}}}.m{{fill:{t['del']}}}.r{{stroke:{t['dots']};fill:none}}
{shades}
</style>
<rect width="100%" height="100%" rx="14" fill="{t['bg']}"/>
{portrait(theme, h)}
{chr(10).join(card.out)}
</svg>
"""


def main():
    cfg = tomllib.loads((ROOT / "config.toml").read_text(encoding="utf-8"))
    cache = ROOT / "stats.json"
    stats = json.loads(cache.read_text())
    if os.environ.get("GITHUB_TOKEN"):
        stats = fetch_stats(cfg["login"], cfg["ignore_loc"])
        cache.write_text(json.dumps(stats, indent=2) + "\n")
    for theme in ("dark", "light"):
        (ROOT / f"{theme}.svg").write_text(render(cfg, stats, theme), encoding="utf-8")


if __name__ == "__main__":
    main()
