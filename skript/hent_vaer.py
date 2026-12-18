"""Henter vær- og føredata for snøskredregionene i Troms og skriver data/vaer.json.

Kilder:
  - MET Norway Frost (frost.met.no): målinger fra værstasjoner, siste 7 døgn. Krever FROST_CLIENT_ID.
  - Open-Meteo (api.open-meteo.com), modell DWD ICON: prognose og nullgradsgrense.
  - NVE Varsom (api01.nve.no): snøskredvarsel.
Teksten i føremeldingen lages etter faste regler i lag_foremelding().
Kun standardbiblioteket brukes, slik at skriptet kan kjøres i GitHub Actions uten installasjon.
"""
import base64, datetime as dt, json, math, os, sys, time, urllib.parse, urllib.request
from zoneinfo import ZoneInfo

OSLO = ZoneInfo("Europe/Oslo")
UT = sys.argv[1] if len(sys.argv) > 1 else "data/vaer.json"
UA = "skiruter-troms (github.com/jacoblofthus/skiruter-troms)"

# Representative punkt per varslingsregion: «dal» = median av startpunktene for turene,
# «fjell» = median av toppene (lat, lon, moh.). Sør-Troms har ingen turer; punktene der er skjønnsmessige.
REGIONER = {
    3009: {"navn": "Nord-Troms", "dal": [69.681, 20.531, 13], "fjell": [69.696, 20.611, 1149]},
    3010: {"navn": "Lyngen", "dal": [69.517, 19.632, 29], "fjell": [69.530, 19.656, 1213]},
    3011: {"navn": "Tromsø", "dal": [69.652, 18.787, 13], "fjell": [69.675, 18.760, 900]},
    3012: {"navn": "Sør-Troms", "dal": [68.680, 17.620, 50], "fjell": [68.700, 17.700, 1000]},
    3013: {"navn": "Indre Troms", "dal": [69.193, 19.519, 127], "fjell": [69.188, 19.482, 1354]},
}
BBOX = (16.0, 68.35, 22.9, 70.40)  # lon0, lat0, lon1, lat1 for stasjoner og nullgradsgrid
GRID = (0.25, 0.125)               # gridavstand lon, lat (grader)


def hent(url, hode=None, forsok=3, vent=4):
    for i in range(forsok):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA, **(hode or {})})
            with urllib.request.urlopen(req, timeout=90) as r:
                return json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            if e.code in (400, 401, 403, 404, 412):
                raise
            feil = e
        except Exception as e:  # noqa
            feil = e
        time.sleep(vent * (i + 1))
    raise feil


def naa():
    return dt.datetime.now(dt.timezone.utc).replace(minute=0, second=0, microsecond=0)


# ---------------------------------------------------------------- Open-Meteo
OM_VAR = "temperature_2m,precipitation,snowfall,rain,wind_speed_10m,wind_gusts_10m,wind_direction_10m,freezing_level_height,cloud_cover"


def prognose_regioner():
    punkt = []
    for rid, r in REGIONER.items():
        for typ in ("dal", "fjell"):
            punkt.append((rid, typ, *r[typ]))
    q = {
        "latitude": ",".join(str(p[2]) for p in punkt),
        "longitude": ",".join(str(p[3]) for p in punkt),
        "elevation": ",".join(str(p[4]) for p in punkt),
        "hourly": OM_VAR, "models": "icon_seamless", "timezone": "UTC",
        "forecast_days": 5, "past_days": 1, "wind_speed_unit": "ms",
    }
    d = hent("https://api.open-meteo.com/v1/forecast?" + urllib.parse.urlencode(q))
    if isinstance(d, dict):
        d = [d]
    ut = {}
    for p, x in zip(punkt, d):
        h = x["hourly"]
        ut.setdefault(str(p[0]), {})[p[1]] = {
            "lat": p[2], "lon": p[3], "moh": p[4], "modellhoyde": x.get("elevation"),
            "tid": h["time"], **{k: h[k] for k in OM_VAR.split(",")},
        }
    return ut


