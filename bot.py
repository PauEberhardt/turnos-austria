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
INFO_STEP = re.compile(r"información para|information about|hinweise", re.I)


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
    targets = []
    targets.extend(page.get_by_role("button", name=pattern).all())
    targets.extend(page.get_by_role("link", name=pattern).all())
    for inp in page.locator("input[type='submit'], input[type='button']").all():
        val = (inp.get_attribute("value") or "").strip()
        if pattern.search(val):
            targets.append(inp)
    for el in page.locator("button, a, input[type='submit'], input[type='button']").all():
        txt = (el.inner_text() or el.get_attribute("value") or "").strip()
        if pattern.search(txt) and el not in targets:
            targets.append(el)

    for b in targets:
        try:
            if b.is_visible() and b.is_enabled():
                b.scroll_into_view_if_needed()
                b.click(no_wait_after=True)
                page.wait_for_timeout(4000)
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
    if INFO_STEP.search(body):
        return False
    return bool(WEEK.search(body)) or bool(NO_DATES.search(body))


def reach_calendar(page):
    done = {"office": False, "service": False, "persons": False}
    for step in range(12):
        if on_calendar(page):
            return True
        if not done["office"]:
            done["office"] = pick_option(page, OFFICE)
        if not done["service"]:
            done["service"] = pick_option(page, SERVICE) or pick_choice(page, SERVICE)
        if not done["persons"]:
            done["persons"] = pick_option(page, PERSONS, exact=True)
        clicked = click_button(page, NEXT_STEP)
        if not clicked:
            print(f"Paso {step}: sin botón Continuar visible; URL={page.url}")
            return on_calendar(page)
        page.wait_for_timeout(1500)
    return on_calendar(page)


# ---------- Revisión de semanas ----------
def week_label(page):
    m = WEEK.search(page.inner_text("body"))
    return f"{m.group(1)} - {m.group(2)}" if m else None


def check_week(page, found, seen):
    label = week_label(page)
    if label is None:
        raise RuntimeError("No pude leer la semana del calendario (¿cambió la página?)")
    if label in seen:
        return
    seen.add(label)
    if not NO_DATES.search(page.inner_text("body")):
        found.append((label, page.screenshot(full_page=True)))


def scan(page):
    found, seen = [], set()
    check_week(page, found, seen)
    for direction in (PREV_WEEK, NEXT_WEEK):
        for _ in range(MAX_WEEKS):
            if not click_button(page, direction):
                break
            check_week(page, found, seen)
    return found


def main():
    with sync_playwright() as p:
        browser = p.chromium.launch()
        ctx = browser.new_context(locale="es-ES", viewport={"width": 1100, "height": 900})
        page = ctx.new_page()
        page.set_default_timeout(30000)
        try:
            page.goto(URL, wait_until="domcontentloaded")
            page.wait_for_timeout(3000)
            if not reach_calendar(page):
                save_debug_artifacts(page)
                raise RuntimeError("No pude llegar al calendario de turnos")
            if TEST_MODE:
                print("TEST_MODE activo: enviando captura a Telegram...")
                tg_photo(
                    page.screenshot(full_page=True),
                    "Prueba: así vio el bot la página final. ¿Es la de Working Holiday / 1 persona?",
                )
            found = scan(page)
        except Exception as e:
            print(f"ERROR: {e}", file=sys.stderr)
            save_debug_artifacts(page)
            if TEST_MODE:
                try:
                    tg_photo(page.screenshot(full_page=True), f"⚠️ Error en la prueba: {e}")
                except Exception:
                    tg_message(f"⚠️ Error en la prueba: {e}")
            browser.close()
            sys.exit(1)
        browser.close()

    if found:
        for label, png in found[:3]:
            tg_message(
                "🎉 ¡Hay turnos disponibles! Working Holiday - Embajada de Austria\n"
                f"Semana {label}\n\nEntrá ya: {URL}"
            )
            tg_photo(png, f"Semana {label}")
    else:
        now = dt.datetime.now(dt.timezone.utc)
        if now.hour == 12 and now.minute < 5:  # ~9:00 de Argentina
            tg_message("👀 Sin turnos disponibles por ahora (chequeo de las 9:00).")


if __name__ == "__main__":
    main()
