"""Pokemon card aggregator: scraper and search.
  pip install requests
  python tcg_lookout.py scrape
  python tcg_lookout.py export
  python tcg_lookout.py search charizard
"""
import datetime as dt, json, re, sqlite3, sys, time
from urllib.robotparser import RobotFileParser
import requests

# (name, base URL, store sells only Pokemon)
STORES = [
    ("Silver Toy Shop", "https://www.silvertoyshop.co.za", False),
    ("PokePlugZA", "https://pokeplug.co.za", True),
    ("Big Bang Shop", "https://bigbangshop.co.za", False),
    ("PokeVault ZA", "https://pokevaultza.com", True),
    ("Aniware", "https://sealed.aniware.co.za", False),
    ("Card Legends", "https://cardlegends.co.za", False),
    ("PokePoke", "https://pokepoke.co.za", True),
    ("Hobby Hole", "https://hobbyhole.co.za", False),
    ("Magic and Monsters", "https://magicandmonsters.co.za", False),
    ("Legendary Loot", "https://legendaryloot.co.za", False),
    ("The Joker's House", "https://thejokershouse.com", False),
    ("Slide Gaming", "https://www.slidegaming.co.za", False),
    ("Vitika Imports", "https://vitikaimports.co.za", False),
    ("Red Claw Comix", "https://www.redclawcomix.co.za", False),
    ("The Gnarly Griffin", "https://thegnarlygriffin.com", False),
    ("Pokeverse", "https://pokeverse.co.za", False),
    ("Geekstop ZA", "https://www.gstopza.co.za", False),
]
DELAY = 3  # seconds between requests
http = requests.Session()
http.headers["User-Agent"] = "CardSearchBot/0.1 (https://tcglookout.co.za)"

def robots_for(base):
    rp = RobotFileParser()
    r = http.get(base + "/robots.txt", timeout=20)
    if r.status_code in (401, 403) or r.status_code >= 500:
        raise RuntimeError(f"robots.txt returned {r.status_code}, skipping")
    rp.parse(r.text.splitlines() if r.ok else [])
    return rp

def get_json(url, robots):
    if not robots.can_fetch(http.headers["User-Agent"], url):
        return None
    for wait in (60, 180, None):
        time.sleep(DELAY)
        r = http.get(url, timeout=30)
        if r.status_code != 429:
            break
        if wait is None:
            raise RuntimeError("store asked us to slow down")
        asked = r.headers.get("Retry-After", "")
        pause = max(wait, int(asked)) if asked.isdigit() else wait
        print(f"  store is busy, waiting {pause} seconds...")
        time.sleep(pause)
    try:
        return r.json() if r.ok else None
    except ValueError:
        return None

def shopify(base, robots):
    for page in range(1, 201):
        data = get_json(f"{base}/products.json?limit=250&page={page}", robots)
        if not data or not data.get("products"):
            return
        for p in data["products"]:
            tags = p.get("tags") or []
            extra = f"{p.get('product_type','')} {tags}"
            for v in p["variants"]:
                title = p["title"]
                if v["title"] != "Default Title":
                    title += f" - {v['title']}"
                pics = p.get("images") or []
                pic = v.get("featured_image")
                if not pic and v.get("image_id"):
                    pic = next((im for im in pics if im.get("id") == v["image_id"]), None)
                pic = pic or (pics[0] if pics else {})
                yield (title, float(v["price"]), bool(v.get("available")),
                       f"{base}/products/{p['handle']}", extra, pic.get("src", ""))

def woocommerce(base, robots):
    for page in range(1, 501):
        data = get_json(f"{base}/wp-json/wc/store/v1/products?per_page=100&page={page}", robots)
        if not data or not isinstance(data, list):
            return
        for p in data:
            pr = p["prices"]
            price = int(pr["price"]) / 10 ** pr["currency_minor_unit"]
            extra = " ".join(c["name"] for c in p.get("categories", []) + p.get("tags", []))
            pics = p.get("images") or []
            pic = (pics[0].get("thumbnail") or pics[0].get("src", "")) if pics else ""
            yield p["name"], price, p["is_in_stock"], p["permalink"], extra, pic

