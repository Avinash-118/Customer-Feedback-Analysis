import argparse
import json
import re
import time
from collections import deque
from dataclasses import dataclass, asdict
from typing import Any, Dict, Iterable, List, Optional, Set, Tuple, Union
from urllib.parse import urljoin, urlparse, urlunparse, urldefrag

import pandas as pd
import requests
from bs4 import BeautifulSoup


DEFAULT_START_URL = (
    "https://www.audinorthhouston.com/en/?cs:e=m&cs:q=audi%20cars&cs:m=p&cs:cid=82051442956438&cs:tv=493&cs:pro=swpadp&cs:ki=1870642889&cs:adc=13285437&cs:adg=112686641&msclkid=0d2bcefa394e1be8a7aaa600cf956388"
)

USER_AGENT = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/120.0.0.0 Safari/537.36"
)

REQUEST_TIMEOUT_S = 20
REQUEST_DELAY_S = 0.5
MAX_PAGES_DEFAULT = 200


@dataclass
class VehicleRow:
    source_url: str
    title: Optional[str] = None
    price: Optional[float] = None
    price_currency: Optional[str] = None
    availability: Optional[str] = None
    brand: Optional[str] = None
    make: Optional[str] = None
    model: Optional[str] = None
    model_year: Optional[str] = None
    trim: Optional[str] = None
    body_type: Optional[str] = None
    color: Optional[str] = None
    drivetrain: Optional[str] = None
    transmission: Optional[str] = None
    fuel_type: Optional[str] = None
    engine: Optional[str] = None
    mileage: Optional[int] = None
    vin: Optional[str] = None
    stock_number: Optional[str] = None
    image: Optional[str] = None
    description: Optional[str] = None


def normalize_url(url: str) -> str:
    # Strip fragments and normalize scheme/host casing
    url, _frag = urldefrag(url)
    parsed = urlparse(url)
    scheme = parsed.scheme or "https"
    netloc = parsed.netloc.lower()
    # Remove default ports
    if netloc.endswith(":80") and scheme == "http":
        netloc = netloc[:-3]
    if netloc.endswith(":443") and scheme == "https":
        netloc = netloc[:-4]
    # Drop tracking-only query parameters to improve de-duplication
    query = parsed.query
    if query:
        # Keep only useful parameters for inventory-like pages, drop marketing params
        kept_params = []
        for part in query.split("&"):
            if not part:
                continue
            key = part.split("=", 1)[0].lower()
            if key.startswith("utm_") or key in {"gclid", "msclkid", "fbclid", "cs:e", "cs:q", "cs:m", "cs:cid", "cs:tv", "cs:pro", "cs:ki", "cs:adc", "cs:adg"}:
                continue
            kept_params.append(part)
        query = "&".join(kept_params)
    rebuilt = urlunparse((scheme, netloc, parsed.path, parsed.params, query, ""))
    return rebuilt


def is_same_site(url: str, allowed_hosts: Set[str]) -> bool:
    host = urlparse(url).netloc.lower()
    return host in allowed_hosts


def is_candidate_inventory_path(path: str) -> bool:
    p = path.lower()
    keywords = [
        "inventory",
        "vehicle",
        "new",
        "used",
        "pre-owned",
        "preowned",
        "certified",
        "cars",
        "suv",
        "sedan",
        "coupe",
        "sportback",
        "shop",
        "search",
        "models",
    ]
    return any(k in p for k in keywords)


def request_get(url: str, session: requests.Session) -> Optional[requests.Response]:
    try:
        resp = session.get(url, timeout=REQUEST_TIMEOUT_S)
        if resp.status_code == 200:
            return resp
        return None
    except requests.RequestException:
        return None


JsonVal = Union[Dict[str, Any], List[Any], str, int, float, bool, None]


def iter_json_nodes(val: JsonVal) -> Iterable[Tuple[Optional[str], Dict[str, Any]]]:
    if isinstance(val, dict):
        node_type = val.get("@type")
        if node_type and isinstance(node_type, str):
            yield node_type, val
        # Traverse children and @graph
        for key, child in val.items():
            if key in {"@graph", "mainEntity"}:
                for n in iter_json_nodes(child):
                    yield n
            elif isinstance(child, (dict, list)):
                for n in iter_json_nodes(child):
                    yield n
    elif isinstance(val, list):
        for item in val:
            for n in iter_json_nodes(item):
                yield n


PRICE_RE = re.compile(r"\$\s*([0-9]{1,3}(?:,[0-9]{3})*(?:\.[0-9]{2})?)")
MILEAGE_RE = re.compile(r"([0-9]{1,3}(?:,[0-9]{3})+)\s*(?:mi|miles)\b", re.I)
VIN_RE = re.compile(r"\b([A-HJ-NPR-Z0-9]{17})\b")


def parse_price(text: str) -> Optional[float]:
    m = PRICE_RE.search(text)
    if not m:
        return None
    try:
        return float(m.group(1).replace(",", ""))
    except ValueError:
        return None