def nullgradsgrid():
    lon0, lat0, lon1, lat1 = BBOX
    dx, dy = GRID
    lons = [round(lon0 + i * dx, 3) for i in range(int(round((lon1 - lon0) / dx)) + 1)]
    lats = [round(lat0 + j * dy, 3) for j in range(int(round((lat1 - lat0) / dy)) + 1)]
    pkt = [(la, lo) for la in lats for lo in lons]
    verdier, tider = [], None
    for i in range(0, len(pkt), 100):
        b = pkt[i:i + 100]
        q = {"latitude": ",".join(str(p[0]) for p in b), "longitude": ",".join(str(p[1]) for p in b),
             "hourly": "freezing_level_height", "models": "icon_seamless", "timezone": "UTC", "forecast_days": 4}
        d = hent("https://api.open-meteo.com/v1/forecast?" + urllib.parse.urlencode(q))
        if isinstance(d, dict):
            d = [d]
        for x in d:
            tider = tider or x["hourly"]["time"]
            verdier.append([None if v is None else int(round(v)) for v in x["hourly"]["freezing_level_height"]])
        time.sleep(1)
    # verdier[punkt][time] -> fl[time][punkt] for kompakt bruk i nettleseren
    fl = [[verdier[p][t] for p in range(len(pkt))] for t in range(len(tider))]
    return {"lon": lons, "lat": lats, "tid": tider, "fl": fl, "modell": "DWD ICON (icon_seamless) via Open-Meteo"}


# ---------------------------------------------------------------- NVE
def skredvarsel():
    i_dag = dt.datetime.now(OSLO).date()
    til = i_dag + dt.timedelta(days=2)
    d = hent(f"https://api01.nve.no/hydrology/forecast/avalanche/v6.3.0/api/RegionSummary/Detail/1/{i_dag}/{til}")
    ut = {}
    for r in d:
        if r.get("Id") not in REGIONER:
            continue
        ut[str(r["Id"])] = [{
            "dato": w.get("ValidFrom", "")[:10], "faregrad": int(w.get("DangerLevel") or 0),
            "hovedtekst": w.get("MainText") or "", "problemer": [p.get("AvalancheProblemTypeName") for p in (w.get("AvalancheProblems") or [])],
        } for w in (r.get("AvalancheWarningList") or [])]
    return ut


def region_for(lat, lon, cache):
    k = f"{lat:.3f},{lon:.3f}"
    if k in cache:
        return cache[k]
    dag = dt.datetime.now(OSLO).date()
    try:
        d = hent(f"https://api01.nve.no/hydrology/forecast/avalanche/v6.3.0/api/AvalancheWarningByCoordinates/Simple/{lat}/{lon}/1/{dag}/{dag}")
        rid = d[0].get("RegionId") if d else None
    except Exception:
        rid = None
    cache[k] = rid
    return rid


# ---------------------------------------------------------------- Frost
FROST_EL = ["air_temperature", "wind_speed", "max(wind_speed_of_gust PT1H)", "wind_from_direction",
            "sum(precipitation_amount PT1H)", "surface_snow_thickness"]
KORT = {"air_temperature": "t", "wind_speed": "ff", "max(wind_speed_of_gust PT1H)": "fg", "wind_from_direction": "dd",
        "sum(precipitation_amount PT1H)": "rr", "surface_snow_thickness": "sd"}


def frost(regcache):
    cid = os.environ.get("FROST_CLIENT_ID", "").strip()
    if not cid:
        return None, "FROST_CLIENT_ID mangler"
    auth = {"Authorization": "Basic " + base64.b64encode((cid + ":").encode()).decode()}
    lon0, lat0, lon1, lat1 = BBOX
    poly = f"POLYGON(({lon0} {lat0},{lon1} {lat0},{lon1} {lat1},{lon0} {lat1},{lon0} {lat0}))"
    src = hent("https://frost.met.no/sources/v0.jsonld?" + urllib.parse.urlencode(
        {"types": "SensorSystem", "geometry": poly, "validtime": "now", "fields": "id,name,masl,geometry,stationholders"}), auth)["data"]
    slutt = naa() + dt.timedelta(hours=1)
    start = slutt - dt.timedelta(days=7, hours=1)
    stasjoner = {}
    ids = [s["id"] for s in src]
    for i in range(0, len(ids), 25):
        b = ids[i:i + 25]
        q = {"sources": ",".join(b), "elements": ",".join(FROST_EL),
             "referencetime": f"{start:%Y-%m-%dT%H:%M:%SZ}/{slutt:%Y-%m-%dT%H:%M:%SZ}", "timeresolutions": "PT1H,PT0H",
             "fields": "sourceId,referenceTime,elementId,value,timeResolution"}
        try:
            d = hent("https://frost.met.no/observations/v0.jsonld?" + urllib.parse.urlencode(q), auth)["data"]
        except urllib.error.HTTPError as e:
            if e.code == 404:  # ingen data for denne bolken
                continue
            raise
        for o in d:
            sid = o["sourceId"].split(":")[0]
            t = o["referenceTime"][:13] + ":00"
            s = stasjoner.setdefault(sid, {})
            for ob in o["observations"]:
                k = KORT.get(ob["elementId"])
                if k:
                    s.setdefault(t, {})[k] = ob["value"]
        time.sleep(0.5)
    ut = []
    for s in src:
        obs = stasjoner.get(s["id"])
        if not obs or not s.get("geometry"):
            continue
        lon, lat = s["geometry"]["coordinates"]
        tider = sorted(obs)
        serie = {k: [obs[t].get(k) for t in tider] for k in KORT.values()}
        serie = {k: v for k, v in serie.items() if any(x is not None for x in v)}
        if "t" not in serie and "rr" not in serie and "sd" not in serie:
            continue
        ut.append({"id": s["id"], "navn": s.get("name", s["id"]).title(), "moh": s.get("masl"), "lat": round(lat, 4), "lon": round(lon, 4),
                   "region": region_for(round(lat, 3), round(lon, 3), regcache), "tid": tider, **serie})
    return ut, None


