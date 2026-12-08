"""Read-only OPRAmachine bodycam discovery and CSV export."""
import argparse
import csv
from datetime import date, datetime
from html.parser import HTMLParser
from itertools import islice
from pathlib import Path
import re
import sys
import time
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urljoin, urlsplit
from urllib.request import Request, urlopen
from xml.etree import ElementTree

BASE = "https://www.opramachine.com"
HOSTS = {"www.opramachine.com", "opramachine.com", "requests.opramachine.com"}
QUERIES = ("shoplifting", '"retail theft"', "fraud", "arrest",
           'filetype:mp4', '"Evidence Download Link"', '"BWC - Redacted"')
FIELDS = ("Case", "Agency", "Date", "Case number", "Duration", "Previous fees",
          "Processing evidence", "Request URL", "Download URL", "Download status",
          "Commercial reuse status", "Viral potential")
UNKNOWN = "Unknown"
ATOM = "{http://www.w3.org/2005/Atom}"
MEDIA = re.compile(r"\.(?:mp4|webm|mov)(?:$|[? ])", re.I)


class Page(HTMLParser):
    def __init__(self, html):
        super().__init__(convert_charrefs=True)
        self.blocks = []
        self.current = None
        self.depth = 0
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "div":
            if self.current is not None:
                self.depth += 1
            elif "incoming" in attrs.get("class", "").split():
                self.current = ([], [])
                self.depth = 1
        if tag == "a" and self.current is not None and attrs.get("href"):
            self.current[1].append(attrs["href"])

    def handle_data(self, data):
        if self.current is not None:
            self.current[0].append(data)

    def handle_endtag(self, tag):
        if tag == "div" and self.current is not None:
            self.depth -= 1
            if self.depth == 0:
                self.blocks.append((" ".join(" ".join(self.current[0]).split()), self.current[1]))
                self.current = None


def fetch(url, method="GET", limit=2_000_000, headers=None):
    time.sleep(2)
    request = Request(url, method=method, headers={
        "User-Agent": "BodycamStudioDiscovery/1.0", **(headers or {})
    })
    with urlopen(request, timeout=15) as response:
        return response.read(limit), response.headers, response.geturl()


def safe_link(link, request_url):
    url = urljoin(request_url, link)
    parts = urlsplit(url)
    host = parts.hostname or ""
    if parts.scheme != "https" or parts.username or parts.password:
        return ""
    if host in HOSTS and "/attach/" in parts.path and MEDIA.search(parts.path):
        return url
    if host.endswith(".evidence.com") and "/axon/" in parts.path:
        return url
    if host == "drive.google.com" and parts.path.startswith("/file/d/"):
        return url
    if host.endswith(".sharepoint.com") and parts.path != "/":
        return url
    return ""


def probe(url):
    host = urlsplit(url).hostname or ""
    if host.endswith(".evidence.com"):
        return "Axon access unverified; recipient authorization may be required"
    try:
        data, headers, final = fetch(url, limit=4096, headers={"Range": "bytes=0-4095"})
    except HTTPError as error:
        return {
            401: "Authentication required", 403: "Forbidden or access restricted",
            404: "Missing (HTTP 404)", 410: "Gone (HTTP 410)", 429: "Rate limited",
        }.get(error.code, f"Unverified (HTTP {error.code})")
    except (URLError, OSError):
        return "Unverified (network or TLS error)"
    mime = headers.get_content_type()
    if "login" in urlsplit(final).path.lower() or urlsplit(final).hostname == "accounts.google.com":
        return "Authentication required"
    if b"ftyp" == data[4:8] or data.startswith((b"\x1aE\xdf\xa3", b"PK\x03\x04")) or (
        mime.startswith("video/") and data and mime != "video/html"
    ):
        return "Media or archive bytes reachable; full playback unverified"
    if re.search(rb"link (?:has )?expired|this link is no longer available", data, re.I):
        return "Expired (provider response)"
    return "Landing page reachable; download unverified"


def request_links(data):
    for entry in ElementTree.fromstring(data).findall(f"{ATOM}entry"):
        title = entry.findtext(f"{ATOM}title", default=UNKNOWN)
        for link in entry.findall(f"{ATOM}link"):
            url = urljoin(BASE, link.get("href", ""))
            parts = urlsplit(url)
            if parts.hostname in HOSTS and re.fullmatch(r"/request/[^/]+/?", parts.path):
                yield BASE + parts.path.rstrip("/"), title
                break


def response_evidence(page, url):
    for message, links in page.blocks:
        media = [safe_link(link, url) for link in links]
        media = list(dict.fromkeys(link for link in media if link))
        if not (MEDIA.search(message) or re.search(
            r"evidence\.com.{0,40}(?:download|view) link|"
            r"(?:body.worn|body ?cam).{0,120}(?:being provided|provided below|records are attached)|"
            r"(?:download|attached|providing).{0,100}(?:redacted footage|body.worn camera)",
            message, re.I
        ) or any(MEDIA.search(link) for link in media)):
            continue
        yield message, media