def database():
    db = sqlite3.connect("cards.db")
    db.execute("""CREATE TABLE IF NOT EXISTS listings(
        store TEXT, title TEXT, number TEXT, price REAL,
        in_stock INTEGER, url TEXT, seen INTEGER)""")
    if "image" not in [c[1] for c in db.execute("PRAGMA table_info(listings)")]:
        db.execute("ALTER TABLE listings ADD COLUMN image TEXT")
    return db

def scrape():
    db = database()
    for name, base, only_pokemon in STORES:
        try:
            robots = robots_for(base)
            rows = []
            for adapter in (shopify, woocommerce):
                for title, price, stock, url, extra, image in adapter(base, robots):
                    text = f"{title} {extra}".lower()
                    if not only_pokemon and not re.search(r"pok[eé]", text):
                        continue
                    m = re.search(r"\b\d{1,3}\s?/\s?\d{2,3}\b", title)
                    rows.append((name, title, m.group().replace(" ", "") if m else None,
                                 price, stock, url, int(time.time()), image))
                if rows:
                    break
            if not rows:
                print(f"{name}: nothing found, needs a custom adapter")
                continue
            with db:  # replace old data only after a full successful run
                db.execute("DELETE FROM listings WHERE store=?", (name,))
                db.executemany("INSERT INTO listings VALUES(?,?,?,?,?,?,?,?)", rows)
            print(f"{name}: {len(rows)} listings")
        except Exception as e:
            print(f"{name}: failed ({e})")

LIMIT = 20_000_000  # bytes; Cloudflare refuses files over 25 MiB

def export():
    db = database()
    names = [s[0] for s in STORES]
    unique = {}
    for store, title, price, stock, url, seen, image in db.execute(
            "SELECT store, title, price, in_stock, url, seen, image FROM listings"):
        if store not in names:
            continue
        image = image or ""
        if not image.startswith("https://") or len(image) > 300:
            image = ""
        unique[(store, url, title)] = [names.index(store), title[:150], price,
                                       int(bool(stock)), url, seen, image]
    rows = list(unique.values())

    def build():
        return ("window.CARDS = " + json.dumps(rows, separators=(",", ":"))
                + ".map(r => ({store: " + json.dumps(names) + "[r[0]], title: r[1], price: r[2], "
                "in_stock: r[3], url: r[4], seen: r[5], image: r[6]}));")

    text = build()
    if len(text.encode()) > LIMIT:  # first drop pictures of sold-out items
        for r in rows:
            if not r[3]:
                r[6] = ""
        text = build()
    if len(text.encode()) > LIMIT:  # then drop sold-out items
        rows = [r for r in rows if r[3]]
        text = build()
    while len(text.encode()) > LIMIT:  # last resort
        rows = rows[:int(len(rows) * 0.9)]
        text = build()
    with open("data.js", "w", encoding="utf-8") as f:
        f.write(text)
    for i, name in enumerate(names):
        print(f"  {name}: {sum(r[0] == i for r in rows)} unique")
    print(f"Saved {len(rows)} listings to data.js ({len(text.encode()) / 1e6:.1f} MB)")

def search(query):
    words = query.lower().split()
    where = " AND ".join(["lower(title) LIKE ?"] * len(words)) or "1"
    sql = f"""SELECT price, store, title, url, in_stock FROM listings WHERE {where}
              ORDER BY in_stock DESC, price LIMIT 30"""
    rows = database().execute(sql, [f"%{w}%" for w in words]).fetchall()
    if not rows:
        print("No matching cards found.")
    for price, store, title, url, stock in rows:
        label = "" if stock else " | SOLD OUT"
        print(f"R{price:,.2f} | {store} | {title}{label}\n    {url}")

if __name__ == "__main__":
    if sys.argv[1:2] == ["scrape"]:
        scrape()
        export()
        # VACUUM rewrites the whole database file byte-for-byte, even when almost
        # nothing changed, which bloats the git history of cards.db if done daily.
        # Doing it monthly instead keeps the file tidy without that daily cost.
        if dt.date.today().day == 1:
            database().execute("VACUUM")
    elif sys.argv[1:2] == ["export"]:
        export()
    elif sys.argv[1:2] == ["search"]:
        search(" ".join(sys.argv[2:]))
    else:
        print(__doc__)