# ---------------------------------------------------------------- føremelding (regelbasert)
RETN = ["nord", "nordøst", "øst", "sørøst", "sør", "sørvest", "vest", "nordvest"]


def retning(dd):
    return RETN[int(((dd or 0) + 22.5) // 45) % 8]


def vindord(ff):
    for g, o in ((1.5, "stille"), (3.3, "flau vind"), (5.4, "svak vind"), (7.9, "lett bris"), (10.7, "frisk bris"),
                 (13.8, "liten kuling"), (17.1, "stiv kuling"), (20.7, "sterk kuling"), (24.4, "liten storm"), (99, "full storm")):
        if ff < g:
            return o
    return "storm"


def fmt(x, d=0):
    x = round(x, d) + 0.0
    if x == 0:
        x = 0.0
    s = f"{x:.{d}f}".replace("-", "−")
    return s.replace(".", ",")


def vindu(p, fra, til):
    """Indekser i prognosen for tidsrommet [fra, til)."""
    ts = [dt.datetime.fromisoformat(t).replace(tzinfo=dt.timezone.utc) for t in p["tid"]]
    return [i for i, t in enumerate(ts) if fra <= t < til]


def oppsummer(p, idx):
    g = lambda k: [p[k][i] for i in idx if p[k][i] is not None]
    t, rr, sn, ff, fg, dd, fl = g("temperature_2m"), g("precipitation"), g("snowfall"), g("wind_speed_10m"), g("wind_gusts_10m"), g("wind_direction_10m"), g("freezing_level_height")
    if not t:
        return None
    # dominerende vindretning: vektet vektorsnitt
    u = sum(f * math.sin(math.radians(d)) for f, d in zip(ff, dd)); v = sum(f * math.cos(math.radians(d)) for f, d in zip(ff, dd))
    return {"tmin": min(t), "tmax": max(t), "rr": sum(rr), "sn": sum(sn), "ffmax": max(ff), "fgmax": max(fg) if fg else None,
            "dd": (math.degrees(math.atan2(u, v)) + 360) % 360, "flmin": min(fl) if fl else None, "flmax": max(fl) if fl else None,
            "regn_timer": sum(1 for i in idx if (p["rain"][i] or 0) > 0.1), "pluss_timer": sum(1 for x in t if x > 0.5)}


def fase(o, moh):
    if o["rr"] < 0.5:
        return "opphold eller lite nedbør"
    if o["sn"] * 0.7 >= o["rr"] * 0.8:
        return f"{fmt(o['rr'], 1)} mm nedbør som snø (om lag {fmt(o['sn'], 0)} cm nysnø)"
    if o["regn_timer"] and o["tmin"] < 1:
        return f"{fmt(o['rr'], 1)} mm nedbør som sludd eller regn"
    return f"{fmt(o['rr'], 1)} mm nedbør som regn"


def setning_punkt(o, moh, sted):
    deler = [f"{sted} ({moh} moh.) ventes temperatur mellom {fmt(o['tmin'])} og {fmt(o['tmax'])} °C",
             f"{vindord(round(o['ffmax']))} opptil {fmt(o['ffmax'])} m/s fra {retning(o['dd'])}" + (f" (kast {fmt(o['fgmax'])} m/s)" if o["fgmax"] else ""),
             fase(o, moh)]
    return ", ".join(deler) + "."


def snooverflate(dal, fjell, obs):
    """Grov vurdering av snøoverflaten neste døgn ut fra temperatur, nedbør og vind."""
    s = []
    if fjell["tmax"] < -1 and fjell["sn"] < 2:
        s.append("På fjellet holder snøoverflaten seg kald" + (" og vindpåvirket" if fjell["ffmax"] >= 8 else "") + ".")
    elif fjell["sn"] >= 5:
        s.append("På fjellet kommer det nysnø" + (" som legger seg i lebelter med vinden" if fjell["ffmax"] >= 8 else "") + ".")
    elif fjell["pluss_timer"] >= 6:
        s.append("Mildvær gir fuktig snø også i høyden.")
    elif fjell["tmax"] > 0.5:
        s.append("Temperaturen ved toppene er rundt null i korte perioder, ellers holder snøen seg kald.")
    if dal["tmax"] > 0.5 and dal["tmin"] < -0.5:
        s.append("I lavlandet veksler det mellom mildt og kaldt, som gir våt snø om dagen og skare om natta.")
    elif dal["tmin"] > 0.5:
        s.append("I lavlandet blir snøen våt og bløt.")
    elif dal["tmax"] < -0.5:
        s.append("Også i lavlandet er det kaldt, og snøen holder seg tørr.")
    return " ".join(s)


def lag_foremelding(rid, prog, varsel, stasjoner):
    r = REGIONER[rid]
    p = prog.get(str(rid))
    if not p:
        return None
    t0 = naa()
    d24 = vindu(p["dal"], t0, t0 + dt.timedelta(hours=24)); f24 = vindu(p["fjell"], t0, t0 + dt.timedelta(hours=24))
    dal, fjell = oppsummer(p["dal"], d24), oppsummer(p["fjell"], f24)
    if not dal or not fjell:
        return None
    # observasjoner siste døgn i regionen
    obs = []
    for s in stasjoner or []:
        if s.get("region") != rid:
            continue
        n = len(s["tid"]); i0 = max(0, n - 24)
        def siste(k):
            v = s.get(k) or []
            v = [x for x in v[i0:] if x is not None]
            return v
        t, rr, ff, sd = siste("t"), siste("rr"), siste("ff"), siste("sd")
        if not (t or rr):
            continue
        obs.append({"navn": s["navn"], "moh": s.get("moh"), "tmin": min(t) if t else None, "tmax": max(t) if t else None,
                    "tsiste": t[-1] if t else None, "rr": sum(rr) if rr else None, "ffmax": max(ff) if ff else None,
                    "sd": sd[-1] if sd else None})
    obs.sort(key=lambda o: o["moh"] or 0)
    # utsikter dag 2-3
    utsikt = []
    for dag in (1, 2, 3):
        a = dt.datetime.combine(dt.datetime.now(OSLO).date() + dt.timedelta(days=dag), dt.time(0), OSLO).astimezone(dt.timezone.utc)
        od = oppsummer(p["dal"], vindu(p["dal"], a, a + dt.timedelta(days=1)))
        of = oppsummer(p["fjell"], vindu(p["fjell"], a, a + dt.timedelta(days=1)))
        if od and of:
            dato = a.astimezone(OSLO)
            utsikt.append(f"{['man.', 'tir.', 'ons.', 'tor.', 'fre.', 'lør.', 'søn.'][dato.weekday()]} {dato.day}.{dato.month}: "
                          f"{fmt(of['rr'], 1)} mm på fjellet ({'snø' if of['sn'] * 0.7 >= of['rr'] * 0.8 and of['rr'] >= 0.5 else 'lite' if of['rr'] < 0.5 else 'blandet'}), "
                          f"{fmt(of['tmin'])} til {fmt(of['tmax'])} °C ved {r['fjell'][2]} moh., "
                          f"nullgradsgrense {fmt(of['flmin'] or 0)}–{fmt(of['flmax'] or 0)} moh.")
    # overskrift og ingress
    if fjell["sn"] >= 10:
        tittel = "Snøfall på fjellet"
    elif fjell["pluss_timer"] >= 6:
        tittel = "Mildvær opp i høyden"
    elif fjell["ffmax"] >= 13.9:
        tittel = "Kuling og snøtransport"
    elif dal["tmax"] > 0.5 and fjell["tmax"] < 0:
        tittel = "Kaldt på fjellet, mildt i lavlandet"
    else:
        tittel = "Kaldt og stabilt"
    ingress = (f"I {r['navn']} ligger nullgradsgrensen mellom {fmt(fjell['flmin'] or 0)} og {fmt(fjell['flmax'] or 0)} moh. neste døgn. "
               + snooverflate(dal, fjell, obs))
    v = (varsel or {}).get(str(rid)) or []
    i_dag = str(dt.datetime.now(OSLO).date())
    v_dag = next((w for w in v if w["dato"] == i_dag), v[0] if v else None)
    obs_tekst = "; ".join(
        f"{o['navn']} {o['moh'] if o['moh'] is not None else '?'} moh.: "
        + ", ".join(x for x in [
            (f"{fmt(o['tmin'], 1)} til {fmt(o['tmax'], 1)} °C" if o["tmin"] is not None else ""),
            (f"{fmt(o['rr'], 1)} mm" if o["rr"] is not None else ""),
            (f"vind opptil {fmt(o['ffmax'], 1)} m/s" if o["ffmax"] is not None else ""),
            (f"{fmt(o['sd'])} cm snø" if o["sd"] is not None else "")] if x)
        for o in obs[:8])
    tmax_obs = [o["tmax"] for o in obs if o["tmax"] is not None]
    spr = (max(tmax_obs) - min(tmax_obs)) if len(tmax_obs) > 1 else None
    uvisse = ("Prognosen er hentet for to representative punkt og fanger ikke opp lokale forskjeller, inversjon eller le-effekter. "
              "Nullgradsgrensen er modellens høyde for 0 °C og tar ikke hensyn til flere nullgradslag. "
              + (f"Observert maksimumstemperatur varierte med {fmt(spr, 1)} °C mellom stasjonene i regionen siste døgn. " if spr else ""))
    return {
        "region": r["navn"], "id": rid, "laget": dt.datetime.now(OSLO).isoformat(timespec="minutes"),
        "tittel": tittel, "ingress": ingress.strip(),
        "dal": setning_punkt(dal, r["dal"][2], "Ved startpunktene"),
        "fjell": setning_punkt(fjell, r["fjell"][2], "Ved toppene"),
        "utsikter": utsikt,
        "observasjoner": obs_tekst or "Ingen stasjonsmålinger tilgjengelig for regionen.",
        "skredvarsel": ({"faregrad": v_dag["faregrad"], "tekst": v_dag["hovedtekst"], "problemer": v_dag["problemer"], "dato": v_dag["dato"]} if v_dag else None),
        "uvisse": uvisse.strip(),
        "grunnlag": {"prognose": "DWD ICON via Open-Meteo", "punkt": {"dal": r["dal"], "fjell": r["fjell"]},
                     "stasjoner": len(obs), "skredvarsel": "NVE Varsom"},
    }


def main():
    gammel = {}
    if os.path.exists(UT):
        try:
            gammel = json.load(open(UT, encoding="utf-8"))
        except Exception:
            gammel = {}
    regcache = gammel.get("_regioncache", {})
    ut = {"laget": dt.datetime.now(OSLO).isoformat(timespec="minutes"), "regioner": {str(k): v["navn"] for k, v in REGIONER.items()}, "feil": []}
    for navn, fn in (("prognose", prognose_regioner), ("skredvarsel", skredvarsel)):
        try:
            ut[navn] = fn()
        except Exception as e:
            ut["feil"].append(f"{navn}: {e}"); ut[navn] = gammel.get(navn)
    # nullgradsgrid oppdateres bare når det er eldre enn ca. 3 timer (sparer kall mot Open-Meteo)
    ng = gammel.get("nullgrad")
    alder = None
    if ng and ng.get("hentet"):
        alder = (dt.datetime.now(dt.timezone.utc) - dt.datetime.fromisoformat(ng["hentet"])).total_seconds()
    if ng is None or alder is None or alder > 170 * 60:
        try:
            ng = nullgradsgrid(); ng["hentet"] = dt.datetime.now(dt.timezone.utc).isoformat(timespec="minutes")
        except Exception as e:
            ut["feil"].append(f"nullgrad: {e}")
    ut["nullgrad"] = ng
    try:
        st, f = frost(regcache)
        ut["stasjoner"] = st if st is not None else gammel.get("stasjoner")
        if f:
            ut["feil"].append(f"frost: {f}")
    except Exception as e:
        ut["feil"].append(f"frost: {e}"); ut["stasjoner"] = gammel.get("stasjoner")
    ut["foremelding"] = {}
    for rid in REGIONER:
        try:
            fm = lag_foremelding(rid, ut.get("prognose") or {}, ut.get("skredvarsel") or {}, ut.get("stasjoner"))
            if fm:
                ut["foremelding"][str(rid)] = fm
        except Exception as e:
            ut["feil"].append(f"føremelding {rid}: {e}")
    ut["_regioncache"] = regcache
    os.makedirs(os.path.dirname(UT) or ".", exist_ok=True)
    json.dump(ut, open(UT, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    print("skrevet", UT, os.path.getsize(UT), "byte; feil:", ut["feil"])


if __name__ == "__main__":
    main()