def extract_meta(soup: BeautifulSoup) -> Dict[str, str]:
    out: Dict[str, str] = {}
    for p in soup.find_all("meta"):
        name = (p.get("property") or p.get("name") or "").lower()
        content = (p.get("content") or "").strip()
        if not name or not content:
            continue
        out[name] = content
    return out


def coalesce_str(*vals: Optional[str]) -> Optional[str]:
    for v in vals:
        if v and isinstance(v, str):
            vv = v.strip()
            if vv:
                return vv
    return None


def to_int(val: Any) -> Optional[int]:
    if val is None:
        return None
    try:
        if isinstance(val, str):
            return int(val.replace(",", "").strip())
        return int(val)
    except Exception:
        return None


VEHICLE_TYPES = {"Vehicle", "Car", "Automobile"}


def row_from_ldjson(node: Dict[str, Any], page_url: str) -> VehicleRow:
    # Extract from a Vehicle-like node
    offers = node.get("offers") if isinstance(node.get("offers"), dict) else None
    price = None
    price_currency = None
    availability = None
    if offers:
        price = offers.get("price") or offers.get("priceSpecification", {}).get("price")
        price_currency = offers.get("priceCurrency") or offers.get("priceSpecification", {}).get("priceCurrency")
        availability = offers.get("availability")
    name = node.get("name") or node.get("model") or node.get("vehicleModel"),
    brand = None
    make = None
    brand_val = node.get("brand")
    if isinstance(brand_val, dict):
        brand = brand_val.get("name")
        make = brand
    elif isinstance(brand_val, str):
        brand = brand_val
        make = brand
    make = make or node.get("manufacturer")

    mileage_val = node.get("mileageFromOdometer")
    mileage = None
    if isinstance(mileage_val, dict):
        mileage = to_int(mileage_val.get("value"))
    elif isinstance(mileage_val, (int, str)):
        mileage = to_int(mileage_val)

    image_val = node.get("image")
    image = None
    if isinstance(image_val, list) and image_val:
        image = str(image_val[0])
    elif isinstance(image_val, str):
        image = image_val

    return VehicleRow(
        source_url=page_url,
        title=coalesce_str(node.get("name"), node.get("model")),
        price=float(price) if isinstance(price, (int, float, str)) and str(price).strip() else None,
        price_currency=price_currency,
        availability=availability,
        brand=brand,
        make=make,
        model=coalesce_str(node.get("model"), node.get("vehicleModel")),
        model_year=coalesce_str(node.get("modelDate"), node.get("vehicleModelDate"), node.get("year")),
        trim=node.get("trim"),
        body_type=node.get("bodyType") or node.get("bodyStyle"),
        color=node.get("color"),
        drivetrain=node.get("driveWheelConfiguration") or node.get("drivetrain"),
        transmission=node.get("vehicleTransmission") or node.get("transmission"),
        fuel_type=node.get("fuelType"),
        engine=node.get("engine") if isinstance(node.get("engine"), str) else None,
        mileage=mileage,
        vin=node.get("vehicleIdentificationNumber") or node.get("vin"),
        stock_number=node.get("sku") or node.get("mpn") or node.get("itemNumber"),
        image=image,
        description=node.get("description"),
    )


def merge_row_with_fallbacks(row: VehicleRow, soup: BeautifulSoup, page_url: str) -> VehicleRow:
    meta = extract_meta(soup)
    # Title fallback
    row.title = row.title or meta.get("og:title") or (soup.title.string.strip() if soup.title else None)
    # Image fallback
    row.image = row.image or meta.get("og:image")
    # Description fallback
    row.description = row.description or meta.get("description") or meta.get("og:description")
    # Price fallback via page text
    if row.price is None:
        text = soup.get_text(" ", strip=True)
        price_guess = parse_price(text)
        if price_guess:
            row.price = price_guess
            row.price_currency = row.price_currency or "USD"
    # VIN fallback via regex
    if not row.vin:
        text = soup.get_text(" ", strip=True)
        m = VIN_RE.search(text)
        if m:
            row.vin = m.group(1)
    # Mileage fallback
    if row.mileage is None:
        text = soup.get_text(" ", strip=True)
        mm = MILEAGE_RE.search(text)
        if mm:
            row.mileage = to_int(mm.group(1))
    # Brand/make fallback from domain
    if not row.brand:
        row.brand = "Audi"
        row.make = row.make or "Audi"
    return row


def is_vehicle_like_node(node_type: Optional[str], node: Dict[str, Any]) -> bool:
    if not node_type:
        return False
    t = node_type.lower()
    if t in {"vehicle", "car", "automobile"}:
        return True
    if t == "product":
        # Heuristic: products with vehicle attributes
        for key in ("vehicleIdentificationNumber", "vin", "mileageFromOdometer", "model", "vehicleModel"):
            if key in node:
                return True
    return False


