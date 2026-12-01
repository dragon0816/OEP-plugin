"""Write the synthetic 800 VDC sample editions to samples/.

Everything here is fictional: companies, products, specs, sources and standards. Two editions are written
so the compiler's change list has something to show:

- edition-2026-11.json: the previous edition.
- edition-2026-12.json: the current edition. One relation is confirmed, one company and its relation are
  added, the HVD-2000 probe-like product is added (closing a gap) and the SX-1000 card is updated, which makes
  its reviewed mapping stale so it is proposed for review again.

Run: python -B plugins/knowledge-dashboard/tools/make_samples.py
"""

import copy
import json
from pathlib import Path

SAMPLES = Path(__file__).resolve().parents[1] / "samples"


def src(title, path, locator=None):
    source = {"title": title, "url": f"https://example.invalid/{path}"}
    if locator:
        source["locator"] = locator
    return source


def t(en, zh):
    return {"en": en, "zh-TW": zh}


NODES = [
    ("app-800vdc", "application", None, t("AI server 800 VDC power distribution", "AI 伺服器 800 VDC 供電"), 0,
     t("High-voltage DC distribution from power sidecars to IT racks.", "從電源側櫃到 IT 機櫃的高壓直流配電。")),
    ("rack-power-sidecar", "rack", "app-800vdc", t("Power sidecar rack", "電源側櫃"), 1, None),
    ("rack-it", "rack", "app-800vdc", t("IT rack 800 VDC busway", "IT 機櫃 800 VDC 匯流排"), 2, None),
    ("mod-power-shelf", "module", "rack-power-sidecar", t("800 V power shelf", "800 V 電源架模組"), 1, None),
    ("mod-ssb", "module", "rack-power-sidecar", t("Solid-state DC breaker", "固態直流斷路器"), 2, None),
    ("mod-ibc", "module", "rack-it", t("800 V to 50 V intermediate bus converter", "800 V 轉 50 V 中間匯流排轉換器"), 1, None),
    ("comp-llc", "component", "mod-power-shelf", t("Isolated LLC stage", "隔離式 LLC 級"), 1, None),
    ("comp-ssb-switch", "component", "mod-ssb", t("Bidirectional switch assembly", "雙向開關組件"), 1, None),
    ("comp-ibc-stage", "component", "mod-ibc", t("High-ratio DC-DC stage", "高降壓比 DC-DC 級"), 1, None),
    ("ic-gate-driver", "ic", "comp-llc", t("Isolated gate driver IC", "隔離閘極驅動 IC"), 1, None),
    ("ic-controller", "ic", "comp-ibc-stage", t("Digital power controller", "數位電源控制器"), 1, None),
    ("ps-sic-1200", "power-semiconductor", "comp-llc", t("1200 V SiC MOSFET", "1200 V SiC MOSFET"), 2, None),
    ("ps-sic-ssb", "power-semiconductor", "comp-ssb-switch", t("SiC switch for DC breakers", "斷路器用 SiC 開關"), 1, None),
    ("ps-gan-650", "power-semiconductor", "comp-ibc-stage", t("650 V GaN transistor", "650 V GaN 電晶體"), 2, None),
]

COMPANIES = [
    ("co-arcwell", "Arcwell Rack Systems", ["Arcwell"], "Rack and busway integrator (fictional)."),
    ("co-voltaris", "Voltaris Power", ["Voltaris Power Co."], "Power shelf and converter maker (fictional)."),
    ("co-kestrel", "Kestrel Semiconductor", ["Kestrel Semi"], "Silicon carbide device maker (fictional)."),
    ("co-nimbus", "Nimbus Gate Devices", ["Nimbus"], "Isolated gate driver IC maker (fictional)."),
    ("co-brightfold", "Brightfold GaN", [], "Gallium nitride transistor maker (fictional)."),
    ("co-ferrolite", "Ferrolite Protection", [], "Solid-state breaker maker (fictional)."),
    ("co-quillon", "Quillon Controls", [], "Digital power controller maker (fictional)."),
]

