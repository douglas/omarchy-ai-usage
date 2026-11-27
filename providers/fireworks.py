"""Fireworks AI prepaid spend / balance via Fireworks' billing API."""

from __future__ import annotations

import configparser
import json
import os
import urllib.parse
from datetime import date, datetime, time, timedelta, timezone

from . import common

ID = "fireworks"
NAME = "Fireworks"
ABBREV = "F"
PROVIDER = (ID, NAME, ABBREV)
HOSTS = ("api.fireworks.ai",)
API_BASE = "https://api.fireworks.ai"


def auth_path(home: str) -> str:
    return os.path.join(home, ".fireworks", "auth.ini")


def config_path(home: str, env: dict) -> str:
    xdg = str(env.get("XDG_CONFIG_HOME") or "").strip()
    base = os.path.expanduser(xdg) if xdg else os.path.join(home, ".config")
    return os.path.join(base, "omarchy", "agents", "fireworks.json")


def _read_auth_ini(path: str) -> tuple[str, str]:
    if not os.path.isfile(path):
        return "", ""
    parser = configparser.ConfigParser(interpolation=None)
    try:
        parser.read(path, encoding="utf-8")
    except (configparser.Error, OSError, UnicodeDecodeError):
        return "", ""
    api_key = account_id = ""
    sections = [parser.defaults()] + [parser[s] for s in parser.sections()]
    for sec in sections:
        api_key = api_key or str(sec.get("api_key", sec.get("api-key", ""))).strip()
        account_id = account_id or str(sec.get("account_id", sec.get("account-id", ""))).strip()
    return api_key, account_id


def _read_config(path: str) -> dict:
    try:
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def read_credentials(home: str, env: dict):
    cfg = _read_config(config_path(home, env))
    file_key, file_account = _read_auth_ini(auth_path(home))
    api_key = str(env.get("FIREWORKS_API_KEY") or "").strip() or file_key
    if not api_key:
        return None, common.NOT_SIGNED_IN
    account_id = (
        str(env.get("FIREWORKS_ACCOUNT_ID") or "").strip()
        or str(cfg.get("accountId") or "").strip()
        or file_account
    )
    funded = common.number(cfg.get("fundedAmount")) or 0.0
    funded_at = str(cfg.get("fundedAt") or "").strip()
    return {"api_key": api_key, "account_id": account_id, "funded": funded, "funded_at": funded_at}, None


def _money(value) -> float | None:
    if not isinstance(value, dict):
        return None
    units = common.number(value.get("units", 0))
    nanos = common.number(value.get("nanos", 0))
    if units is None or nanos is None:
        return None
    return units + nanos / 1_000_000_000.0


def _headers(api_key: str) -> dict:
    return {"Authorization": "Bearer " + api_key, "Content-Type": "application/json"}


def _discover_account(request, headers: dict) -> tuple[str, common.Response | None]:
    resp = request("GET", f"{API_BASE}/v1/accounts?pageSize=100", HOSTS, headers)
    if resp.status != 200:
        return "", resp
    accounts = resp.data.get("accounts") if isinstance(resp.data, dict) else None
    if not isinstance(accounts, list) or len(accounts) != 1 or not isinstance(accounts[0], dict):
        return "", None
    name = str(accounts[0].get("name") or "").strip().removeprefix("accounts/").strip("/")
    return name, None


def _query_spent(request, headers: dict, account_id: str, start_iso: str, end_iso: str) -> float | None:
    quoted = urllib.parse.quote(account_id.removeprefix("accounts/").strip("/"), safe="")
    body = json.dumps({"startTime": start_iso, "endTime": end_iso, "scope": "ACCOUNT"}).encode("utf-8")
    resp = request("POST", f"{API_BASE}/v1/accounts/{quoted}/usageCosts:query", HOSTS, headers, body=body)
    if resp.status == 200 and isinstance(resp.data, dict):
        subtotal = _money(resp.data.get("subtotal"))
        if subtotal is not None:
            return max(0.0, subtotal)
    summary_end = (date.today() + timedelta(days=1)).isoformat() + "T00:00:00Z"
    query = urllib.parse.urlencode({"startTime": start_iso, "endTime": summary_end})
    resp = request("GET", f"{API_BASE}/v1/accounts/{quoted}/billing/summary?{query}", HOSTS, headers)
    if resp.status == 200 and isinstance(resp.data, dict):
        items = resp.data.get("lineItems")
        if isinstance(items, list):
            total = sum((_money(i.get("totalCost")) or 0.0) for i in items if isinstance(i, dict))
            return max(0.0, total)
    return None


def collect(request, home: str, env: dict) -> dict:
    creds, code = read_credentials(home, env)
    if code == common.NOT_SIGNED_IN:
        return common.row(PROVIDER, common.NOT_SIGNED_IN)
    if code:
        return common.error_row(PROVIDER, code)

    headers = _headers(creds["api_key"])
    account_id = creds["account_id"]
    if not account_id:
        account_id, err_resp = _discover_account(request, headers)
        if err_resp is not None:
            return common.status_row(PROVIDER, err_resp)
        if not account_id:
            return common.error_row(PROVIDER, "no-data")

    today = date.today()
    month_start = datetime.combine(today.replace(day=1), time.min, tzinfo=timezone.utc).isoformat().replace("+00:00", "Z")
    start_iso = common.reset_iso(creds["funded_at"]) if creds["funded_at"] else month_start
    end_iso = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
    spent = _query_spent(request, headers, account_id, start_iso or month_start, end_iso)
    if spent is None:
        return common.row(PROVIDER, common.UNAVAILABLE, plan="Prepaid", error="no-data")

    metrics = []
    plan = f"Prepaid (${spent:,.2f} MTD)"
    if creds["funded"] > 0:
        pct = common.percent(spent / creds["funded"] * 100.0)
        metric = common.metric("Prepaid", pct)
        if metric:
            metrics.append(metric)
        plan = f"Prepaid (${spent:,.2f} / ${creds['funded']:,.0f})"
    else:
        metrics.append(common.metric("MTD spend", 0.0))
    return common.finish(PROVIDER, metrics, plan)
