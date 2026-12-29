"""Browser tests for the card, run in Chromium against tests/harness.html.

Usage: python3 tests/run_tests.py   (set CHROME_PATH to use an installed Chrome)
"""
import functools
import http.server
import json
import os
import pathlib
import threading

from playwright.sync_api import sync_playwright

ROOT = pathlib.Path(__file__).resolve().parent.parent
failures = []
DEFAULT_COLOR = "var(--state-binary_sensor-occupancy-on-color, var(--state-binary_sensor-on-color, var(--state-binary_sensor-active-color, #ffc45a)))"


def serve():
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(ROOT))
    handler.log_message = lambda *a, **k: None
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


def check(name, condition, detail=""):
    print(("PASS  " if condition else "FAIL  ") + name + (f"  [{detail}]" if detail and not condition else ""))
    if not condition:
        failures.append(name)


def run():
    server = serve()
    url = f"http://127.0.0.1:{server.server_address[1]}/tests/harness.html"
    with sync_playwright() as p:
        kwargs = {"args": ["--proxy-bypass-list=127.0.0.1"]}
        if os.environ.get("CHROME_PATH"):
            kwargs["executable_path"] = os.environ["CHROME_PATH"]
            kwargs["args"].append("--no-sandbox")
        browser = p.chromium.launch(**kwargs)
        page = browser.new_page(viewport={"width": 800, "height": 600})
        page.goto(url)

        def js(expr, arg=None):
            return page.evaluate(expr, arg)

        def make(config, extra=None):
            js("([c, e]) => window.makeCard(c, e)", [{"type": "custom:area-summary-card", **config}, extra])

        sr = "document.querySelector('area-summary-card').shadowRoot"

        def text(sel):
            return js(f"{sr}.querySelector('{sel}').textContent")

        def hidden(sel):
            return js(f"{sr}.querySelector('{sel}').hidden")

        # 1. Headline from an area, falling back to the id.
        make({"area": "great_room"})
        check("area name is the headline", text(".name") == "Great Room", text(".name"))
        make({"area": "nowhere"})
        check("unknown area falls back to its id", text(".name") == "nowhere", text(".name"))

        # 2. Plain name, empty name, no headline.
        make({"name": "Welcome", "area": "great_room"})
        check("plain name wins over the area", text(".name") == "Welcome", text(".name"))
        check("plain name opens no subscription", js("window.subs.length") == 0)
        make({"name": "", "area": "great_room"})
        check("empty name hides the headline", hidden(".name") is True)
        make({})
        check("no name and no area hides the headline", hidden(".name") is True)

        # 3. Templated name.
        make({"name": "{{ 'Good' }} afternoon", "area": "great_room"})
        subs = js("window.subs.map(s => s.msg)")
        check("templated name subscribes once", len(subs) == 1 and subs[0]["type"] == "render_template" and subs[0]["template"] == "{{ 'Good' }} afternoon", subs)
        check("area variables are passed to templates", subs[0]["variables"] == {"area_id": "great_room", "area_name": "Great Room"}, subs)
        check("headline is empty until the template answers", hidden(".name") is True)
        js("window.push(0, 'Good afternoon')")
        check("template result shows as the headline", text(".name") == "Good afternoon" and hidden(".name") is False, text(".name"))
        js("window.push(0, 42)")
        check("non-text results are shown as text", text(".name") == "42", text(".name"))
        js("window.subs[0].cb({ error: 'boom' })")
        check("a template error is shown plainly", text(".name") == "Template error", text(".name"))
        check("a template error is styled", js(f"{sr}.querySelector('.name').classList.contains('error')") is True)

        # 4. Subscriptions follow the element's life.
        make({"name": "{{ 1 }}"})
        js("document.querySelector('area-summary-card').remove()")
        check("subscriptions end when the card is removed", js("window.unsubbed") == 1, js("window.unsubbed"))
        js("document.getElementById('host').appendChild(document.querySelector('area-summary-card') || document.createElement('div'))")
        make({"name": "{{ 1 }}"})
        js("document.querySelector('area-summary-card').setConfig({type: 'custom:area-summary-card', name: 'plain'})")
        check("a new config drops the old subscription", js("window.unsubbed") == 1, js("window.unsubbed"))
        js("""(() => { const c = document.querySelector('area-summary-card'); const p = c.parentNode; c.remove(); p.appendChild(c); })()""")
        make({"name": "{{ 1 }}"})
        js("""(() => { const c = document.querySelector('area-summary-card'); const p = c.parentNode; c.remove(); window.subs.length = 0; p.appendChild(c); })()""")
        page.wait_for_timeout(50)
        check("subscriptions return when the card is added back", js("window.subs.length") == 1, js("window.subs.length"))

        # 5. Lines below: entity, attribute, label, prefix and suffix.
        make({
            "name": "Home",
            "status": [
                {"entity": "sensor.humidity"},
                {"entity": "binary_sensor.problem", "attribute": "status", "label": "Status"},
                {"entity": "sensor.alarm", "prefix": "Alarm: ", "suffix": "."},
                "binary_sensor.problem",
            ],
        })
        lines = js(f"[...{sr}.querySelectorAll('.line')].map(l => [l.querySelector('.label').textContent, l.querySelector('.value').textContent, l.hidden])")
        check("entity line shows the formatted state", lines[0] == ["", "50 %", False], lines)
        check("attribute line shows the formatted attribute and a label", lines[1] == ["Status", "fmt:All systems normal.", False], lines)
        check("prefix and suffix wrap the value", lines[2][1] == "Alarm: disarmed.", lines)
        check("a bare string is an entity line", lines[3][1] == "Off", lines)
        check("lines are shown", hidden(".lines") is False)

        # 6. Missing entity, missing attribute, template line.
        make({"status": [{"entity": "sensor.nope"}, {"entity": "sensor.humidity", "attribute": "nothing"}, {"template": "{{ 'x' }}"}]})
        lines = js(f"[...{sr}.querySelectorAll('.line')].map(l => [l.querySelector('.value').textContent, l.hidden])")
        check("a missing entity is named", lines[0][0] == "sensor.nope not found", lines)
        check("a missing attribute hides the line", lines[1] == ["", True], lines)
        js("window.push(0, 'Humidity is good at 50%')")
        lines = js(f"[...{sr}.querySelectorAll('.line')].map(l => l.querySelector('.value').textContent)")
        check("a template line shows its result", lines[2] == "Humidity is good at 50%", lines)
        check("each template line subscribes separately", js("window.subs.length") == 1, js("window.subs.length"))
        make({"status": [{"template": "{{ x }}"}]})
        js("window.push(0, '\\n A\\nB \\n')")
        check("a template line trims its edges", js(f"{sr}.querySelector('.value').textContent") == "A\nB", js(f"{sr}.querySelector('.value').textContent"))
        check("new lines in a line stay as line breaks", js(f"getComputedStyle({sr}.querySelector('.value')).whiteSpace") == "pre-line")

        # 6b. Name icon.
        make({"name": "Alerts", "icon": "mdi:alert", "show_icon": True})
        check("name icon shows with show_icon", js(f"{sr}.querySelector('.nameicon').getAttribute('icon')") == "mdi:alert" and js(f"{sr}.querySelector('.nameicon').hidden") is False)
        make({"name": "Alerts", "icon": "mdi:alert"})
        check("an icon is not shown unless show_icon is on", js(f"{sr}.querySelector('.nameicon').hidden") is True)
        make({"area": "lounge"})
        check("the area's icon is not shown by default either", js(f"{sr}.querySelector('.nameicon').hidden") is True)
        make({"area": "lounge", "show_icon": True})
        check("show_icon uses the area's own icon when the card has none", js(f"{sr}.querySelector('.nameicon').getAttribute('icon')") == "mdi:sofa" and js(f"{sr}.querySelector('.nameicon').hidden") is False)
        make({"area": "lounge", "show_icon": True, "icon": "mdi:alert"})
        check("the card's icon wins over the area's", js(f"{sr}.querySelector('.nameicon').getAttribute('icon')") == "mdi:alert")
        make({"area": "lounge", "show_icon": True, "icon": "area"})
        check("icon: area still means the area's icon", js(f"{sr}.querySelector('.nameicon').getAttribute('icon')") == "mdi:sofa")
        make({"name": "Alerts"})
        check("no name icon is hidden", js(f"{sr}.querySelector('.nameicon').hidden") is True)
        make({"name": "", "icon": "mdi:alert", "show_icon": True})
        check("icon hides with an empty name", js(f"{sr}.querySelector('.namerow').hidden") is True)
        make({"area": "great_room", "icon": "area", "show_icon": True})
        check("area icon is hidden when the area has none", js(f"{sr}.querySelector('.nameicon').hidden") is True)

        # 6c. for_each rows.
        js("""(() => { window.states['sensor.alerts'] = { state: '2', attributes: { Alerts: [{ Event: 'Flood', Headline: 'Watch' }, { Event: 'Wind', Headline: 'Advisory' }] } }; })()""")
        make({"status": [{"entity": "sensor.alerts", "attribute": "Alerts", "for_each": "{Event}: {Headline}", "icon": "mdi:alert", "empty": "None"}, {"entity": "sensor.humidity"}]})
        rows = js(f"[...{sr}.querySelectorAll('.line')].map(l => [l.querySelector('.value').textContent, !!l.querySelector('.icon')])")
        check("for_each makes a row per item, in place", rows[0] == ["Flood: Watch", True] and rows[1] == ["Wind: Advisory", True] and len(rows) == 3 and rows[2][1] is False, rows)
        js("""(() => { window.states['sensor.alerts'] = { state: '0', attributes: { Alerts: [] } }; document.querySelector('area-summary-card').hass = makeHass(); })()""")
        rows = js(f"[...{sr}.querySelectorAll('.line')].map(l => l.querySelector('.value').textContent)")
        check("for_each shows the empty text", rows[0] == "None" and len(rows) == 2, rows)
        js("""(() => { window.states['sensor.alerts'] = { state: '1', attributes: { Alerts: ['a'] } }; document.querySelector('area-summary-card').hass = makeHass(); })()""")
        make({"status": [{"entity": "sensor.alerts", "attribute": "Alerts", "for_each": "{value}!"}]})
        check("plain items use {value}", js(f"{sr}.querySelector('.value').textContent") == "a!")
        make({"status": [{"entity": "sensor.alerts", "attribute": "Alerts", "for_each": "{x}"}]})
        check("for_each hides when nothing is left", js(f"{sr}.querySelectorAll('.line').length") == 0)
        err = js("""(() => { try { document.createElement('area-summary-card').setConfig({ status: [{ entity: 'sensor.a', for_each: '{x}' }] }); return ''; } catch (e) { return e.message; } })()""")
        check("for_each needs an attribute", "attribute" in err, err)

        # padding
        make({"name": "Hi"})
        pad = lambda: js(f"getComputedStyle({sr}.querySelector('.root')).padding")
        check("the default padding is 0 16px", pad() == "0px 16px", pad())
        make({"name": "Hi", "padding": "12px 16px 0"})
        check("padding takes CSS shorthand", pad() == "12px 16px 0px", pad())
        make({"name": "Hi", "padding": 10})
        check("a number is pixels on all sides", pad() == "10px", pad())

        # margin
        hostm = lambda: js("(() => { const c = getComputedStyle(document.querySelector('area-summary-card')); return [c.marginTop, c.marginRight, c.marginBottom, c.marginLeft]; })()")
        hostw = lambda: js("document.querySelector('area-summary-card').getBoundingClientRect().width")
        make({"name": "Hi"})
        w0 = hostw()
        check("no margin by default", hostm() == ["0px", "0px", "0px", "0px"], hostm())
        make({"name": "Hi", "margin": "0 -8px 0 0"})
        check("margin takes CSS shorthand with negatives, and a negative right margin widens the card", hostm() == ["0px", "-8px", "0px", "0px"] and abs(hostw() - w0 - 8) < 1, [hostm(), hostw(), w0])
        make({"name": "Hi", "margin": 10})
        check("a margin number is pixels on all sides", hostm() == ["10px"] * 4, hostm())
        make({"name": "Hi", "margin": "-10 0 0"})
        check("plain numbers in a margin shorthand are pixels", hostm() == ["-10px", "0px", "0px", "0px"], hostm())
        make({"name": "Hi", "margin": "calc(100% - 20px) 0"})
        check("a calc() is one token", hostm()[1] == "0px" and hostm()[0] != "0px", hostm())
        make({"name": "Hi", "margin": 6})
        make({"name": "Hi"})
        check("removing the margin from the config removes it", hostm() == ["0px", "0px", "0px", "0px"], hostm())

        # 6d. Maximum height of the lines.
        make({"status": ["sensor.humidity", "sensor.humidity", "sensor.humidity"], "status_max_height": 30})
        mh = js(f"(() => {{ const l = {sr}.querySelector('.lines'); const cs = getComputedStyle(l); return [cs.maxHeight, cs.overflowY, l.scrollHeight > l.clientHeight]; }})()")
        check("status_max_height limits and scrolls the lines", mh == ["30px", "auto", True], mh)

        # 6e. label: auto.
        js("""(() => { window.states['sensor.humidity'].attributes.friendly_name = 'Indoor humidity'; })()""")
        make({"status": [{"entity": "sensor.humidity", "label": "auto"}, {"entity": "sensor.nope", "label": "auto"}], "sensors": []})
        labs = js(f"[...{sr}.querySelectorAll('.line')].map(l => [l.querySelector('.label').textContent, l.querySelector('.label').hidden])")
        check("label auto uses the friendly name", labs[0] == ["Indoor humidity", False] and labs[1][1] is True, labs)

        # 7. Lines follow state changes.
        make({"status": [{"entity": "sensor.humidity"}]})
        js("""(() => { window.states['sensor.humidity'] = { state: '61', attributes: { unit_of_measurement: '%' } };
              document.querySelector('area-summary-card').hass = makeHass(); })()""")
        check("a new hass updates the line", js(f"{sr}.querySelector('.value').textContent") == "61 %")

        # 8. Above card.
        make({"heading_card": {"type": "custom:stub-weather", "entity": "weather.x"}, "name": "Hi"})
        check("above card is created with its config", js("window.created") == {"type": "custom:stub-weather", "entity": "weather.x"}, js("window.created"))
        check("above card is mounted", "stub:custom:stub-weather" in js(f"{sr}.querySelector('.above').textContent"))
        check("above card receives hass", js("window.stubHass") >= 1, js("window.stubHass"))
        make({"name": "Hi"})
        check("without an above card nothing is mounted", js(f"{sr}.querySelector('.above').children.length") == 0)

        # 9. Tap actions.
        make({"name": "Hi", "status": [{"entity": "binary_sensor.problem", "tap_action": {"action": "navigate", "navigation_path": "problems"}}, {"entity": "sensor.alarm"}]})
        check("headline is not tappable by default", js(f"{sr}.querySelector('.name').classList.contains('tappable')") is False)
        check("a line with an action is tappable", js(f"{sr}.querySelectorAll('.line')[0].classList.contains('tappable')") is True)
        check("a line without an action is not tappable", js(f"{sr}.querySelectorAll('.line')[1].classList.contains('tappable')") is False)
        js(f"{sr}.querySelectorAll('.line')[0].click()")
        acts = js("window.actions")
        check("tapping a line fires hass-action with the entity and action", len(acts) == 1 and acts[0]["action"] == "tap" and acts[0]["config"]["entity"] == "binary_sensor.problem" and acts[0]["config"]["tap_action"]["navigation_path"] == "problems", acts)
        js(f"{sr}.querySelectorAll('.line')[0].dispatchEvent(new KeyboardEvent('keydown', {{key: 'Enter'}}))")
        check("Enter also runs the action", len(js("window.actions")) == 2, js("window.actions"))
        make({"name": "Hi", "tap_action": {"action": "navigate", "navigation_path": "weather"}})
        js(f"{sr}.querySelector('.name').click()")
        acts = js("window.actions")
        check("tapping the headline runs its action", len(acts) == 1 and acts[0]["config"]["tap_action"]["navigation_path"] == "weather", acts)
        # disable_tap_actions: nothing is tappable and a tap goes to whatever holds the card.
        full = {"name": "Hi", "tap_action": {"action": "navigate", "navigation_path": "weather"},
                "sensors": [{"entity": "sensor.temp", "tap_action": {"action": "more-info"}}, "sensor.humidity"],
                "sensor_tap_action": {"action": "more-info"},
                "status": [{"entity": "binary_sensor.problem", "tap_action": {"action": "navigate", "navigation_path": "problems"}}]}
        make(full)
        check("by default the name, sensors and status lines are tappable", js(f"{sr}.querySelectorAll('.tappable').length") >= 4, js(f"{sr}.querySelectorAll('.tappable').length"))
        make({**full, "disable_tap_actions": False})
        check("disable_tap_actions: false changes nothing", js(f"{sr}.querySelectorAll('.tappable').length") >= 4)
        make({**full, "disable_tap_actions": True})
        check("disable_tap_actions: nothing is tappable", js(f"{sr}.querySelectorAll('.tappable, [role=button]').length") == 0, js(f"{sr}.querySelectorAll('.tappable').length"))
        check("disable_tap_actions: no tab stops are left", js(f"[...{sr}.querySelectorAll('.name, .chip, .line')].every(e => e.tabIndex < 0 || e.getAttribute('tabindex') === null)"))
        js("window.__actions = []; window.__parent = 0; document.addEventListener('hass-action', (e) => window.__actions.push(e.detail.config))")
        js(f"document.addEventListener('click', () => window.__parent++, {{ once: true }}); {sr}.querySelector('.chip').click()")
        check("disable_tap_actions: a tap on a sensor runs no action and reaches the parent", js("window.__actions.length") == 0 and js("window.__parent") == 1, js("[window.__actions.length, window.__parent]"))
        js(f"{sr}.querySelector('.name').click(); {sr}.querySelector('.line').click()")
        check("disable_tap_actions: name and status line run no action", js("window.__actions.length") == 0, js("window.__actions"))
        make({**full, "disable_tap_actions": "true"})
        check("disable_tap_actions accepts the string true", js(f"{sr}.querySelectorAll('.tappable').length") == 0)
        make({"name": "Hi", "tap_action": {"action": "none"}})
        check("action none is not tappable", js(f"{sr}.querySelector('.name').classList.contains('tappable')") is False)

        # 10. Sizes and alignment.
        make({"name": "Hi", "status": ["sensor.humidity"]})
        sizes = js(f"[getComputedStyle({sr}.querySelector('.name')).fontSize, getComputedStyle({sr}.querySelector('.line')).fontSize]")
        check("default sizes are 60px and 18px", sizes == ["60px", "18px"], sizes)
        make({"name": "Hi", "status": ["sensor.humidity"], "name_size": 40, "status_size": "1.5em", "line_height": 1.3})
        sizes = js(f"[getComputedStyle({sr}.querySelector('.name')).fontSize, getComputedStyle({sr}.querySelector('.name')).lineHeight]")
        check("name_size and line_height apply", sizes == ["40px", "52px"], sizes)
        check("status_size applies", js(f"getComputedStyle({sr}.querySelector('.line')).fontSize") != "18px")
        make({"name": "Hi", "align": "center"})
        check("align center", js(f"getComputedStyle({sr}.querySelector('.root')).alignItems") == "center")
        make({"name": "Hi", "align": "right"})
        check("align right", js(f"getComputedStyle({sr}.querySelector('.root')).alignItems") in ("flex-end", "flow-end"))
        make({"name": "Hi"})
        check("default alignment is left", js(f"getComputedStyle({sr}.querySelector('.root')).alignItems") in ("flex-start", "flow-start"))
        check("the background is transparent", js(f"getComputedStyle(document.querySelector('area-summary-card')).backgroundColor") in ("rgba(0, 0, 0, 0)", "transparent"))

        # 10b. Vertical alignment (the card fills a taller container).
        js("document.getElementById('host').style.height = '300px'")

        def rel(sel):
            return js(f"""(() => {{ const h = document.getElementById('host').getBoundingClientRect(); const r = {sr}.querySelector('{sel}').getBoundingClientRect(); return [r.top - h.top, h.bottom - r.bottom]; }})()""")

        make({"name": "Hi"})
        top, bottom = rel(".name")
        check("default vertical alignment is top", top < 5 and bottom > 150, (top, bottom))
        make({"name": "Hi", "vertical_align": "bottom"})
        top, bottom = rel(".name")
        check("vertical_align bottom puts the content at the bottom", bottom < 5 and top > 150, (top, bottom))
        make({"name": "Hi", "vertical_align": "center"})
        top, bottom = rel(".name")
        check("vertical_align center centers the content", abs(top - bottom) < 3 and top > 50, (top, bottom))
        # name: the name stays at the same height whatever is above or below it.
        def name_top(cfg):
            make({"name": "Hi", "vertical_align": "name", **cfg})
            return js(f"(() => {{ const h = document.getElementById('host').getBoundingClientRect(); const r = {sr}.querySelector('.name').getBoundingClientRect(); return [r.top - h.top + r.height / 2, h.height / 2]; }})()")
        ys = [name_top({}),
              name_top({"status": [{"template": "one"}]}),
              name_top({"sensors": [{"template": "a"}, {"template": "b"}]}),
              name_top({"sensors": [{"template": "a"}], "status": [{"template": "x"}, {"template": "y"}]})]
        check("vertical_align name centers the name", all(abs(y[0] - y[1]) < 2 for y in ys), ys)
        make({"name": "Hi", "vertical_align": "name", "sensors": [{"template": "a"}], "status": [{"template": "x"}]})
        o = js(f"(() => {{ const q = s => {sr}.querySelector(s).getBoundingClientRect(); return [q('.chips').bottom <= q('.name').top + 1, q('.lines').top >= q('.name').bottom - 1]; }})()")
        check("chips stay above and lines below the name", o == [True, True], o)
        js("document.getElementById('host').style.height = ''")
        make({"name": "Hi", "vertical_align": "bottom"})
        check("without extra height the card is as tall as its content", js(f"document.querySelector('area-summary-card').getBoundingClientRect().height") < 120, js(f"document.querySelector('area-summary-card').getBoundingClientRect().height"))

        # 10c. Width of the card above.
        wcfg = {"heading_card": {"type": "custom:stub-weather"}, "name": "Hi"}
        make(wcfg)
        check("the card above takes the full width by default", js(f"{sr}.querySelector('.above').getBoundingClientRect().width") > 500)
        make({**wcfg, "heading_width": 300})
        check("heading_width limits the card above", js(f"{sr}.querySelector('.above').getBoundingClientRect().width") == 300)
        make({**wcfg, "heading_width": "50%"})
        check("heading_width takes any CSS length", abs(js(f"{sr}.querySelector('.above').getBoundingClientRect().width") - 284) < 20)
        make({**wcfg, "heading_width": 300, "align": "right"})
        right = js(f"(() => {{ const a = {sr}.querySelector('.above').getBoundingClientRect(); const r = {sr}.querySelector('.root').getBoundingClientRect(); return r.right - 16 - a.right; }})()")
        check("a narrow card above follows the alignment", abs(right) < 2, right)

        # 10d. Icons on the lines.
        make({"status": [{"entity": "sensor.humidity", "icon": "mdi:water-percent"}, {"entity": "sensor.humidity", "icon": "auto"}, {"entity": "sensor.nope", "icon": "auto"}, {"entity": "sensor.alarm"}]})
        icons = js(f"[...{sr}.querySelectorAll('.line')].map(l => { '{' } const i = l.querySelector('.icon'); return i ? [i.tagName.toLowerCase(), i.getAttribute('icon'), i.hidden] : null; {'}'})")
        check("a line shows its icon", icons[0] == ["ha-icon", "mdi:water-percent", False], icons)
        check("icon auto uses the state icon", icons[1][0] == "ha-state-icon" and icons[1][2] is False, icons)
        check("icon auto hides when the entity is missing", icons[2][2] is True, icons)
        check("a line without icon has none", icons[3] is None, icons)
        st = js(f"{sr}.querySelectorAll('.icon')[1].stateObj.state")
        check("the state icon gets the state object", st == "61", st)

        # 10e. Chips above the name.
        make({"name": "Hi", "sensors": [
            {"entity": "sensor.humidity", "icon": "mdi:water-percent"},
            {"entity": "sensor.alarm", "icon": "auto", "label": "Alarm"},
            {"template": "{{ 1 }} lx", "tap_action": {"action": "navigate", "navigation_path": "energy"}},
            "sensor.humidity",
        ]})
        chips = js(f"[...{sr}.querySelectorAll('.chip')].map(c => [c.querySelector('.label').textContent, c.querySelector('.value').textContent, c.hidden, !!c.querySelector('.icon')])")
        check("chips show formatted values", chips[0] == ["", "61 %", False, True] and chips[3][1] == "61 %", chips)
        check("a chip can have a label and the entity's icon", chips[1] == ["Alarm", "disarmed", False, True], chips)
        check("chips are shown in a row above the name", hidden(".chips") is False and js(f"{sr}.querySelector('.chips').nextElementSibling.className") == "namerow")
        check("a template chip subscribes", js("window.subs.length") == 1 and js("window.subs[0].msg.template") == "{{ 1 }} lx", js("window.subs.length"))
        js("window.push(0, '1 lx')")
        check("a template chip shows its result", js(f"{sr}.querySelectorAll('.chip')[2].querySelector('.value').textContent") == "1 lx")
        js(f"{sr}.querySelectorAll('.chip')[2].click()")
        acts = js("window.actions")
        check("a chip can run an action", len(acts) == 1 and acts[0]["config"]["tap_action"]["navigation_path"] == "energy", acts)
        row = js(f"getComputedStyle({sr}.querySelector('.chips')).flexDirection")
        check("chips sit in a row", row == "row", row)
        check("default chip size is 14px", js(f"getComputedStyle({sr}.querySelector('.chip')).fontSize") == "14px")
        make({"name": "Hi", "sensors": ["sensor.humidity"], "sensor_size": 20})
        check("sensor_size applies", js(f"getComputedStyle({sr}.querySelector('.chip')).fontSize") == "20px")
        make({"name": "Hi", "sensors": ["sensor.humidity"], "align": "center"})
        check("chips follow the alignment", js(f"getComputedStyle({sr}.querySelector('.chips')).justifyContent") == "center")
        make({"name": "Hi"})
        check("no chips, no chip row", hidden(".chips") is True)
        make({"name": "Hi", "sensors": ["sensor.nope"]})
        check("a missing chip entity is named", js(f"{sr}.querySelector('.chip .value').textContent") == "sensor.nope not found")

        # 11. Config checks.
        def rejects(config):
            return js("""(c) => { try { document.createElement('area-summary-card').setConfig(c); return false; } catch (e) { return true; } }""", config)
        check("padding must be a length", rejects({"padding": {}}))
        check("margin must be a length or up to four", rejects({"margin": {}}) and rejects({"margin": "1 2 3 4 5"}) and not rejects({"margin": "1 2 3 4"}) and not rejects({"margin": "calc(1px + 2px) 0"}))

        check("above needs a type", rejects({"heading_card": {"entity": "x"}}))
        check("above must be a mapping", rejects({"heading_card": "weather"}))
        check("a line needs an entity or a template", rejects({"status": [{"label": "x"}]}))
        check("a line must be a string or mapping", rejects({"status": [3]}))
        check("align is checked", rejects({"align": "middle"}))
        check("above and chips together are fine (the sensors show)", not rejects({"heading_card": {"type": "custom:stub-weather"}, "sensors": ["sensor.humidity"]}))
        check("an empty chips list with above is fine", not rejects({"heading_card": {"type": "custom:stub-weather"}, "sensors": []}))
        check("a chip needs an entity or a template", rejects({"sensors": [{"icon": "mdi:x"}]}))
        check("vertical_align is checked", rejects({"vertical_align": "middle"}))
        check("heading_width must be a length", rejects({"heading_width": {}}))
        check("a single mapping for below is accepted", not rejects({"status": {"entity": "sensor.humidity"}}))
        check("a minimal config is accepted", not rejects({}))
        check("not a mapping is rejected", js("""() => { try { document.createElement('area-summary-card').setConfig(null); return false; } catch (e) { return true; } }"""))

        # 12. Grid options.
        make({"name": "Hi"})
        go = js("document.querySelector('area-summary-card').getGridOptions()")
        check("grid options ask for full width and automatic height", go["columns"] == "full" and go["rows"] == "auto", go)

        # 12b. Renamed options: icon and sensors, with the old names still working.
        make({"name": "Alerts", "icon": "mdi:alert", "show_icon": True})
        check("icon shows the icon next to the name", js(f"{sr}.querySelector('.nameicon').getAttribute('icon')") == "mdi:alert")
        make({"name": "Hi", "sensors": ["sensor.humidity", {"entity": "sensor.temp"}]})
        check("sensors shows the sensor row", js(f"{sr}.querySelectorAll('.chip').length") == 2)
        make({"name": "Hi", "sensors": ["sensor.humidity", {"entity": "sensor.temp", "tap_action": {"action": "none"}}], "sensor_tap_action": {"action": "more-info"}})
        tap = js(f"[...{sr}.querySelectorAll('.chip')].map(c => c.classList.contains('tappable'))")
        check("sensor_tap_action applies to sensors without their own", tap[0] is True, tap)
        js("window.__actions = []; document.addEventListener('hass-action', (e) => window.__actions.push(e.detail.config))")
        js(f"{sr}.querySelector('.chip').click()")
        a = js("window.__actions")
        check("the sensor tap acts on that sensor's entity", a and a[0]["entity"] == "sensor.humidity" and a[0]["tap_action"]["action"] == "more-info", a)

        # 12c. heading_card and show_sensors.
        make({"name": "Hi", "heading_card": {"type": "custom:stub-weather"}})
        check("heading_card shows the card above the name", js(f"{sr}.querySelector('.above').children.length") == 1)
        make({"name": "Hi", "sensors": ["sensor.humidity"], "heading_card": {"type": "custom:stub-weather"}, "show_sensors": False})
        check("show_sensors off shows the card and hides the sensors", js(f"{sr}.querySelector('.above').children.length") == 1 and js(f"{sr}.querySelectorAll('.chip').length") == 0)
        make({"name": "Hi", "sensors": ["sensor.humidity"], "heading_card": {"type": "custom:stub-weather"}, "show_sensors": True})
        check("show_sensors on shows the sensors and hides the card", js(f"{sr}.querySelector('.above').children.length") == 0 and js(f"{sr}.querySelectorAll('.chip').length") == 1)
        check("a card and sensors can both be set; the sensors show by default", not rejects({"heading_card": {"type": "custom:stub-weather"}, "sensors": ["sensor.humidity"]}))
        make({"name": "Hi", "sensors": ["sensor.humidity"], "heading_card": {"type": "custom:stub-weather"}})
        check("both set and no show_sensors shows the sensors", js(f"{sr}.querySelectorAll('.chip').length") == 1 and js(f"{sr}.querySelector('.above').children.length") == 0)

        # 13. Editor: Main and Sensors tabs.
        js("""() => {
          customElements.define('ha-sortable', class extends HTMLElement {});
          const ed = document.createElement('area-summary-card-editor');
          ed.setConfig({ type: 'custom:area-summary-card', name: 'Hi', icon: 'mdi:home', status: [{ entity: 'sensor.humidity' }], heading_width: '50%', sensors: ['sensor.humidity', { entity: 'sensor.temp', label: 'T' }] });
          window.ed = ed;
          window.events = [];
          ed.addEventListener('config-changed', (e) => window.events.push(e.detail.config));
          document.body.appendChild(ed);
        }""")
        sh = "window.ed.shadowRoot"
        sl = sh + ".querySelector('.sensorlist').shadowRoot"
        tabs = js(f"[...{sh}.querySelectorAll('.tab')].filter(t => !t.hidden).map(t => t.textContent)")
        check("editor has Main, Sensors, Heading, Status and Occupancy tabs", tabs == ["Main", "Sensors", "Heading", "Status", "Occupancy"], tabs)
        check("Main shows first, Sensors hidden", js(f"!{sh}.querySelector('.main-pane').hidden && {sh}.querySelector('.sensors-pane').hidden"))
        schema = js(f"{sh}.querySelector('.mainform').schema.map(g => g.title || g.name)")
        check("Main: area, then Content, Features, Appearance, Interactions", schema == ["area", "Content", "Features", "Appearance", "Interactions"], schema)
        inner = js(f"{sh}.querySelector('.mainform').schema.map(g => g.schema ? g.schema.map(s => s.name) : [])")
        check("Main groups hold the right fields", inner == [[], ["name", "icon"], ["show_sensors"], ["align", "vertical_align", "name_size", "line_height", "show_icon", "height", "padding", "margin", "show_background", "background", "background_opacity"], ["tap_action", "disable_tap_actions"]], inner)
        check("groups start collapsed", js(f"{sh}.querySelector('.mainform').schema.every(g => !g.expanded)"))
        d = js(f"{sh}.querySelector('.mainform').data")
        check("Main shows defaults, the name and the old icon", d["align"] == "left" and d["name_size"] == "60px" and d["name"] == "Hi" and d["icon"] == "mdi:home", d)
        js(f"{sh}.querySelector('.mainform').dispatchEvent(new CustomEvent('value-changed', {{ detail: {{ value: {{ ...{sh}.querySelector('.mainform').data, align: 'center', name_size: '60px', name: 'Hello' }} }} }}))")
        ev = js("window.events[window.events.length - 1]")
        check("Main saves only changed values and keeps everything else", ev.get("align") == "center" and ev.get("name") == "Hello" and "name_size" not in ev and ev["status"] == [{"entity": "sensor.humidity"}] and ev["heading_width"] == "50%", ev)
        check("Main keeps the icon", ev.get("icon") == "mdi:home", ev)

        js(f"{sh}.querySelector('.tab.sensors').click()")
        check("the Sensors tab shows", js(f"{sh}.querySelector('.main-pane').hidden && !{sh}.querySelector('.sensors-pane').hidden"))
        ents = js(f"[...{sl}.querySelectorAll('.list .picker')].map(p => p.value)")
        check("each sensor is its own row with an entity picker", ents == ["sensor.humidity", "sensor.temp"], ents)
        sg = js(f"{sh}.querySelector('.sensorsform').schema.map(g => [g.title, g.schema.map(s => s.name)])")
        check("Sensors: Appearance and Interactions below the list", sg == [["Appearance", ["sensor_size", "sensor_width"]], ["Interactions", ["sensor_tap_action"]]], sg)

        # edit a sensor: its own editor with a back button
        js(f"{sl}.querySelectorAll('.list .edit')[1].click()")
        check("the pencil opens that sensor's own editor and hides the list", js(f"!{sl}.querySelector('.subview').hidden && {sl}.querySelector('.listview').hidden"))
        check("the sub editor has a title and a back button", js(f"{sl}.querySelector('.subtitle').textContent") == "Sensor editor" and js(f"!!{sl}.querySelector('.back')"))
        fd = js(f"{sl}.querySelector('.subform').data")
        check("the sub editor shows that sensor, entity first", fd.get("label") == "T" and fd.get("entity") == "sensor.temp", fd)
        names = js(f"{sl}.querySelector('.subform').schema.map(s => s.name || s.title)")
        check("sub editor fields", names == ["entity", "auto_icon", "icon", "label", "attribute", "prefix", "suffix", "template", "Interactions"], names)
        js(f"{sl}.querySelector('.subform').dispatchEvent(new CustomEvent('value-changed', {{ detail: {{ value: {{ entity: 'sensor.temp', label: 'Temp', suffix: ' F', auto_icon: true, tap_action: {{ action: 'more-info' }} }} }} }}))")
        ev = js("window.events[window.events.length - 1]")
        check("editing a sensor saves it under sensors and drops chips", "chips" not in ev and ev["sensors"][1] == {"entity": "sensor.temp", "label": "Temp", "suffix": " F", "icon": "auto", "tap_action": {"action": "more-info"}} and ev["sensors"][0] == "sensor.humidity", ev)
        names = js(f"{sl}.querySelector('.subform').schema.map(s => s.name || s.title)")
        check("the icon field goes away with the auto icon switch", "icon" not in names, names)
        js(f"{sl}.querySelector('.codetoggle').click()")
        check("the code toggle shows the sensor as YAML", js(f"!!{sl}.querySelector('.subbody .subyaml')") and js(f"!{sl}.querySelector('.subform')"))
        js(f"{sl}.querySelector('.subyaml').dispatchEvent(new CustomEvent('value-changed', {{ detail: {{ isValid: true, value: {{ entity: 'sensor.temp', label: 'Y' }} }} }}))")
        ev = js("window.events[window.events.length - 1]")
        check("YAML edits save the sensor", ev["sensors"][1] == {"entity": "sensor.temp", "label": "Y"}, ev)
        js(f"{sl}.querySelector('.codetoggle').click()")
        js(f"{sl}.querySelector('.back').click()")
        check("back returns to the list", js(f"{sl}.querySelector('.subview').hidden && !{sl}.querySelector('.listview').hidden"))
        js(f"{sl}.querySelectorAll('.list .edit')[1].click()")
        js(f"{sl}.querySelector('.subform').dispatchEvent(new CustomEvent('value-changed', {{ detail: {{ value: {{ entity: 'sensor.temp', label: 'Temp' }} }} }}))")
        js(f"{sl}.querySelector('.back').click()")
        # change an entity
        js(f"{sl}.querySelectorAll('.list .picker')[0].dispatchEvent(new CustomEvent('value-changed', {{ detail: {{ value: 'sensor.other' }} }}))")
        ev = js("window.events[window.events.length - 1]")
        check("changing a sensor's entity keeps its other settings", ev["sensors"][0] == "sensor.other" and ev["sensors"][1]["label"] == "Temp", ev)
        # add
        js(f"{sl}.querySelector('.add ha-entity-picker').dispatchEvent(new CustomEvent('value-changed', {{ detail: {{ value: 'sensor.new' }} }}))")
        ev = js("window.events[window.events.length - 1]")
        check("the bottom picker adds a sensor with the entity icon on", ev["sensors"][-1] == {"entity": "sensor.new", "icon": "auto"} and len(ev["sensors"]) == 3, ev)
        # move
        js(f"{sl}.querySelector('ha-sortable').dispatchEvent(new CustomEvent('item-moved', {{ detail: {{ oldIndex: 2, newIndex: 0 }} }}))")
        ev = js("window.events[window.events.length - 1]")
        check("dragging reorders the sensors", ev["sensors"][0] == {"entity": "sensor.new", "icon": "auto"} and ev["sensors"][1] == "sensor.other", ev)
        # remove
        js(f"{sl}.querySelectorAll('.list .remove')[0].click()")
        ev = js("window.events[window.events.length - 1]")
        check("the X removes a sensor", len(ev["sensors"]) == 2 and ev["sensors"][0] == "sensor.other", ev)
        # appearance / interactions
        js(f"{sh}.querySelector('.sensorsform').dispatchEvent(new CustomEvent('value-changed', {{ detail: {{ value: {{ sensor_size: '18px', sensor_tap_action: {{ action: 'more-info' }} }} }} }}))")
        ev = js("window.events[window.events.length - 1]")
        check("sensor size and tap action are saved", ev.get("sensor_size") == "18px" and ev.get("sensor_tap_action") == {"action": "more-info"} and len(ev["sensors"]) == 2, ev)
        # clearing everything
        js(f"{sl}.querySelectorAll('.list .remove')[0].click()")
        js(f"{sl}.querySelectorAll('.list .remove')[0].click()")
        ev = js("window.events[window.events.length - 1]")
        check("removing the last sensor removes the option", "sensors" not in ev and "chips" not in ev, ev)

        # Features: show_sensors swaps the Sensors tab for the Heading tab.
        js("""() => { const ed = document.createElement('area-summary-card-editor'); ed.setConfig({ type: 'custom:area-summary-card', name: 'Hi', sensors: ['sensor.humidity'] }); document.body.appendChild(ed); window.ed2 = ed; window.events2 = []; ed.addEventListener('config-changed', (e) => window.events2.push(e.detail.config)); }""")
        s2 = "window.ed2.shadowRoot"
        tabs = js(f"[...{s2}.querySelectorAll('.tab')].filter(t => !t.hidden).map(t => t.textContent)")
        check("all tabs always show", tabs == ["Main", "Sensors", "Heading", "Status", "Occupancy"], tabs)
        schema = js(f"{s2}.querySelector('.mainform').schema.map(g => g.title || g.name)")
        check("Main has a Features group after Content", schema == ["area", "Content", "Features", "Appearance", "Interactions"], schema)
        inner = js(f"{s2}.querySelector('.mainform').schema[2].schema.map(s => s.name)")
        check("Features holds show_sensors", inner == ["show_sensors"], inner)
        check("show_sensors defaults to on", js(f"{s2}.querySelector('.mainform').data.show_sensors") is True)
        js(f"{s2}.querySelector('.mainform').dispatchEvent(new CustomEvent('value-changed', {{ detail: {{ value: {{ ...{s2}.querySelector('.mainform').data, show_sensors: false }} }} }}))")
        ev = js("window.events2[window.events2.length - 1]")
        check("turning sensors off is saved and the sensors are kept", ev.get("show_sensors") is False and ev["sensors"] == ["sensor.humidity"], ev)
        tabs = js(f"[...{s2}.querySelectorAll('.tab')].filter(t => !t.hidden).map(t => t.textContent)")
        check("off keeps all tabs and marks the Sensors tab as not shown", tabs == ["Main", "Sensors", "Heading", "Status", "Occupancy"] and js(f"!{s2}.querySelector('.sensors-pane .notice.off').hidden && {s2}.querySelector('.heading-pane .notice.off').hidden"), tabs)
        js(f"{s2}.querySelector('.tab.heading').click()")
        check("with no card the Heading tab offers the card picker", js(f"!!{s2}.querySelector('.headbody hui-card-picker') || !!{s2}.querySelector('.headbody .subyaml')"))
        js("customElements.define('hui-card-element-editor', class extends HTMLElement { set value(v) { this._v = v; this.dataset.type = v.type; } toggleMode() { window.__headToggled = true; } emit(config) { this.dispatchEvent(new CustomEvent('config-changed', { detail: { config, guiModeAvailable: true } })); } }); customElements.define('hui-card-picker', class extends HTMLElement { pick(config) { this.dispatchEvent(new CustomEvent('config-changed', { detail: { config } })); } });")
        js("""() => { const ed = document.createElement('area-summary-card-editor'); ed.setConfig({ type: 'custom:area-summary-card', show_sensors: false }); document.body.appendChild(ed); window.ed3 = ed; window.events3 = []; ed.addEventListener('config-changed', (e) => window.events3.push(e.detail.config)); ed.shadowRoot.querySelector('.tab.heading').click(); }""")
        s3 = "window.ed3.shadowRoot"
        check("the card picker shows when no card is set", js(f"!!{s3}.querySelector('.headbody hui-card-picker')"))
        js(f"{s3}.querySelector('hui-card-picker').pick({{ type: 'weather-forecast', entity: 'weather.x' }})")
        ev = js("window.events3[window.events3.length - 1]")
        check("a picked card is saved as heading_card", ev.get("heading_card") == {"type": "weather-forecast", "entity": "weather.x"} and "above" not in ev and ev.get("show_sensors") is False, ev)
        check("then its own editor shows", js(f"{s3}.querySelector('.headbody hui-card-element-editor').dataset.type") == "weather-forecast")
        js(f"{s3}.querySelector('.headbody hui-card-element-editor').emit({{ type: 'weather-forecast', entity: 'weather.y' }})")
        ev = js("window.events3[window.events3.length - 1]")
        check("editing the card is saved", ev["heading_card"]["entity"] == "weather.y", ev)
        js(f"{s3}.querySelector('.headtoggle').click()")
        check("the code toggle reaches the card editor", js("window.__headToggled === true"))
        js(f"{s3}.querySelector('.headdelete').click()")
        ev = js("window.events3[window.events3.length - 1]")
        check("the delete button removes the card", "heading_card" not in ev, ev)
        check("the picker comes back", js(f"!!{s3}.querySelector('.headbody hui-card-picker')"))
        # an older config with only an 'above' card opens on the Heading tab set up and migrates on save
        js("""() => { const ed = document.createElement('area-summary-card-editor'); ed.setConfig({ type: 'custom:area-summary-card', heading_card: { type: 'weather-forecast' } }); document.body.appendChild(ed); window.ed4 = ed; window.events4 = []; ed.addEventListener('config-changed', (e) => window.events4.push(e.detail.config)); }""")
        s4 = "window.ed4.shadowRoot"
        check("an older card-only config marks the sensors as not shown", js(f"!{s4}.querySelector('.sensors-pane .notice.off').hidden"))
        check("and show_sensors reads as off", js(f"{s4}.querySelector('.mainform').data.show_sensors") is False)
        js(f"{s4}.querySelector('.tab.heading').click()")
        js(f"{s4}.querySelector('.headbody hui-card-element-editor').emit({{ type: 'weather-forecast', entity: 'weather.z' }})")
        ev = js("window.events4[window.events4.length - 1]")
        check("editing the card saves heading_card", ev["heading_card"]["entity"] == "weather.z", ev)
        js(f"{s4}.querySelector('.mainform').dispatchEvent(new CustomEvent('value-changed', {{ detail: {{ value: {{ ...{s4}.querySelector('.mainform').data, show_sensors: true }} }} }}))")
        ev = js("window.events4[window.events4.length - 1]")
        check("turning sensors on for a card-only config is written explicitly", ev.get("show_sensors") is True, ev)

        # The add picker can list only entities of the card's area.
        js("""() => {
          const ed = document.createElement('area-summary-card-editor');
          ed.hass = { entities: { 'sensor.a': { area_id: 'great_room' }, 'sensor.b': { device_id: 'd1' }, 'sensor.c': { device_id: 'd2', area_id: 'great_room' }, 'sensor.d': { area_id: 'kitchen' } },
                      devices: { d1: { area_id: 'great_room' }, d2: { area_id: 'kitchen' } } };
          ed.setConfig({ type: 'custom:area-summary-card', area: 'great_room' });
          document.body.appendChild(ed); window.ed7 = ed; window.ed8 = document.createElement('area-summary-card-editor');
          window.ed8.setConfig({ type: 'custom:area-summary-card', name: 'No area' }); document.body.appendChild(window.ed8);
        }""")
        s7 = "window.ed7.shadowRoot.querySelector('.sensorlist').shadowRoot"
        res = js(f"(() => {{ const f = {s7}.querySelector('.add ha-entity-picker').entityFilter; return f ? ['sensor.a', 'sensor.b', 'sensor.c', 'sensor.d', 'sensor.e'].map(id => f({{ entity_id: id }})) : null; }})()")
        check("the add picker lists only entities in the card's area (own area, else the device's)", res == [True, True, True, False, False], res)
        check("there is no switch for the filter", js(f"{s7}.querySelector('.onlyarea')") is None)
        s8 = "window.ed8.shadowRoot.querySelector('.sensorlist').shadowRoot"
        check("without an area there is no filter", js(f"{s8}.querySelector('.add ha-entity-picker').entityFilter") is None)

        # Status: the lines below the name, with the same row editor.
        js("""() => { const ed = document.createElement('area-summary-card-editor'); ed.setConfig({ type: 'custom:area-summary-card', status: ['sensor.humidity', { entity: 'sensor.nws_alerts', attribute: 'Alerts', for_each: '{Event}', empty: 'None' }] }); document.body.appendChild(ed); window.ed5 = ed; window.events5 = []; ed.addEventListener('config-changed', (e) => window.events5.push(e.detail.config)); }""")
        s5 = "window.ed5.shadowRoot"
        st = f"{s5}.querySelector('.statuslist').shadowRoot"
        js(f"{s5}.querySelector('.tab.status').click()")
        check("the Status tab shows its pane", js(f"!{s5}.querySelector('.status-pane').hidden"))
        check("the status lines show as status rows", js(f"[...{st}.querySelectorAll('.list .picker')].map(p => p.value)") == ["sensor.humidity", "sensor.nws_alerts"])
        check("the Status list is titled", js(f"{st}.querySelector('.title').textContent") == "Status lines")
        js(f"{st}.querySelectorAll('.list .edit')[1].click()")
        check("the status row editor is titled", js(f"{st}.querySelector('.subtitle').textContent") == "Status line editor")
        names = js(f"{st}.querySelector('.subform').schema.map(s => s.name || s.title)")
        check("status rows also offer for_each and empty", names == ["entity", "auto_icon", "icon", "label", "attribute", "prefix", "suffix", "template", "for_each", "empty", "Interactions"], names)
        fd = js(f"{st}.querySelector('.subform').data")
        check("the row editor shows its fields", fd.get("for_each") == "{Event}" and fd.get("empty") == "None" and fd.get("attribute") == "Alerts", fd)
        js(f"{st}.querySelector('.subform').dispatchEvent(new CustomEvent('value-changed', {{ detail: {{ value: {{ entity: 'sensor.nws_alerts', attribute: 'Alerts', for_each: '{{Event}}: {{Headline}}', empty: 'None' }} }} }}))")
        ev = js("window.events5[window.events5.length - 1]")
        check("editing a status line saves under status and drops below", "below" not in ev and ev["status"][1]["for_each"] == "{Event}: {Headline}" and ev["status"][0] == "sensor.humidity", ev)
        js(f"{st}.querySelector('.back').click()")
        js(f"{st}.querySelectorAll('.list .remove')[0].click()")
        js(f"{st}.querySelectorAll('.list .remove')[0].click()")
        ev = js("window.events5[window.events5.length - 1]")
        check("removing every status line removes the option", "status" not in ev and "below" not in ev, ev)

        # status and below on the card
        make({"name": "Hi", "status": [{"entity": "sensor.humidity"}]})
        check("status shows the lines", js(f"{sr}.querySelectorAll('.line').length") == 1)

        # The old names are gone and say so.
        for old, now in [("above", "heading_card"), ("chip_size", "sensor_size"), ("chips", "sensors"), ("below", "status"), ("name_icon", "icon"), ("above_width", "heading_width"), ("below_size", "status_size"), ("below_max_height", "status_max_height")]:
            msg = js("(k) => { try { document.createElement('area-summary-card').setConfig({ name: 'x', [k]: 'mdi:x' }); return ''; } catch (e) { return e.message; } }", old)
            check(f"'{old}' is reported as renamed to '{now}'", now in msg and old in msg, msg)

        # Widths: heading_width and sensor_width, and the editor places them.
        make({"name": "Hi", "sensors": ["sensor.humidity"], "sensor_width": 120})
        check("sensor_width limits the sensor row", js(f"{sr}.querySelector('.chips').getBoundingClientRect().width") <= 120.5)
        check("sensor_width must be a length", rejects({"sensor_width": {}}))
        js("""() => { const ed = document.createElement('area-summary-card-editor'); ed.setConfig({ type: 'custom:area-summary-card', status_size: '20px' }); document.body.appendChild(ed); window.ed6 = ed; window.events6 = []; ed.addEventListener('config-changed', (e) => window.events6.push(e.detail.config)); }""")
        s6 = "window.ed6.shadowRoot"
        hs = js(f"{s6}.querySelector('.headform').schema.map(g => [g.title, g.schema.map(s => s.name)])")
        check("the Heading tab has an Appearance group with heading_width", hs == [["Appearance", ["heading_width"]]], hs)
        ss = js(f"{s6}.querySelector('.statusform').schema.map(g => [g.title, g.schema.map(s => s.name)])")
        check("the Status tab ends with an Appearance group", ss == [["Appearance", ["status_size", "status_max_height"]]], ss)
        check("the Status appearance shows the saved size", js(f"{s6}.querySelector('.statusform').data.status_size") == "20px")
        js(f"{s6}.querySelector('.statusform').dispatchEvent(new CustomEvent('value-changed', {{ detail: {{ value: {{ status_size: '18px', status_max_height: '120' }} }} }}))")
        ev = js("window.events6[window.events6.length - 1]")
        check("the Status appearance saves only non-defaults", "status_size" not in ev and ev["status_max_height"] == "120", ev)
        js(f"{s6}.querySelector('.headform').dispatchEvent(new CustomEvent('value-changed', {{ detail: {{ value: {{ heading_width: '300' }} }} }}))")
        ev = js("window.events6[window.events6.length - 1]")
        check("heading_width is saved from the Heading tab", ev["heading_width"] == "300", ev)
        js(f"{s6}.querySelector('.sensorsform').dispatchEvent(new CustomEvent('value-changed', {{ detail: {{ value: {{ sensor_width: '50%' }} }} }}))")
        ev = js("window.events6[window.events6.length - 1]")
        check("sensor_width is saved from the Sensors tab", ev["sensor_width"] == "50%" and ev["heading_width"] == "300", ev)

        # Occupancy: a pulsing glow behind the name while a sensor is on.
        js("window.states['binary_sensor.k_occ'] = { state: 'off', attributes: {} }; window.states['binary_sensor.k_occ2'] = { state: 'off', attributes: {} };")
        make({"name": "Kitchen", "occupancy": {"entity": "binary_sensor.k_occ"}})
        glow = lambda expr: js(f"(() => {{ const g = {sr}.querySelector('.glow'); return {expr}; }})()")
        check("an unoccupied room shows no glow", glow("!g.classList.contains('on') && getComputedStyle(g).opacity") == "0" or glow("getComputedStyle(g).opacity") == "0")
        js("window.states['binary_sensor.k_occ'].state = 'on'; document.querySelector('area-summary-card').hass = makeHass()")
        check("an occupied room pulses", glow("g.classList.contains('on') && getComputedStyle(g).animationName") == "glow-pulse")
        check("the default pulse is 8 seconds", glow("getComputedStyle(g).animationDuration") == "8s", glow("getComputedStyle(g).animationDuration"))
        check("the glow sits behind the name", glow("+getComputedStyle(g).zIndex") == -1)
        check("the glow is clipped top and bottom only, so it fades out sideways", js("(() => { const cs = getComputedStyle(document.querySelector('area-summary-card')); return [cs.overflowX, cs.overflowY]; })()") == ["visible", "clip"])
        # the default color follows the theme's variables, most specific first
        def glow_rgb(vars_):
            js("(v) => { const r = document.documentElement.style; ['--state-binary_sensor-occupancy-on-color', '--state-binary_sensor-on-color', '--state-binary_sensor-active-color', '--area-summary-card-glow-color'].forEach(k => r.removeProperty(k)); Object.entries(v).forEach(([k, x]) => r.setProperty(k, x)); }", vars_)
            return glow("(() => { g.style.color = 'var(--glow-color)'; const c = getComputedStyle(g).color; g.style.color = ''; return c; })()")
        check("glow color: no theme variable gives amber", glow_rgb({}) == "rgb(255, 196, 90)", glow_rgb({}))
        check("glow color: the domain's active color", glow_rgb({"--state-binary_sensor-active-color": "rgb(4, 5, 6)"}) == "rgb(4, 5, 6)")
        check("glow color: the on color wins over active", glow_rgb({"--state-binary_sensor-active-color": "rgb(4, 5, 6)", "--state-binary_sensor-on-color": "rgb(7, 8, 9)"}) == "rgb(7, 8, 9)")
        check("glow color: the occupancy color wins over on and active", glow_rgb({"--state-binary_sensor-active-color": "rgb(4, 5, 6)", "--state-binary_sensor-on-color": "rgb(7, 8, 9)", "--state-binary_sensor-occupancy-on-color": "rgb(1, 2, 3)"}) == "rgb(1, 2, 3)")
        check("glow color: the card's own theme variable wins over all of them", glow_rgb({"--state-binary_sensor-occupancy-on-color": "rgb(1, 2, 3)", "--area-summary-card-glow-color": "rgb(11, 12, 13)"}) == "rgb(11, 12, 13)")
        glow_rgb({})
        gradient = glow("getComputedStyle(g).backgroundImage")
        check("the default glow is 30% with a medium edge", "radial-gradient" in gradient and "55%" in gradient.replace("55.0", "55"), gradient)
        make({"name": "Kitchen", "occupancy": {"entity": ["binary_sensor.k_occ", "binary_sensor.k_occ2"], "options": {"pulse": 4, "strength": 60, "edge": "crisp", "color": "rgb(10, 20, 30)"}}})
        check("any of several sensors starts the glow", glow("g.classList.contains('on')"))
        check("pulse is set from options", glow("getComputedStyle(g).animationDuration") == "4s")
        check("strength, edge and color are applied", glow("g.style.getPropertyValue('--glow-strength') == '60%' && g.style.getPropertyValue('--glow-solid') == '88%' && g.style.getPropertyValue('--glow-color') == 'rgb(10, 20, 30)'"))
        make({"name": "Kitchen", "occupancy": {"entity": "binary_sensor.k_occ", "options": {"size": 300, "style": "translate: 20px -10px; filter: saturate(2)"}}})
        check("size sets the glow's width", glow("Math.round(g.getBoundingClientRect().width) >= 240 && getComputedStyle(g).width") == "300px", glow("getComputedStyle(g).width"))
        check("style adds CSS, and translate composes with the pulse", glow("getComputedStyle(g).translate") == "20px -10px" and glow("getComputedStyle(g).filter") == "saturate(2)" and glow("getComputedStyle(g).animationName") == "glow-pulse")
        make({"name": "Kitchen", "occupancy": {"entity": "binary_sensor.k_occ", "options": {"style": {"translate": "5px 5px"}}}})
        check("style also takes a mapping", glow("getComputedStyle(g).translate") == "5px 5px")
        check("size must be a length", rejects({"occupancy": {"entity": "binary_sensor.x", "options": {"size": {}}}}))
        make({"name": "Kitchen", "occupancy": {"entity": "binary_sensor.k_occ", "options": {"size": 3000, "contain": True}}})
        contained = js(f"(() => {{ const cs = getComputedStyle({sr}.querySelector('.root')); return [cs.overflowX, cs.overflowY, document.querySelector('area-summary-card').classList.contains('has-glow')]; }})()")
        check("contain clips the glow to the card", contained == ["hidden", "hidden", False], contained)
        make({"name": "Kitchen", "occupancy": {"entity": "binary_sensor.k_occ", "options": {"size": 3000}}})
        free = js(f"(() => {{ const cs = getComputedStyle({sr}.querySelector('.root')); return [cs.overflowX, cs.overflowY]; }})()")
        check("without contain the glow is not clipped by the card", free == ["visible", "visible"], free)
        check("contain must be true or false", rejects({"occupancy": {"entity": "binary_sensor.x", "options": {"contain": "yes"}}}))
        make({"name": "Kitchen", "occupancy": {"entity": ["binary_sensor.k_occ", "binary_sensor.k_occ2"], "options": {"pulse": 4, "strength": 60, "edge": "crisp", "color": "rgb(10, 20, 30)"}}})
        js("window.states['binary_sensor.k_occ'].state = 'off'; document.querySelector('area-summary-card').hass = makeHass()")
        # A glow far bigger than the window must not make the page scroll.
        page_height = lambda: js("document.documentElement.scrollHeight")
        make({"name": "Kitchen", "occupancy": {"entity": "binary_sensor.k_occ", "options": {"size": 300}}})
        js("document.querySelector('area-summary-card').hass = makeHass()")
        page.wait_for_timeout(200)
        base = page_height()
        make({"name": "Kitchen", "occupancy": {"entity": "binary_sensor.k_occ", "options": {"size": 3000}}})
        js("document.querySelector('area-summary-card').hass = makeHass()")
        page.wait_for_timeout(200)
        check("a huge glow does not make the page taller", page_height() <= base, (page_height(), base))
        r = js(
            """() => {
              const card = document.querySelector('area-summary-card');
              const cs = getComputedStyle(card);
              const root = card.shadowRoot.querySelector('.root').getBoundingClientRect();
              const hostRect = card.getBoundingClientRect();
              const x = root.left + 10;
              const below = document.elementFromPoint(x, Math.min(window.innerHeight - 2, root.bottom + 20));
              return {
                padBottom: parseFloat(cs.paddingBottom),
                expected: Math.round(window.innerHeight - root.bottom),
                hostBottom: Math.round(hostRect.bottom),
                inner: window.innerHeight,
                rootH: Math.round(root.height),
                below: below ? below.localName : null,
              };
            }"""
        )
        check("the clip reaches the bottom of the window, not just the card's edge", abs(r["padBottom"] - max(0, r["expected"])) <= 1 and abs(r["hostBottom"] - r["inner"]) <= 1, r)
        check("the padded clip area does not block taps on what is below the card", r["below"] != "area-summary-card", r)
        # A plain block parent (the dashboard editor's wrapper) must not be pushed around by the card's negative margins.
        r = js(
            """async () => {
              const card = document.querySelector('area-summary-card');
              const before = document.createElement('div');
              before.style.cssText = 'height: 20px';
              const wrap = document.createElement('div');
              card.parentNode.insertBefore(before, card);
              card.parentNode.insertBefore(wrap, card);
              wrap.appendChild(card);
              await new Promise((r) => setTimeout(r, 700));
              const w = wrap.getBoundingClientRect(), b = before.getBoundingClientRect();
              const root = card.shadowRoot.querySelector('.root').getBoundingClientRect();
              const out = { wrapTop: Math.round(w.top), beforeBottom: Math.round(b.bottom), wrapH: Math.round(w.height), rootH: Math.round(root.height), rootTop: Math.round(root.top) };
              wrap.parentNode.insertBefore(card, wrap);
              wrap.remove();
              before.remove();
              return out;
            }"""
        )
        check("a block parent is not shifted by the card's glow margins", r["wrapTop"] == r["beforeBottom"] and r["rootTop"] >= r["wrapTop"] and abs(r["wrapH"] - r["rootH"]) <= 2, r)
        # The dashboard editor turns pointer events off above a card so a click selects it: the card must follow.
        r = js(
            """async () => {
              const card = document.querySelector('area-summary-card');
              const holder = document.createElement('div');
              card.parentNode.insertBefore(holder, card);
              holder.appendChild(card);
              const probe = () => { const b = card.shadowRoot.querySelector('.root').getBoundingClientRect(); const e = document.elementFromPoint(b.left + 20, b.top + 20); return e ? e.localName : null; };
              const wait = (ms) => new Promise((r) => setTimeout(r, ms));
              await wait(700);
              const normal = probe();
              holder.style.pointerEvents = 'none';
              await wait(700);
              const editing = probe();
              holder.style.pointerEvents = '';
              await wait(700);
              const back = probe();
              holder.parentNode.insertBefore(card, holder);
              holder.remove();
              return { normal, editing, back };
            }"""
        )
        check("normally the card takes taps", r["normal"] == "area-summary-card", r)
        check("when what it sits in has pointer events off, the card lets the click through", r["editing"] != "area-summary-card", r)
        check("and takes taps again afterwards", r["back"] == "area-summary-card", r)
        # The same when the card sits straight in a shadow root, as it does inside hui-card.
        r = js(
            """async () => {
              const card = document.querySelector('area-summary-card');
              const wrap = document.createElement('div');
              card.parentNode.insertBefore(wrap, card);
              const sr = wrap.attachShadow({ mode: 'open' });
              sr.appendChild(card);
              const probe = () => { const b = card.shadowRoot.querySelector('.root').getBoundingClientRect(); const e = sr.elementFromPoint(b.left + 20, b.top + 20); return e ? e.localName : null; };
              const wait = (ms) => new Promise((r) => setTimeout(r, ms));
              await wait(700);
              const normal = probe();
              wrap.style.pointerEvents = 'none';
              await wait(700);
              const editing = probe();
              wrap.parentNode.insertBefore(card, wrap);
              wrap.remove();
              return { normal, editing: editing };
            }"""
        )
        check("in a shadow root: normally the card takes taps", r["normal"] == "area-summary-card", r)
        check("in a shadow root: with pointer events off above it, the click goes through", r["editing"] != "area-summary-card", r)
        # The clip must not depend on how far the page is scrolled (Safari scrolled without end otherwise).
        make({"name": "Kitchen", "occupancy": {"entity": "binary_sensor.k_occ", "options": {"size": 3000}}})
        js("document.querySelector('area-summary-card').hass = makeHass()")
        page.wait_for_timeout(200)
        pad = lambda: js("parseFloat(getComputedStyle(document.querySelector('area-summary-card')).paddingBottom)")
        before = pad()
        js("window.scrollTo(0, 60)")
        page.wait_for_timeout(300)
        after = pad()
        js("window.scrollTo(0, 0)")
        check("scrolling the page does not change the clip", before == after, (before, after))
        r = js(
            """async () => {
              const wrap = document.createElement('div');
              wrap.style.cssText = 'height:300px;overflow-y:auto;position:relative;margin:20px;width:600px';
              const card = document.createElement('area-summary-card');
              card.setConfig({ type: 'custom:area-summary-card', name: 'Kitchen', occupancy: { entity: 'binary_sensor.k_occ', options: { size: 3000 } } });
              const tall = document.createElement('div');
              tall.style.height = '900px';
              wrap.append(card, tall);
              document.body.prepend(wrap);
              card.hass = makeHass();
              await new Promise((r) => setTimeout(r, 300));
              const p0 = parseFloat(getComputedStyle(card).paddingBottom);
              const sh0 = wrap.scrollHeight;
              wrap.scrollTop = 120;
              await new Promise((r) => setTimeout(r, 300));
              const out = { p0, p1: parseFloat(getComputedStyle(card).paddingBottom), sh0, sh1: wrap.scrollHeight };
              wrap.remove();
              return out;
            }"""
        )
        check("inside a scrolling container the clip does not follow the scroll either", r["p0"] == r["p1"] and r["sh0"] == r["sh1"], r)
        check("the glow stops when every sensor is off", glow("!g.classList.contains('on')"))
        make({"name": "Kitchen"})
        check("no occupancy means no glow element", js(f"{sr}.querySelector('.glow').hidden") is True)
        check("occupancy with no entity does nothing", not rejects({"occupancy": {"options": {"pulse": 3}}}))
        check("occupancy must be a mapping", rejects({"occupancy": "binary_sensor.x"}))
        check("an unknown option is rejected", rejects({"occupancy": {"entity": "binary_sensor.x", "options": {"speed": 3}}}))
        check("edge must be soft, medium or crisp", rejects({"occupancy": {"entity": "binary_sensor.x", "options": {"edge": "hard"}}}))
        check("strength is 0 to 100", rejects({"occupancy": {"entity": "binary_sensor.x", "options": {"strength": 130}}}))
        check("pulse must be above 0", rejects({"occupancy": {"entity": "binary_sensor.x", "options": {"pulse": 0}}}))
        js("""() => { const ed = document.createElement('area-summary-card-editor'); ed.setConfig({ type: 'custom:area-summary-card', occupancy: { entity: 'binary_sensor.k_occ', options: { pulse: 4 } } }); document.body.appendChild(ed); window.ed9 = ed; window.events9 = []; ed.addEventListener('config-changed', (e) => window.events9.push(e.detail.config)); }""")
        s9 = "window.ed9.shadowRoot"
        od = js(f"{s9}.querySelector('.occform').data")
        check("the Occupancy form shows the saved values and defaults", od == {"glow_color": DEFAULT_COLOR, "glow_strength": 30, "glow_pulse": 4, "glow_edge": "medium", "glow_size": "", "glow_style": "", "glow_contain": False}, od)
        check("the default color is the theme's occupancy color, then on, then active", DEFAULT_COLOR.index("occupancy-on") < DEFAULT_COLOR.index("binary_sensor-on-color") < DEFAULT_COLOR.index("binary_sensor-active-color"))
        os_ = js(f"{s9}.querySelector('.occform').schema.map(g => g.title || g.name)")
        check("the Occupancy form is just the Appearance group", os_ == ["Appearance"], os_)
        check("the sensors are a titled list", js(f"{s9}.querySelector('.occlist')._lines") == ["binary_sensor.k_occ"] and js(f"{s9}.querySelector('.occlist').shadowRoot.querySelector('.title').textContent") == "Occupancy sensors")
        js(f"{s9}.querySelector('.tab.occupancy').click()")
        check("the Occupancy tab opens its pane", js(f"!{s9}.querySelector('.occupancy-pane').hidden && {s9}.querySelector('.main-pane').hidden"))
        ol = f"{s9}.querySelector('.occlist').shadowRoot"
        check("an occupancy row has no edit button", js(f"!!{ol}.querySelector('.row .remove') && !{ol}.querySelector('.row .edit')"))
        ap = f"{ol}.querySelector('.add ha-entity-picker')"
        check("the add picker lists only binary sensors of device class occupancy", js(f"{ap}.includeDomains") == ["binary_sensor"] and js(f"{ap}.includeDeviceClasses") == ["occupancy"])
        js(f"{ap}.dispatchEvent(new CustomEvent('value-changed', {{ detail: {{ value: 'binary_sensor.k_occ2' }} }}))")
        ev = js("window.events9[window.events9.length - 1]")
        check("adding a second sensor makes a list and keeps the options", ev["occupancy"] == {"entity": ["binary_sensor.k_occ", "binary_sensor.k_occ2"], "options": {"pulse": 4}}, ev)
        js(f"{ol}.querySelectorAll('.row .remove')[1].click()")
        ev = js("window.events9[window.events9.length - 1]")
        check("removing back to one sensor makes it a single entity", ev["occupancy"] == {"entity": "binary_sensor.k_occ", "options": {"pulse": 4}}, ev)
        js(f"{s9}.querySelector('.occform').dispatchEvent(new CustomEvent('value-changed', {{ detail: {{ value: {{ glow_color: 'green', glow_strength: 30, glow_pulse: 8, glow_edge: 'crisp', glow_size: '', glow_style: '' }} }} }}))")
        ev = js("window.events9[window.events9.length - 1]")
        check("the form saves only non-default options and keeps the sensor", ev["occupancy"] == {"entity": "binary_sensor.k_occ", "options": {"color": "green", "edge": "crisp"}}, ev)
        # Typing: an emptied field stays empty instead of snapping back to its default.
        js(f"{s9}.querySelector('.occform').dispatchEvent(new CustomEvent('value-changed', {{ detail: {{ value: {{ glow_color: '', glow_strength: 30, glow_pulse: 8, glow_edge: 'crisp', glow_size: '', glow_style: '' }} }} }}))")
        check("an emptied field is not refilled with its default while typing", js(f"{s9}.querySelector('.occform').data.glow_color") == "")
        ev = js("window.events9[window.events9.length - 1]")
        check("and the empty option is dropped from the config", ev["occupancy"] == {"entity": "binary_sensor.k_occ", "options": {"edge": "crisp"}}, ev)
        js(f"{ol}.querySelectorAll('.row .remove')[0].click()")
        js(f"{s9}.querySelector('.occform').dispatchEvent(new CustomEvent('value-changed', {{ detail: {{ value: {{ glow_color: '', glow_strength: 30, glow_pulse: 8, glow_edge: 'medium', glow_size: '', glow_style: '' }} }} }}))")
        ev = js("window.events9[window.events9.length - 1]")
        check("clearing everything removes occupancy", "occupancy" not in ev, ev)
        # The same for another form: clearing the Main tab's name does not refill it.
        js(f"{s9}.querySelector('.mainform').dispatchEvent(new CustomEvent('value-changed', {{ detail: {{ value: {{ name: 'ab', align: 'left', vertical_align: 'top', name_size: '', line_height: '1.1' }} }} }}))")
        check("an emptied Main field stays empty while typing", js(f"{s9}.querySelector('.mainform').data.name_size") == "")

        # Home Assistant asks for labels and helpers of every schema entry, including nameless expandable groups.
        res = js("""() => { const ed = window.ed9; const out = []; for (const f of ed.shadowRoot.querySelectorAll('ha-form')) { const walk = (list) => { for (const s of list) { out.push(typeof f.computeLabel(s)); out.push(typeof f.computeHelper(s)); if (s.schema) walk(s.schema); } }; walk(f.schema); } return out.length; }""")
        check("labels and helpers work for every schema entry, groups included", res > 20, res)
        check("a glow helper shows its default and the empty ones do not", js("window.ed9.shadowRoot.querySelector('.occform').computeHelper({ name: 'glow_pulse' })").endswith("(Default: 8)") and "Default" not in js("window.ed9.shadowRoot.querySelector('.occform').computeHelper({ name: 'glow_size' })"))


        # Dashboard area_templates: the entry for the card's area is the base, the card's own config wins.
        tmpl = {
            "kitchen": {
                "navigation_path": "kitchen",
                "vertical_align": "name",
                "sensors": [{"entity": "sensor.humidity"}, {"entity": "sensor.alarm"}],
                "status": [{"entity": "binary_sensor.problem", "attribute": "status"}],
                "occupancy": {"entity": "binary_sensor.problem", "options": {"strength": 70}},
            },
            "garage": {"navigation_path": "garage", "sensors": [{"entity": "sensor.humidity"}]},
        }
        js("(t) => { window.areaTemplates = t; }", tmpl)
        chip_values = lambda: js(f"[...{sr}.querySelectorAll('.chip')].map(c => c.querySelector('.value').textContent)")
        hum = js("window.states['sensor.humidity'].state") + " %"
        status_text = "fmt:All systems normal."
        line_values = lambda: js(f"[...{sr}.querySelectorAll('.line')].map(l => l.querySelector('.value').textContent)")
        make({"area": "kitchen"})
        check("a card with only an area asks for the dashboard config once", js("window.wsCalls.length") == 1 and js("window.wsCalls[0].type") == "lovelace/config", js("window.wsCalls"))
        check("the template gives the sensors", chip_values() == [hum, "disarmed"], chip_values())
        check("the template gives the status", line_values() == [status_text], line_values())
        check("the template gives the occupancy glow", js(f"{sr}.querySelector('.glow').hidden") is False)
        check("the template gives vertical_align", js("document.querySelector('area-summary-card')._config.vertical_align") == "name")
        check("a key of another card in the entry is ignored without an error", "Area summary card:" not in js(f"{sr}.textContent"))
        make({"area": "kitchen", "status": [{"entity": "sensor.alarm"}]})
        check("the card's list replaces the template's list", line_values() == ["disarmed"], line_values())
        check("what the card does not set still comes from the template", chip_values() == [hum, "disarmed"], chip_values())
        make({"area": "kitchen", "occupancy": {"options": {"strength": 20}}})
        check("objects merge key by key", js("document.querySelector('area-summary-card')._config.glow.strength") == 20 and js("document.querySelector('area-summary-card')._config.glow.entities")[0] == "binary_sensor.problem")
        make({"area": "kitchen", "status": None})
        check("null removes what the template gives", line_values() == [], line_values())
        make({"area": "kitchen", "vertical_align": None})
        check("null on a scalar gives back the card's own default", js("document.querySelector('area-summary-card')._config.vertical_align") == "top", js("document.querySelector('area-summary-card')._config.vertical_align"))
        make({"area": "kitchen", "name": None})
        check("null on a key the template does not have changes nothing", js("document.querySelector('area-summary-card')._config.name") is None)
        js("(t) => { window.areaTemplates = t; }", {**tmpl, "pantry": {"name": "Pantry"}})
        make({"area": "pantry"})
        check("a template can give a plain option such as the name", text(".name") == "Pantry", text(".name"))
        make({"area": "pantry", "name": None})
        check("null removes a plain option the template gives", js("'name' in document.querySelector('area-summary-card')._config") is False)
        js("(t) => { window.areaTemplates = t; }", tmpl)
        make({"area": "garage"})
        check("another area uses its own entry", chip_values() == [hum] and line_values() == [], (chip_values(), line_values()))
        make({"area": "great_room"})
        check("an area without an entry works as before", js(f"{sr}.querySelector('.name').textContent") == "Great Room" and chip_values() == [])
        make({"name": "Hi"})
        check("a card without an area does not ask for the dashboard config", js("window.wsCalls.length") == 0)
        js("(t) => { window.areaTemplates = t; }", {"kitchen": "not a mapping"})
        make({"area": "kitchen"})
        check("an entry that is not a mapping is ignored", chip_values() == [])
        js("(t) => { window.areaTemplates = t; }", tmpl)

        # The first render happens before the dashboard answers; the card renders again when the entry differs.
        js("() => { window.wsHandler = () => new Promise((r) => { window.wsAnswer = () => r({ area_templates: window.areaTemplates }); }); }")
        make({"area": "kitchen"})
        check("before the dashboard answers the card shows what it has", chip_values() == [], chip_values())
        js("() => window.wsAnswer()")
        page.wait_for_timeout(60)
        check("when it answers the card renders the template", chip_values() == [hum, "disarmed"], chip_values())
        js("() => { window.wsHandler = () => Promise.reject(new Error('no access')); }")
        make({"area": "kitchen", "sensors": [{"entity": "sensor.alarm"}]})
        check("without access to the dashboard config the card works with its own config", chip_values() == ["disarmed"], chip_values())
        js("() => { window.wsHandler = null; }")

        # A card made after the entries were read uses them in its first render.
        make({"area": "kitchen"})
        js("""() => { const c = document.createElement("area-summary-card"); c.setConfig({ type: "custom:area-summary-card", area: "garage" }); window.lateCard = c; document.getElementById("host").appendChild(c); }""")
        late = js("[...window.lateCard.shadowRoot.querySelectorAll('.chip')].map(c => c.querySelector('.value').textContent)")
        check("a card made later renders with the known template at once", len(late) == 1, late)
        js("() => { window.lateCard.hass = makeHass(); }")
        page.wait_for_timeout(60)
        late = js("[...window.lateCard.shadowRoot.querySelectorAll('.chip')].map(c => c.querySelector('.value').textContent)")
        check("and gets the entry for its own area after it loads", late == [hum], late)
        # The next setConfig on the same card (the editor does this on every change) asks again and keeps the base.
        js("() => window.lateCard.setConfig({ type: 'custom:area-summary-card', area: 'kitchen' })")
        late = js("[...window.lateCard.shadowRoot.querySelectorAll('.chip')].map(c => c.querySelector('.value').textContent)")
        check("changing the area switches to that area's entry", late == [hum, "disarmed"], late)
        # An error inside a template is shown by the card instead of throwing.
        js("(t) => { window.areaTemplates = t; }", {"kitchen": {"vertical_align": "sideways"}})
        make({"area": "kitchen"})
        err = js(f"{sr}.textContent")
        check("a bad value from a template is shown as an error", "vertical_align" in err, err)
        js("(t) => { window.areaTemplates = t; }", tmpl)


        # Height, background and its opacity.
        root_h = lambda: js(f"{sr}.querySelector('.root').getBoundingClientRect().height")
        bg = lambda expr: js(f"(() => {{ const b = {sr}.querySelector('.bg'); return {expr}; }})()")
        make({"name": "Hi", "height": 200})
        check("height sets the card height in pixels", abs(root_h() - 200) < 1, root_h())
        make({"name": "Hi", "height": "12em"})
        check("height takes a CSS length", abs(root_h() - 12 * 16) < 2, root_h())
        make({"name": "Hi"})
        check("without height the card is as tall as its content", root_h() < 150, root_h())
        make({"name": "Hi", "height": 200, "occupancy": {"entity": "binary_sensor.problem"}})
        check("height is the card's height also with a glow", abs(root_h() - 200) < 1, root_h())
        check("an invalid height is rejected", rejects({"name": "Hi", "height": True}))
        make({"area": "lounge"})
        check("no background by default", bg("b.hidden") is True)
        make({"area": "lounge", "background": "/local/x.jpg"})
        check("a background is not shown without show_background", bg("b.hidden") is True)
        make({"area": "lounge", "show_background": True})
        check("show_background uses the area's picture", bg("b.hidden") is False and "/local/lounge.jpg" in bg("b.style.backgroundImage"), bg("b.style.backgroundImage"))
        make({"area": "lounge", "show_background": True, "background": "/local/x.jpg"})
        check("a background wins over the area's picture", "/local/x.jpg" in bg("b.style.backgroundImage") and "lounge" not in bg("b.style.backgroundImage"), bg("b.style.backgroundImage"))
        make({"area": "lounge", "show_background": True, "background": "linear-gradient(red, blue)"})
        check("anything else is a CSS background", "linear-gradient" in bg("b.style.background") and bg("b.hidden") is False, bg("b.style.background"))
        make({"area": "great_room", "show_background": True})
        check("show_background with no picture and no background shows nothing", bg("b.hidden") is True)
        make({"name": "Hi", "show_background": True, "background": "http://127.0.0.1/a b.jpg"})
        check("a URL is quoted into url()", bg("b.style.backgroundImage").startswith('url("http://127.0.0.1/a'), bg("b.style.backgroundImage"))
        make({"area": "lounge", "show_background": True})
        check("the background is full opacity by default", bg("getComputedStyle(b).opacity") == "1", bg("getComputedStyle(b).opacity"))
        make({"area": "lounge", "show_background": True, "background_opacity": 40})
        check("background_opacity dims only the background", bg("getComputedStyle(b).opacity") == "0.4" and js(f"getComputedStyle({sr}.querySelector('.name')).opacity") == "1", bg("getComputedStyle(b).opacity"))
        check("background_opacity above 100 is rejected", rejects({"name": "Hi", "background_opacity": 150}))
        check("background_opacity below 0 is rejected", rejects({"name": "Hi", "background_opacity": -1}))
        check("a background that is not text is rejected", rejects({"name": "Hi", "background": 5}))
        make({"area": "lounge", "show_background": True, "name": "Lounge"})
        check("the background is behind the content", bg("getComputedStyle(b).zIndex") == "-1" and js(f"getComputedStyle({sr}.querySelector('.root')).isolation") == "isolate")
        check("the background does not take clicks", bg("getComputedStyle(b).pointerEvents") == "none")
        # The area's picture can arrive after the first render.
        js("""() => { window.areas.late = { area_id: "late", name: "Late" }; }""")
        make({"area": "late", "show_background": True})
        check("no picture yet, no background", bg("b.hidden") is True)
        js("""() => { window.areas.late.picture = "/local/late.jpg"; document.querySelector("area-summary-card").hass = makeHass(); }""")
        check("a picture that arrives later is used", bg("b.hidden") is False and "/local/late.jpg" in bg("b.style.backgroundImage"), bg("b.style.backgroundImage"))
        # Templates can give the new options too.
        js("(t) => { window.areaTemplates = t; }", {"lounge": {"show_background": True, "background_opacity": 60, "height": 120, "show_icon": True}})
        make({"area": "lounge"})
        check("an area template can give the appearance options", bg("b.hidden") is False and bg("getComputedStyle(b).opacity") == "0.6" and abs(root_h() - 120) < 1 and js(f"{sr}.querySelector('.nameicon').hidden") is False)
        make({"area": "lounge", "show_background": False, "height": None, "show_icon": None})
        check("the card turns them off again (null gives the default back)", bg("b.hidden") is True and root_h() < 150 and js(f"{sr}.querySelector('.nameicon').hidden") is True, root_h())
        js("(t) => { window.areaTemplates = t; }", tmpl)

        # Editor: the new options are in Appearance and defaults are not written.
        js("""() => { const ed = document.createElement('area-summary-card-editor'); ed.setConfig({ type: 'custom:area-summary-card', area: 'lounge' }); document.body.appendChild(ed); window.ed10 = ed; window.events10 = []; ed.addEventListener('config-changed', (e) => window.events10.push(e.detail.config)); }""")
        s10 = "window.ed10.shadowRoot"
        app = js(f"{s10}.querySelector('.mainform').schema.find(g => g.title === 'Appearance').schema.map(s => s.name)")
        check("Appearance holds the new options after the old ones", app[-7:] == ["show_icon", "height", "padding", "margin", "show_background", "background", "background_opacity"], app)
        d = js(f"{s10}.querySelector('.mainform').data")
        check("the editor shows the defaults", d["show_icon"] is False and d["show_background"] is False and d["background_opacity"] == 100, d)
        js(f"{s10}.querySelector('.mainform').dispatchEvent(new CustomEvent('value-changed', {{ detail: {{ value: {{ ...{s10}.querySelector('.mainform').data, show_icon: false, show_background: true, background_opacity: 100 }} }} }}))")
        ev = js("window.events10[window.events10.length - 1]")
        check("the editor writes show_background and leaves default values out", ev.get("show_background") is True and "show_icon" not in ev and "background_opacity" not in ev, ev)
        js(f"{s10}.querySelector('.mainform').dispatchEvent(new CustomEvent('value-changed', {{ detail: {{ value: {{ ...{s10}.querySelector('.mainform').data, background_opacity: 55, height: '300', background: '/local/k.jpg' }} }} }}))")
        ev = js("window.events10[window.events10.length - 1]")
        check("the editor writes opacity, height and background", ev.get("background_opacity") == 55 and ev.get("height") == "300" and ev.get("background") == "/local/k.jpg", ev)
        lab = js(f"(() => {{ const f = {s10}.querySelector('.mainform'); return ['show_icon','height','show_background','background','background_opacity'].map(n => [f.computeLabel({{name: n}}), f.computeHelper({{name: n}})]); }})()")
        check("the new options have labels and helpers", all(l and h and l != n for (l, h), n in zip(lab, ['show_icon','height','show_background','background','background_opacity'])), lab)
        stubs = page.evaluate("""(() => {
          const S = (dc) => ({ state: '5', attributes: { device_class: dc } });
          const G = customElements.get('area-summary-card').getStubConfig;
          const areas = { kitchen: { area_id: 'kitchen' }, den: { area_id: 'den' } };
          const areasPic = { kitchen: { area_id: 'kitchen' }, den: { area_id: 'den', picture: '/api/image/serve/x/512x512' } };
          const states = {
            'sensor.k_temp': S('temperature'), 'sensor.k_hum': S('humidity'), 'sensor.k_lux': S('illuminance'), 'sensor.k_temp2': S('temperature'),
            'sensor.d_temp': S('temperature'), 'sensor.d_dev': S('humidity'), 'sensor.nope': S('temperature'), 'sensor.pw': S('power'), 'sensor.noarea': S('temperature'),
            'light.k': S(undefined), 'binary_sensor.k_occ2': S('occupancy'), 'binary_sensor.k_occ': S('occupancy'), 'binary_sensor.k_door': S('door'), 'binary_sensor.d_occ': S('occupancy'),
          };
          const entities = {
            'sensor.k_temp': { area_id: 'kitchen' }, 'sensor.k_hum': { area_id: 'kitchen' }, 'sensor.k_lux': { device_id: 'dk' }, 'sensor.k_temp2': { area_id: 'kitchen' },
            'sensor.d_temp': { area_id: 'den' }, 'sensor.d_dev': { device_id: 'dd' }, 'sensor.nope': { area_id: 'gone' }, 'sensor.pw': { area_id: 'kitchen' },
            'binary_sensor.k_occ2': { area_id: 'kitchen' }, 'binary_sensor.k_occ': { device_id: 'dk' }, 'binary_sensor.k_door': { area_id: 'kitchen' }, 'binary_sensor.d_occ': { area_id: 'den' },
          };
          const devices = { dk: { area_id: 'kitchen' }, dd: { area_id: 'den' } };
          return {
            best: G({ areas, states, entities, devices }),
            withPicture: G({ areas: areasPic, states, entities, devices }),
            none: G({ areas: {}, states, entities, devices }),
            nohass: G(),
            viaDevice: G({ areas, states: { 'sensor.x': S('humidity') }, entities: { 'sensor.x': { device_id: 'dd' } }, devices }),
            tie: G({ areas, states: { 'sensor.a': S('temperature'), 'sensor.b': S('temperature') }, entities: { 'sensor.a': { area_id: 'kitchen' }, 'sensor.b': { area_id: 'den' } }, devices: {} }),
          };
        })()""")
        plain = {"type": "custom:area-summary-card", "name": "Welcome"}
        check("the sample uses the area with the most sensors, three of them, temperature first", stubs["best"] == {"type": "custom:area-summary-card", "area": "kitchen", "sensors": [{"entity": "sensor.k_temp", "icon": "auto"}, {"entity": "sensor.k_temp2", "icon": "auto"}, {"entity": "sensor.k_hum", "icon": "auto"}], "occupancy": {"entity": "binary_sensor.k_occ"}}, stubs["best"])
        check("the area's picture is the background, and an area with a picture is preferred", stubs["withPicture"].get("area") == "den" and stubs["withPicture"].get("show_background") is True and stubs["withPicture"].get("occupancy") == {"entity": "binary_sensor.d_occ"} and "show_background" not in stubs["best"], stubs["withPicture"])
        check("only an occupancy sensor of the area is used, no other binary sensor", "k_door" not in str(stubs["best"]), stubs["best"])
        check("the sample falls back to a plain headline without areas or hass", stubs["none"] == plain and stubs["nohass"] == plain, stubs)
        check("an entity is in the area of its device when it has none of its own", stubs["viaDevice"].get("area") == "den", stubs["viaDevice"])
        check("a tie picks the first area by id", stubs["tie"]["area"] == "den", stubs["tie"])
        reg = page.evaluate("(() => { const c = window.customCards.find(c => c.type === 'area-summary-card'); return [!!c, c && c.preview, customElements.get('area-summary-card').getStubConfig()]; })()")
        check("the card is in the picker with a live preview and a sample that renders", reg[0] is True and reg[1] is True and reg[2]["type"] == "custom:area-summary-card", reg)

        browser.close()
    server.shutdown()
    print()
    if failures:
        print(f"{len(failures)} failed: " + ", ".join(failures))
        raise SystemExit(1)
    print("all passed")


if __name__ == "__main__":
    run()