RELATIONS = [
    ("rel-arcwell-sidecar", "co-arcwell", "rack-power-sidecar", "confirmed", "2026-10-02", "briefs/800vdc-racks", "p. 4"),
    ("rel-arcwell-ibc", "co-arcwell", "mod-ibc", "excluded", "2026-10-02", "briefs/800vdc-racks", "p. 5"),
    ("rel-voltaris-shelf", "co-voltaris", "mod-power-shelf", "confirmed", "2026-09-18", "news/voltaris-shelf", None),
    ("rel-voltaris-ibc", "co-voltaris", "mod-ibc", "inferred", "2026-08-30", "news/voltaris-roadmap", None),
    ("rel-kestrel-sic", "co-kestrel", "ps-sic-1200", "confirmed", "2026-07-12", "reports/sic-supply", "Table 3"),
    ("rel-kestrel-ssb", "co-kestrel", "ps-sic-ssb", "inferred", "2026-07-12", "reports/sic-supply", "Table 4"),
    ("rel-nimbus-gd", "co-nimbus", "ic-gate-driver", "confirmed", "2026-11-25", "news/nimbus-isolated-driver", None),
    ("rel-brightfold-gan", "co-brightfold", "ps-gan-650", "inferred", "2026-09-05", "news/brightfold-650v", None),
    ("rel-ferrolite-ssb", "co-ferrolite", "mod-ssb", "confirmed", "2026-10-21", "briefs/dc-protection", "p. 2"),
    ("rel-quillon-ctrl", "co-quillon", "ic-controller", "inferred", "2026-11-28", "news/quillon-controller", None),
]

TECHNOLOGIES = [
    ("tech-wbg-switching", t("Wide-bandgap fast switching (SiC/GaN)", "寬能隙快速切換（SiC/GaN）"),
     ["ps-sic-1200", "ps-gan-650", "comp-llc"]),
    ("tech-hv-isolation", t("High-voltage isolation and gate drive", "高壓隔離與閘極驅動"), ["ic-gate-driver", "comp-llc"]),
    ("tech-dc-protection", t("Solid-state DC protection", "固態直流保護"), ["mod-ssb", "ps-sic-ssb"]),
    ("tech-digital-control", t("Digital control and telemetry", "數位控制與遙測"), ["ic-controller", "mod-ibc"]),
]


def p(parameter, unit=None, **values):
    entry = {"parameter": parameter, **values}
    if unit:
        entry["unit"] = unit
    return entry


REQUIREMENTS = [
    ("req-sic-dpt", "tech-wbg-switching", t("Double-pulse switching transient capture", "雙脈衝切換暫態擷取"),
     [p("bandwidth", "MHz", min=500), p("rise_time", "ns", max=1), p("sample_rate", "GS/s", min=2.5)],
     "Generic double-pulse method DPT-EX-1 (fictional)", "2026-10-10"),
    ("req-sic-vds", "tech-wbg-switching", t("Drain-source voltage during switching", "切換時的汲源極電壓"),
     [p("differential_voltage", "V", min=0, max=1500), p("bandwidth", "MHz", min=200)], None, "2026-10-10"),
    ("req-gate-cmti", "tech-hv-isolation", t("Gate-source signal on a floating high side", "浮動高側的閘源極訊號"),
     [p("cmrr", "dB", min=100), p("common_mode_voltage", "V", min=0, max=1000), p("bandwidth", "MHz", min=500)],
     "Generic isolation test note ISO-EX-2 (fictional)", "2026-09-20"),
    ("req-gate-timing", "tech-hv-isolation", t("Gate driver propagation delay and skew", "閘極驅動傳遞延遲與偏移"),
     [p("channels", "ch", min=4), p("rise_time", "ns", max=0.5), p("bandwidth", "GHz", min=1)], None, "2026-09-20"),
    ("req-ssb-fault", "tech-dc-protection", t("Fault-current interruption capture", "故障電流切斷擷取"),
     [p("current", "A", min=0, max=2000), p("sample_rate", "GS/s", min=1), p("record_length", "Mpts", min=10)],
     None, "2026-10-21"),
    ("req-ssb-voltage", "tech-dc-protection", t("Bus voltage transient during interruption", "切斷時的匯流排電壓暫態"),
     [p("differential_voltage", "V", min=0, max=1000), p("bandwidth", "MHz", min=20)], None, "2026-10-21"),
    ("req-ctrl-decode", "tech-digital-control", t("Telemetry bus decode", "遙測匯流排解碼"),
     [p("protocol_decode", values=["I2C", "SPI"]), p("channels", "ch", min=4)], None, "2026-08-15"),
    ("req-ibc-ripple", "tech-digital-control", t("Output ripple and load step at 50 V", "50 V 輸出漣波與負載步階"),
     [p("bandwidth", "MHz", min=20), p("channels", "ch", min=8), p("record_length", "Mpts", min=50)], None, "2025-06-15"),
]


