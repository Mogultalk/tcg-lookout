"""Saves today's TCGplayer market prices (via tcgcsv.com) into history/, one point per day.
The old daily archive was withdrawn, so history builds up from the first run."""
import datetime as dt, json, pathlib, re, time, urllib.request

DAYS, NEWEST_SETS = 365, 5
OUT = pathlib.Path("history")

def api(path):
    time.sleep(0.2)
    req = urllib.request.Request("https://tcgcsv.com/tcgplayer/3/" + path,
                                 headers={"User-Agent": "TCGLookout/1.0 (tcglookout.co.za)"})
    with urllib.request.urlopen(req, timeout=120) as r:
        return json.loads(r.read())["results"]

def load(name, default):
    f = OUT / name
    return json.loads(f.read_text()) if f.exists() else default

def save(name, data):
    (OUT / name).write_text(json.dumps(data, separators=(",", ":")))

OUT.mkdir(exist_ok=True)
today = str(dt.datetime.now(dt.timezone.utc).date())
groups = sorted((g for g in api("groups") if g["publishedOn"][:10] <= today),
                key=lambda g: g["publishedOn"], reverse=True)
wanted = [g for i, g in enumerate(groups)
          if i < NEWEST_SETS or re.search(r"\b151\b", g["name"]) or (OUT / f"{g['groupId']}.json").exists()]

index = []
for g in wanted:
    gid = g["groupId"]
    for p in api(f"{gid}/products"):
        number = next((x["value"] for x in p.get("extendedData", []) if x["name"] == "Number"), None)
        if number:
            index.append([p["name"], number, g["name"], p["productId"], gid])
    cards = load(f"{gid}.json", {})
    for p in api(f"{gid}/prices"):
        if p["marketPrice"] is not None:
            series = cards.setdefault(str(p["productId"]), {}).setdefault(p["subTypeName"], [])
            series[:] = [x for x in series if x[0] != today][-(DAYS - 1):] + [[today, p["marketPrice"]]]
    save(f"{gid}.json", cards)
    print("saved", g["name"], len(cards), "products")
save("index.json", index)
print("done for", today)
