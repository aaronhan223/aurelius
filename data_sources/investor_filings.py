"""Track institutional investors via SEC EDGAR 13F-HR filings.

SEC requires a descriptive User-Agent with contact info and asks clients to stay
under 10 requests/second. We add a small inter-request delay to be polite.
13F value units: filings on/after 2023-01-03 report holding value in whole
dollars; older filings report in thousands. We surface the raw value and flag it.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field

import requests
from lxml import etree

SEC_DATA = "https://data.sec.gov"
SEC_ARCHIVES = "https://www.sec.gov/Archives"
_REQUEST_DELAY = 0.15  # seconds between SEC requests


@dataclass
class Holding:
    issuer: str
    cusip: str
    title_of_class: str
    value: int           # as reported (see units caveat above)
    shares: int
    share_type: str


@dataclass
class Filing:
    cik: str
    accession: str
    form: str
    filing_date: str
    report_date: str
    holdings: list[Holding] = field(default_factory=list)

    @property
    def total_value(self) -> int:
        return sum(h.value for h in self.holdings)


class SECClient:
    def __init__(self, user_agent: str):
        self.session = requests.Session()
        self.session.headers.update({"User-Agent": user_agent, "Accept-Encoding": "gzip, deflate"})

    def _get(self, url: str) -> requests.Response:
        time.sleep(_REQUEST_DELAY)
        resp = self.session.get(url, timeout=30)
        resp.raise_for_status()
        return resp

    @staticmethod
    def _cik10(cik: str) -> str:
        return str(cik).lstrip("0").zfill(10)

    def submissions(self, cik: str) -> dict:
        return self._get(f"{SEC_DATA}/submissions/CIK{self._cik10(cik)}.json").json()

    def recent_13f_filings(self, cik: str, limit: int = 4) -> list[dict]:
        """Return metadata for the most recent 13F-HR filings, newest first."""
        data = self.submissions(cik)
        recent = data.get("filings", {}).get("recent", {})
        forms = recent.get("form", [])
        out = []
        for i, form in enumerate(forms):
            if form.startswith("13F-HR"):
                out.append(
                    {
                        "accession": recent["accessionNumber"][i],
                        "form": form,
                        "filing_date": recent["filingDate"][i],
                        "report_date": recent.get("reportDate", [""] * len(forms))[i],
                    }
                )
            if len(out) >= limit:
                break
        return out

    def _info_table_url(self, cik: str, accession: str) -> str | None:
        acc_nodash = accession.replace("-", "")
        cik_int = str(int(self._cik10(cik)))
        base = f"{SEC_ARCHIVES}/edgar/data/{cik_int}/{acc_nodash}"
        index = self._get(f"{base}/index.json").json()
        xml_files = [
            item["name"]
            for item in index.get("directory", {}).get("item", [])
            if item["name"].lower().endswith(".xml") and "primary_doc" not in item["name"].lower()
        ]
        # The information table is the XML file containing <infoTable> rows.
        for name in xml_files:
            try:
                content = self._get(f"{base}/{name}").content
                if b"infoTable" in content or b"informationTable" in content:
                    return f"{base}/{name}"
            except requests.RequestException:
                continue
        return None

    def fetch_filing(self, cik: str, meta: dict) -> Filing:
        """Fetch and parse the holdings of one 13F filing."""
        filing = Filing(
            cik=cik,
            accession=meta["accession"],
            form=meta["form"],
            filing_date=meta["filing_date"],
            report_date=meta.get("report_date", ""),
        )
        url = self._info_table_url(cik, meta["accession"])
        if not url:
            return filing
        raw = self._get(url).content
        filing.holdings = _parse_info_table(raw)
        return filing


def _text(node, local: str) -> str:
    """Find a descendant by local tag name, ignoring XML namespaces."""
    for el in node.iter():
        if isinstance(el.tag, str) and el.tag.split("}")[-1] == local:
            return (el.text or "").strip()
    return ""


def _parse_info_table(raw: bytes) -> list[Holding]:
    holdings: list[Holding] = []
    try:
        root = etree.fromstring(raw)
    except etree.XMLSyntaxError:
        # Some filings include a stray prolog or encoding; retry leniently.
        root = etree.fromstring(raw, parser=etree.XMLParser(recover=True))
    if root is None:
        return holdings

    for el in root.iter():
        if not isinstance(el.tag, str) or el.tag.split("}")[-1] != "infoTable":
            continue
        try:
            value = int(float(_text(el, "value") or 0))
        except ValueError:
            value = 0
        try:
            shares = int(float(_text(el, "sshPrnamt") or 0))
        except ValueError:
            shares = 0
        holdings.append(
            Holding(
                issuer=_text(el, "nameOfIssuer"),
                cusip=_text(el, "cusip"),
                title_of_class=_text(el, "titleOfClass"),
                value=value,
                shares=shares,
                share_type=_text(el, "sshPrnamtType") or "SH",
            )
        )
    return holdings


def aggregate_by_issuer(filing: Filing) -> list[dict]:
    """Collapse multiple share classes of the same issuer into one row."""
    agg: dict[str, dict] = {}
    for h in filing.holdings:
        key = h.cusip or h.issuer
        row = agg.setdefault(key, {"issuer": h.issuer, "cusip": h.cusip, "value": 0, "shares": 0})
        row["value"] += h.value
        row["shares"] += h.shares
    total = filing.total_value or 1
    rows = sorted(agg.values(), key=lambda r: r["value"], reverse=True)
    for r in rows:
        r["pct_of_portfolio"] = round(r["value"] / total * 100, 2)
    return rows


def diff_filings(current: Filing, prior: Filing) -> dict:
    """Compare two filings to surface new buys, exits, adds, and trims."""
    cur = {h.cusip: h for h in current.holdings if h.cusip}
    prev = {h.cusip: h for h in prior.holdings if h.cusip}

    new_positions, exited, increased, decreased = [], [], [], []

    for cusip, h in cur.items():
        if cusip not in prev:
            new_positions.append({"issuer": h.issuer, "shares": h.shares, "value": h.value})
        else:
            old = prev[cusip]
            if h.shares > old.shares:
                increased.append(
                    {"issuer": h.issuer, "from": old.shares, "to": h.shares,
                     "delta_pct": _pct_change(old.shares, h.shares)}
                )
            elif h.shares < old.shares:
                decreased.append(
                    {"issuer": h.issuer, "from": old.shares, "to": h.shares,
                     "delta_pct": _pct_change(old.shares, h.shares)}
                )

    for cusip, h in prev.items():
        if cusip not in cur:
            exited.append({"issuer": h.issuer, "shares": h.shares, "value": h.value})

    new_positions.sort(key=lambda r: r["value"], reverse=True)
    exited.sort(key=lambda r: r["value"], reverse=True)
    return {
        "report_date": current.report_date,
        "prior_report_date": prior.report_date,
        "new_positions": new_positions,
        "exited_positions": exited,
        "increased": increased,
        "decreased": decreased,
    }


def _pct_change(old: int, new: int) -> float | None:
    return round((new - old) / old * 100, 1) if old else None


def get_investor_activity(cik: str, user_agent: str, top_n: int = 15) -> dict:
    """High-level helper: latest holdings + quarter-over-quarter changes."""
    client = SECClient(user_agent)
    metas = client.recent_13f_filings(cik, limit=2)
    if not metas:
        return {"error": "no 13F filings found", "cik": cik}

    latest = client.fetch_filing(cik, metas[0])
    result = {
        "cik": cik,
        "latest_report_date": latest.report_date,
        "latest_filing_date": latest.filing_date,
        "num_holdings": len(latest.holdings),
        "total_value_reported": latest.total_value,
        "top_holdings": aggregate_by_issuer(latest)[:top_n],
        "value_units_note": "Holding value is as reported by SEC; filings on/after "
        "2023-01-03 are in whole USD, older ones in thousands.",
    }
    if len(metas) > 1:
        prior = client.fetch_filing(cik, metas[1])
        result["changes_vs_prior_quarter"] = diff_filings(latest, prior)
    return result