def spec(parameter, unit=None, condition=None, **values):
    entry = {"parameter": parameter, **values}
    if unit:
        entry["unit"] = unit
    if condition:
        entry["condition"] = condition
    return entry


PRODUCTS = [
    ("sx-500", "instrument", "SX-500 oscilloscope-like instrument", "scope-like", [
        spec("analog_bandwidth", "MHz", value=500), spec("max_sample_rate", "GS/s", value=2.5),
        spec("rise_time", "ns", value=0.7), spec("analog_channels", "ch", value=8),
        spec("record_length", "Mpts", value=25), spec("protocol_decode", values=["I2C", "SPI", "UART"])], None, "2026-05-10"),
    ("sx-1000", "instrument", "SX-1000 oscilloscope-like instrument", "scope-like", [
        spec("analog_bandwidth", "GHz", value=1), spec("max_sample_rate", "GS/s", value=5),
        spec("rise_time", "ps", value=350), spec("analog_channels", "ch", value=4),
        spec("record_length", "Mpts", value=20), spec("protocol_decode", values=["I2C"])], None, "2026-11-20"),
    ("sx-2500", "instrument", "SX-2500 oscilloscope-like instrument", "scope-like", [
        spec("analog_bandwidth", "MHz", value=2500), spec("max_sample_rate", "MS/s", value=20000),
        spec("rise_time", "ns", value=0.16), spec("analog_channels", "ch", value=4),
        spec("record_length", "Mpts", value=100)], None, "2026-04-02"),
    ("sx-opt-decode", "option", "Serial decode option for SX series", "scope-like", [
        spec("protocol_decode", values=["I2C", "SPI", "UART", "CAN"])], ["sx-1000", "sx-2500"], "2026-04-02"),
    ("sol-dpt-kit", "solution", "Double-pulse test solution kit", "scope-like", [
        spec("analog_bandwidth", "GHz", value=1), spec("max_sample_rate", "GS/s", value=10),
        spec("rise_time", "ns", value=0.35), spec("analog_channels", "ch", value=4)], None, "2026-08-01"),
    ("hvd-1500", "instrument", "HVD-1500 high-voltage differential probe-like accessory", "probe-like", [
        spec("differential_range", "V", min=-1500, max=1500), spec("common_mode_range", "V", min=-1500, max=1500),
        spec("bandwidth", "MHz", value=200), spec("rise_time", "ns", value=1.75),
        spec("cmrr", "dB", "at 1 MHz", value=80)], None, "2026-03-15"),
    ("hvd-2000", "instrument", "HVD-2000 high-voltage differential probe-like accessory", "probe-like", [
        spec("differential_range", "kV", min=-2, max=2), spec("common_mode_range", "V", min=-2000, max=2000),
        spec("bandwidth", "MHz", value=400), spec("rise_time", "ns", value=0.9),
        spec("cmrr", "dB", "at 1 MHz", value=85)], None, "2026-11-15"),
    ("hvd-3000", "instrument", "HVD-3000 high-voltage differential probe-like accessory", "probe-like", [
        spec("differential_range", "V", min=-3000, max=3000), spec("common_mode_range", "V", min=-3000, max=3000),
        spec("bandwidth", "MHz", value=100), spec("rise_time", "ns", value=3.5),
        spec("cmrr", "dB", "at 1 MHz", value=70)], None, "2026-03-15"),
    ("ipr-1000", "instrument", "IPR-1000 isolated probe-like accessory", "probe-like", [
        spec("differential_range", "V", min=-50, max=50), spec("common_mode_range", "V", min=-2000, max=2000),
        spec("bandwidth", "GHz", value=1), spec("rise_time", "ns", value=0.35),
        spec("cmrr", "dB", "at 100 MHz", value=120)], None, "2026-06-20"),
    ("cp-500", "instrument", "CP-500 current probe-like accessory", "probe-like", [
        spec("current_range", "A", min=-500, max=500), spec("bandwidth", "MHz", value=50),
        spec("rise_time", "ns", value=7)], None, "2026-02-11"),
]

