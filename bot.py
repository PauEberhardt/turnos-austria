#!/usr/bin/env python3
"""Avisa por Telegram cuando se habilita un turno en appointment.bmeia.gv.at
(Working Holiday - Embajada de Austria en Buenos Aires)."""
import datetime as dt
import os
import re
import sys

import requests
from playwright.sync_api import sync_playwright

URL = "https://appointment.bmeia.gv.at/?fromSpecificInfo=True"
OFFICE = os.getenv("OFFICE_TEXT", "BUENOS-AIRES")
SERVICE = os.getenv("SERVICE_TEXT", "Working Holiday")
PERSONS = os.getenv("PERSONS", "1")
MAX_WEEKS = int(os.getenv("MAX_WEEKS", "12"))
TOKEN = os.environ["TELEGRAM_TOKEN"]
CHAT_ID = os.environ["TELEGRAM_CHAT_ID"]
TEST_MODE = os.getenv("TEST_MODE", "").lower() in ("1", "true", "yes")

NO_DATES = re.compile(
    r"no hay fechas disponibles|keine (freien )?termine|no (dates|appointments) available",
    re.I,
)
WEEK = re.compile(r"(\d{2}/\d{2}/\d{4})\s*-\s*(\d{2}/\d{2}/\d{4})")
NEXT_STEP = re.compile(r"^(?!.*(semana|woche|week))(.*)(siguiente|continuar|next|weiter)", re.I)
PREV_WEEK = re.compile(r"semana anterior|vorherige woche|previous week", re.I)
NEXT_WEEK = re.compile(r"semana siguiente|nächste woche|next week", re.I)


# ---------- Telegram ----------
def tg_message(text):
    r = requests.post(
        f"https://api.telegram.org/bot{TOKEN}/sendMessage",
        data={"chat_id": CHAT_ID, "text": text, "disable_web_page_preview": True},
        timeout=30,
    )
    r.raise_for_status()


def tg_photo(png, caption=""):
    r = requests.post(
        f"https://api.telegram.org/bot{TOKEN}/sendPhoto",
        data={"chat_id": CHAT_ID, "caption": caption[:1000]},
        files={"photo": ("pagina.png", png)},
        timeout=60,
    )
    r.raise_for_status()


def save_debug_artifacts(page):
    try:
        page.screenshot(path="error.png", full_page=True)
    except Exception:
        pass
    try:
        with open("error.html", "w", encoding="utf-8") as f:
            f.write(page.content())
    except Exception:
        pass


# ---------- Navegación ----------
def _norm(s):
    return re.sub(r"[\s_-]+", " ", (s or "").strip().lower())


def pick_option(page, wanted, exact=False):
    """Elige en algún <select> la opción que coincida con `wanted`."""
    w = _norm(wanted)
    office_sel = page.locator("select#Office")
    selectors = [office_sel.first] if office_sel.count() else list(page.locator("select").all())

    for sel in selectors:
        if sel.get_attribute("id") == "Language":
            continue
        for opt in sel.locator("option").all():
            raw_label = (opt.inner_text() or "").strip()
            label = _norm(raw_label)
            hit = label == w if exact else (w in label or label in w)
            if hit and label and "por favor seleccione" not in label:
                sel.select_option(label=raw_label)
                try:
                    sel.dispatch_event("change")
                except Exception:
                    pass
                page.wait_for_timeout(1500)
                print(f"Seleccionado en select: {raw_label}")
                return True
    return False


def pick_choice(page, wanted):
    """Elige un radio/checkbox (o hace click en el texto) que coincida con `wanted`."""
    pattern = re.compile(re.escape(wanted), re.I)
    try:
        loc = page.get_by_label(pattern)
        if loc.count():
            loc.first.check()
            return True
    except Exception:
        pass
    try:
        loc = page.get_by_text(pattern)
        if loc.count():
            loc.first.click()
            return True
    except Exception:
        pass
    return False


def click_button(page, pattern):
    targets = list(page.get_by_role("button", name=pattern).all())
    for inp in page.locator("input[type='submit'], input[type='button']").all():
        val = (inp.get_attribute("value") or "").strip()
        if pattern.search(val):
            targets.append(inp)

    for b in targets:
        try:
            if b.is_visible() and b.is_enabled():
                b.click(no_wait_after=True)
                page.wait_for_timeout(5000)
                try:
                    page.wait_for_load_state("networkidle", timeout=15000)
                except Exception:
                    pass
                return True
        except Exception:
            continue
    return False


def on_calendar(page):
    body = page.inner_text("body")
    return bool(WEEK.search(body)) or bool(NO_DATES.search(body))


def reach_calendar(page):
    done = {"office": False, "service": False, "persons": False}
    for step in range(10):
        if on_calendar(page):
            return True
        if not done["office"]:
            done["office"] = pick_option(page, OFFICE)
        if not done["service"]:
            done["service"] = pick_option(page, SERVICE
