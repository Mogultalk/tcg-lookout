"""Saves daily TCGplayer market prices (via tcgcsv.com) into history/."""
import datetime as dt, json, pathlib, re, shutil, subprocess, sys, tempfile, time, urllib.request

DAYS, NEWEST_SETS, MIN_PRODUCTS = 365, 8, 60
BUDGET_SECONDS = 90 * 60  # leave room for the scrape step and the git commit before the job's own timeout
OUT = pathlib.Path("history")

# TCGplayer's own "publishedOn" date for a product group often reflects when
# that group was added or changed in TCGplayer's catalog, not when the set
# was actually released, so sorting by it alone can surface small side
# products (theme decks, promo tins, old kits) ahead of real current sets.
# A name denylist plus a minimum product count filters those out: genuine
# booster sets almost always have far more unique cards than a kit or tin.
NAME_DENYLIST = re.compile(
    r"\b(POP Series|Trainer Kit|Theme Deck|Battle Deck|Starter Set|Deck Kit|"
    r"Build ?& ?Battle|Elite Trainer|Premium Collection|Battle Academy|"
    r"Blister|Tin\b)\b", re.I)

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
groups = [g for g in api("groups") if g["publishedOn"][:10] <= str(today) and not NAME_DENYLIST.search(g["name"])]
groups.sort(key=lambda g: g["publishedOn"], reverse=True)

# Look further down the sorted list than we need, in case some candidates
# turn out to be small once we actually check their product count.
chosen, products_by_group = [], {}
for g in groups:
    if len(chosen) >= NEWEST_SETS:
        break
    products = api(f"{g['groupId']}/products")
    if len(products) >= MIN_PRODUCTS:
        chosen.append(g)
        products_by_group[g["groupId"]] = products

wanted = chosen + [g for g in groups if g not in chosen and re.search(r"\b151\b", g["name"])]

index = []
for g in wanted:
    products = products_by_group.get(g["groupId"]) or api(f"{g['groupId']}/products")
    for p in products:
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
                        # Idempotent: if this exact day is already recorded (e.g. a
                        # rerun after dates.json somehow didn't get saved last time),
                        # update it in place instead of adding a duplicate entry.
                        for row in series:
                            if row[0] == day:
                                row[1] = p["marketPrice"]
                                break
                        else:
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