MAPPINGS = [
    ("map-sic-dpt-sx-1000", "req-sic-dpt", "sx-1000", "full", "confirmed",
     "bandwidth 1 GHz, sample rate 5 GS/s and rise time 350 ps all meet the requirement with headroom.", None,
     "2026-09-01"),
    ("map-sic-vds-hvd-1500", "req-sic-vds", "hvd-1500", "partial", "confirmed",
     "Covers 1500 V without the 20 % headroom; bandwidth meets 200 MHz without headroom.",
     None, "2026-10-15"),
    ("map-ctrl-decode-sx-2500", "req-ctrl-decode", "sx-2500", "none", "overridden",
     "No protocol decode data on the base instrument.", "Decode needs the serial decode option; the base unit alone does not decode.",
     "2026-10-20"),
    ("map-sic-dpt-ipr-1000", "req-sic-dpt", "ipr-1000", "partial", "rejected",
     "Probe bandwidth and rise time meet the requirement; sample rate needs a scope-like instrument.",
     "An isolated probe alone is not a double-pulse setup; track the solution kit instead.", "2026-10-20"),
]


def card(number, kind, key, title, fields):
    return {"id": f"card-{number:04d}", "type": kind, "key": key, "title": title, "version": "1", "fields": fields}


def build(previous=False):
    cards = []
    number = 1

    def add(kind, key, title, fields):
        nonlocal number
        cards.append(card(number, kind, key, title, fields))
        number += 1

    for key, level, parent, name, order, description in NODES:
        fields = {"name": name, "level": level, "order": str(order) if key == "rack-it" else order}
        if parent:
            fields["parent"] = parent
        if description:
            fields["description"] = description
        add("architecture-node", key, name["en"], fields)
    for key, name, aliases, description in COMPANIES:
        if previous and key == "co-quillon":
            continue
        fields = {"name": name, "aliases": aliases, "website": f"https://example.invalid/companies/{key[3:]}",
                  "description": description}
        add("company", key, name, fields)
    for key, company, node, status, date, path, locator in RELATIONS:
        if previous and key == "rel-quillon-ctrl":
            continue
        if previous and key == "rel-nimbus-gd":
            status, date = "inferred", "2026-08-12"
        fields = {"company": company, "node": node, "status": status, "date": date,
                  "source": src(f"Fictional source: {path.split('/')[-1].replace('-', ' ')}", path, locator)}
        add("relation", key, f"{company} at {node}", fields)
    for key, name, nodes in TECHNOLOGIES:
        add("technology", key, name["en"], {"name": name, "nodes": nodes})
    for key, technology, name, parameters, standard, date in REQUIREMENTS:
        fields = {"technology": technology, "name": name, "parameters": parameters, "date": date,
                  "source": src("Fictional application note: 800 VDC measurement needs", "notes/800vdc-measurement",
                                f"section {key[4:]}")}
        if standard:
            fields["standard"] = standard
        add("requirement", key, name["en"], fields)
    for key, kind, name, line, specs, bases, date in PRODUCTS:
        if previous and key == "hvd-2000":
            continue
        if previous and key == "sx-1000":
            date = "2026-06-01"
        fields = {"type": kind, "name": name, "productLine": line, "versionDate": date,
                  "specs": json.dumps(specs, ensure_ascii=False) if key == "sx-500" else copy.deepcopy(specs),
                  "source": src(f"{name.split(' ')[0]} datasheet (fictional)", f"datasheets/{key}", "Table 1")}
        if bases:
            fields["baseProducts"] = bases
        add("product", key, name, fields)
    for key, requirement, product, verdict, status, basis, reason, date in MAPPINGS:
        fields = {"requirement": requirement, "product": product, "verdict": verdict, "reviewStatus": status,
                  "basis": basis, "judgedBy": "reviewer", "date": date}
        if reason:
            fields["reason"] = reason
        add("mapping", key, f"{requirement} x {product}", fields)
    add("note", "unrelated-note", "A card of another type", {"text": "Ignored by the dashboard."})
    edition = {
        "knowledgeBaseId": "kb-800vdc-demo",
        "name": "800 VDC market map (synthetic)",
        "type": "wiki",
        "editionId": "ed-2026-11-03" if previous else "ed-2026-12-01",
        "kind": "publication",
        "createdAt": "2026-11-03T09:00:00Z" if previous else "2026-12-01T09:00:00Z",
        "cardCount": len(cards),
    }
    return {"format": "kd.edition-export/v1", "edition": edition, "cards": cards}


def main():
    SAMPLES.mkdir(exist_ok=True)
    for name, previous in (("edition-2026-11.json", True), ("edition-2026-12.json", False)):
        text = json.dumps(build(previous), ensure_ascii=False, indent=1) + "\n"
        (SAMPLES / name).write_text(text, encoding="utf-8", newline="\n")
        print(f"wrote samples/{name}")


if __name__ == "__main__":
    main()