def extract_vehicle_rows_from_soup(soup: BeautifulSoup, page_url: str) -> List[VehicleRow]:
    rows: List[VehicleRow] = []
    for script in soup.find_all("script", attrs={"type": "application/ld+json"}):
        content = script.string or script.get_text()
        if not content:
            continue
        try:
            data = json.loads(content)
        except json.JSONDecodeError:
            # Try to sanitize minor trailing commas or invalid escapes
            sanitized = content.replace("\n", " ")
            try:
                data = json.loads(sanitized)
            except Exception:
                continue
        for node_type, node in iter_json_nodes(data):
            if isinstance(node, dict) and is_vehicle_like_node(node_type, node):
                row = row_from_ldjson(node, page_url)
                rows.append(row)
    return rows


def discover_links(soup: BeautifulSoup, base_url: str, allowed_hosts: Set[str]) -> List[str]:
    found: List[str] = []
    for a in soup.find_all("a", href=True):
        href = a["href"].strip()
        if href.startswith("javascript:") or href.startswith("mailto:"):
            continue
        abs_url = urljoin(base_url, href)
        abs_url = normalize_url(abs_url)
        if not is_same_site(abs_url, allowed_hosts):
            continue
        # Limit to paths that look relevant to inventory/vehicles
        if not is_candidate_inventory_path(urlparse(abs_url).path):
            continue
        found.append(abs_url)
    # Deduplicate while preserving order
    seen = set()
    unique = []
    for u in found:
        if u not in seen:
            unique.append(u)
            seen.add(u)
    return unique


def crawl(start_url: str, max_pages: int = MAX_PAGES_DEFAULT) -> List[VehicleRow]:
    start_url = normalize_url(start_url)
    parsed = urlparse(start_url)
    allowed_hosts = {parsed.netloc.lower(), parsed.netloc.lower().replace("www.", ""), f"www.{parsed.netloc.lower().replace('www.', '')}"}

    session = requests.Session()
    session.headers.update({
        "User-Agent": USER_AGENT,
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.9",
    })

    to_visit: deque[str] = deque([start_url])
    visited: Set[str] = set()
    collected: List[VehicleRow] = []

    pages_processed = 0

    while to_visit and pages_processed < max_pages:
        url = to_visit.popleft()
        if url in visited:
            continue
        visited.add(url)

        resp = request_get(url, session)
        if not resp or not resp.text:
            continue

        soup = BeautifulSoup(resp.text, "lxml")

        # Extract rows on this page
        rows = extract_vehicle_rows_from_soup(soup, url)
        if rows:
            for r in rows:
                merged = merge_row_with_fallbacks(r, soup, url)
                collected.append(merged)

        # Discover more pages to visit
        for link in discover_links(soup, url, allowed_hosts):
            if link not in visited:
                to_visit.append(link)

        pages_processed += 1
        time.sleep(REQUEST_DELAY_S)

    # Deduplicate by VIN if present, else by (title, price, source_url)
    final_rows: List[VehicleRow] = []
    seen_keys: Set[Tuple] = set()
    for r in collected:
        key = (r.vin or "", r.title or "", r.price or 0.0, r.source_url)
        if key in seen_keys:
            continue
        seen_keys.add(key)
        final_rows.append(r)

    return final_rows


def rows_to_dataframe(rows: List[VehicleRow]) -> pd.DataFrame:
    data = [asdict(r) for r in rows]
    df = pd.DataFrame(data)
    # Preferred column order
    columns = [
        "source_url",
        "title",
        "price",
        "price_currency",
        "availability",
        "brand",
        "make",
        "model",
        "model_year",
        "trim",
        "body_type",
        "color",
        "drivetrain",
        "transmission",
        "fuel_type",
        "engine",
        "mileage",
        "vin",
        "stock_number",
        "image",
        "description",
    ]
    # Reindex if possible
    existing = [c for c in columns if c in df.columns]
    remaining = [c for c in df.columns if c not in existing]
    return df[existing + remaining]


def main():
    parser = argparse.ArgumentParser(description="Scrape Audi North Houston inventory to CSV")
    parser.add_argument("--start-url", default=DEFAULT_START_URL, help="Start URL to crawl")
    parser.add_argument("--max-pages", type=int, default=MAX_PAGES_DEFAULT, help="Maximum number of pages to crawl")
    parser.add_argument("--output", default="audi_north_houston_inventory.csv", help="Output CSV filename")
    args = parser.parse_args()

    print(f"Starting crawl from: {args.start_url}")
    rows = crawl(args.start_url, max_pages=args.max_pages)
    if not rows:
        print("No vehicle data found. Try increasing --max-pages or a different start URL.")
    else:
        print(f"Collected {len(rows)} records. Writing CSV...")
    df = rows_to_dataframe(rows)
    df.to_csv(args.output, index=False)
    print(f"Saved CSV to: {args.output}")


if __name__ == "__main__":
    main()
