"""Saves daily TCGplayer market prices (via tcgcsv.com) into history/."""
import datetime as dt, json, pathlib, re, shutil, subprocess, sys, tempfile, time, urllib.request

DAYS, NEWEST_SETS = 365, 5
BUDGET_SECONDS = 90 * 60  # leave room for the scrape step and the git commit before the job's own timeout
OUT = pathlib.Path("history")

def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "TCGLookout/1.0 (tcglookout.co.za)"})
    with urllib.request.urlopen(req, timeout=120) as r:
        return r.read()

def api(path):
    time.sleep(0.2)
    return json.loads(get("https://tcgcsv.com/tcgplayer/3/" + path))["results"]

def load(name, default):
    f = OUT / name
    return json.loads(f.read_text()) if f.exists() else default

def save(name, data):
    (OUT / name).write_text(json.dumps(data, separators=(",", ":")))

if not shutil.which("7z"):
    sys.exit("history.py needs the 7z command line tool (p7zip-full), which isn't installed here.")

OUT.mkdir(exist_ok=True)
today = dt.date.today()
groups = [g for g in api("groups") if g["publishedOn"][:10] <= str(today)]
groups.sort(key=lambda g: g["publishedOn"], reverse=True)
wanted = groups[:NEWEST_SETS] + [g for g in groups[NEWEST_SETS:] if re.search(r"\b151\b", g["name"])]

index = []
for g in wanted:
    for p in api(f"{g['groupId']}/products"):
        number = next((x["value"] for x in p.get("extendedData", []) if x["name"] == "Number"), None)
        if number:
            index.append([p["name"], number, g["name"], p["productId"], g["groupId"]])
save("index.json", index)

done = set(load("dates.json", []))
data = {g["groupId"]: load(f"{g['groupId']}.json", {}) for g in wanted}
start_time = time.time()
stopped_early = False
for back in range(DAYS, 0, -1):
    if time.time() - start_time > BUDGET_SECONDS:
        print(f"time budget reached ({BUDGET_SECONDS}s); stopping for this run, will resume next time")
        stopped_early = True
        break
    day = str(today - dt.timedelta(days=back))
    if day in done:
        continue
    tmp = pathlib.Path(tempfile.mkdtemp())
    try:
        (tmp / "a.7z").write_bytes(get(f"https://tcgcsv.com/archive/tcgplayer/prices-{day}.ppmd.7z"))
        subprocess.run(["7z", "x", "-y", f"-o{tmp}", str(tmp / "a.7z"), f"{day}/3/*"],
                       check=True, stdout=subprocess.DEVNULL)
        for gid, cards in data.items():
            f = tmp / day / "3" / str(gid) / "prices"
            if f.exists():
                for p in json.loads(f.read_text())["results"]:
                    if p["marketPrice"] is not None:
                        series = cards.setdefault(str(p["productId"]), {}).setdefault(p["subTypeName"], [])
                        series.append([day, p["marketPrice"]])
                        series.sort()
        done.add(day)
        # Save after every successful day, not just at the end: if this run gets
        # cut off by the job's own time limit, today's progress isn't lost.
        for gid, cards in data.items():
            save(f"{gid}.json", cards)
        save("dates.json", sorted(done))
        print("saved", day)
    except Exception as e:
        print("skipped", day, e)
    finally:
        shutil.rmtree(tmp)
    time.sleep(0.5)

if stopped_early:
    print(f"saved {len(done)} of {DAYS} days so far; the next scheduled run will continue the backfill")
else:
    print(f"history is fully backfilled: {len(done)} days saved")