def discover(limit, check_links):
    seen = set()
    for index, query in enumerate(QUERIES):
        if len(seen) >= limit:
            break
        feed, _, _ = fetch(f"{BASE}/feed/search/{quote(query, safe='')}")
        remaining = limit - len(seen)
        quota = -(-remaining // (len(QUERIES) - index))
        unseen = ((url, title) for url, title in request_links(feed) if url not in seen)
        for url, title in islice(unseen, quota):
            seen.add(url)
            html, _, _ = fetch(url + "?unfold=1")
            evidence = list(response_evidence(Page(html.decode("utf-8", "replace")), url))
            if evidence:
                message = " | ".join(part for part, _ in evidence)
                links = list(dict.fromkeys(link for _, urls in evidence for link in urls))
                axon_case = re.search(r"([\w .’'-]+?) Case:\s*(\d{4}-\d+) OPRA", message)
                expiry = re.search(r"expire on ([A-Za-z]+ \d{1,2}, \d{4})", message)
                expired = False
                if expiry and links and all(urlsplit(link).hostname.endswith(".evidence.com") for link in links):
                    expired = datetime.strptime(expiry[1], "%B %d, %Y").date() < date.today()
                kinds = []
                for pattern, label in ((r"\.mp4", "MP4 referenced"), (r"redact", "Redaction referenced"),
                                       (r"evidence\.com", "Axon referenced"),
                                       (r"complet|answered and closed", "Closure referenced")):
                    if re.search(pattern, message, re.I):
                        kinds.append(label)
                score = 3 if re.search(r"shoplift|retail theft|fraud", title, re.I) else 1
                statuses = ["Expired (stated deadline)" if expired else
                            probe(link) if check_links else "Unverified" for link in links]
                yield dict(zip(FIELDS, (
                    title, axon_case[1].strip() if axon_case else UNKNOWN, UNKNOWN,
                    axon_case[2] if axon_case else UNKNOWN, UNKNOWN, UNKNOWN,
                    "Agency-response candidate; " + "; ".join(kinds), url,
                    " | ".join(links), " | ".join(statuses) or "URL unavailable",
                    "Unverified; agency review needed", f"{score}/5 heuristic",
                )))


def rank(rows):
    def priority(row):
        score = re.match(r"(\d)/5", row["Viral potential"])
        try:
            duration = float(row["Duration"].split()[0])
        except (ValueError, IndexError):
            duration = 0
        return (row["Download status"].startswith("Media or archive"),
                row["Previous fees"] == "$0 confirmed", duration >= 20,
                int(score[1]) if score else 0)

    seen = set()
    cases = set()
    for row in sorted(rows, key=priority, reverse=True):
        url = urlsplit(row["Request URL"]).path.rstrip("/")
        agency = row["Agency"].casefold()
        case = re.sub(r"(?<=-)0+(?=\d)", "", row["Case number"].strip().lower())
        key = (agency, case)
        if url in seen or (key in cases and agency != "unknown" and case != "unknown"):
            continue
        seen.add(url)
        cases.add(key)
        yield row


def spreadsheet_cell(value):
    return "'" + value if value.lstrip().startswith(("=", "+", "-", "@")) else value


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reviewed", type=Path, help="Reviewed CSV to include")
    parser.add_argument("--offline", action="store_true", help="Export only reviewed records")
    parser.add_argument("--check-links", action="store_true", help="Probe supported public download URLs")
    parser.add_argument("--limit", type=int, choices=range(1, 26), default=12, metavar="1–25")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    rows = []
    if args.reviewed:
        with args.reviewed.open(encoding="utf-8-sig", newline="") as source:
            rows.extend(csv.DictReader(source))
    reviewed_count = len(rows)
    failed = False
    if not args.offline:
        try:
            rows.extend(discover(args.limit, args.check_links))
        except (HTTPError, URLError, OSError, ElementTree.ParseError) as error:
            retry = error.headers.get("Retry-After") if isinstance(error, HTTPError) else None
            print(f"Live discovery stopped: {error}. Retry-After: {retry or 'unspecified'}.", file=sys.stderr)
            failed = True
    if args.check_links and args.reviewed:
        for row in rows[:reviewed_count]:
            if not row["Download status"].startswith("Expired") and row["Download URL"]:
                urls = [safe_link(url, row["Request URL"]) for url in row["Download URL"].split(" | ")]
                if all(urls):
                    row["Download status"] = " | ".join(map(probe, urls))
    output_rows = list(rank(rows))
    if args.reviewed and args.reviewed.resolve() == args.output.resolve():
        parser.error("Use a separate output path to preserve the reviewed input.")
    if failed and not output_rows:
        return 2
    with args.output.open("w", encoding="utf-8-sig", newline="") as output:
        writer = csv.DictWriter(output, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows({key: spreadsheet_cell(row[key]) for key in FIELDS} for row in output_rows)
    return 2 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
