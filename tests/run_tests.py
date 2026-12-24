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
            "below": [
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
        make({"below": [{"entity": "sensor.nope"}, {"entity": "sensor.humidity", "attribute": "nothing"}, {"template": "{{ 'x' }}"}]})
        lines = js(f"[...{sr}.querySelectorAll('.line')].map(l => [l.querySelector('.value').textContent, l.hidden])")
        check("a missing entity is named", lines[0][0] == "sensor.nope not found", lines)
        check("a missing attribute hides the line", lines[1] == ["", True], lines)
        js("window.push(0, 'Humidity is good at 50%')")
        lines = js(f"[...{sr}.querySelectorAll('.line')].map(l => l.querySelector('.value').textContent)")
        check("a template line shows its result", lines[2] == "Humidity is good at 50%", lines)
        check("each template line subscribes separately", js("window.subs.length") == 1, js("window.subs.length"))
        make({"below": [{"template": "{{ x }}"}]})
        js("window.push(0, '\\n A\\nB \\n')")
        check("a template line trims its edges", js(f"{sr}.querySelector('.value').textContent") == "A\nB", js(f"{sr}.querySelector('.value').textContent"))
        check("new lines in a line stay as line breaks", js(f"getComputedStyle({sr}.querySelector('.value')).whiteSpace") == "pre-line")

        # 6b. Name icon.
        make({"name": "Alerts", "name_icon": "mdi:alert"})
        check("name icon shows", js(f"{sr}.querySelector('.nameicon').getAttribute('icon')") == "mdi:alert" and js(f"{sr}.querySelector('.nameicon').hidden") is False)
        make({"name": "Alerts"})
        check("no name icon is hidden", js(f"{sr}.querySelector('.nameicon').hidden") is True)
        make({"name": "", "name_icon": "mdi:alert"})
        check("icon hides with an empty name", js(f"{sr}.querySelector('.namerow').hidden") is True)
        make({"area": "great_room", "name_icon": "area"})
        check("area icon is hidden when the area has none", js(f"{sr}.querySelector('.nameicon').hidden") is True)

        # 6c. for_each rows.
        js("""(() => { window.states['sensor.alerts'] = { state: '2', attributes: { Alerts: [{ Event: 'Flood', Headline: 'Watch' }, { Event: 'Wind', Headline: 'Advisory' }] } }; })()""")
        make({"below": [{"entity": "sensor.alerts", "attribute": "Alerts", "for_each": "{Event}: {Headline}", "icon": "mdi:alert", "empty": "None"}, {"entity": "sensor.humidity"}]})
        rows = js(f"[...{sr}.querySelectorAll('.line')].map(l => [l.querySelector('.value').textContent, !!l.querySelector('.icon')])")
        check("for_each makes a row per item, in place", rows[0] == ["Flood: Watch", True] and rows[1] == ["Wind: Advisory", True] and len(rows) == 3 and rows[2][1] is False, rows)
        js("""(() => { window.states['sensor.alerts'] = { state: '0', attributes: { Alerts: [] } }; document.querySelector('area-summary-card').hass = makeHass(); })()""")
        rows = js(f"[...{sr}.querySelectorAll('.line')].map(l => l.querySelector('.value').textContent)")
        check("for_each shows the empty text", rows[0] == "None" and len(rows) == 2, rows)
        js("""(() => { window.states['sensor.alerts'] = { state: '1', attributes: { Alerts: ['a'] } }; document.querySelector('area-summary-card').hass = makeHass(); })()""")
        make({"below": [{"entity": "sensor.alerts", "attribute": "Alerts", "for_each": "{value}!"}]})
        check("plain items use {value}", js(f"{sr}.querySelector('.value').textContent") == "a!")
        make({"below": [{"entity": "sensor.alerts", "attribute": "Alerts", "for_each": "{x}"}]})
        check("for_each hides when nothing is left", js(f"{sr}.querySelectorAll('.line').length") == 0)
        err = js("""(() => { try { document.createElement('area-summary-card').setConfig({ below: [{ entity: 'sensor.a', for_each: '{x}' }] }); return ''; } catch (e) { return e.message; } })()""")
        check("for_each needs an attribute", "attribute" in err, err)

        # 6d. Maximum height of the lines.
        make({"below": ["sensor.humidity", "sensor.humidity", "sensor.humidity"], "below_max_height": 30})
        mh = js(f"(() => {{ const l = {sr}.querySelector('.lines'); const cs = getComputedStyle(l); return [cs.maxHeight, cs.overflowY, l.scrollHeight > l.clientHeight]; }})()")
        check("below_max_height limits and scrolls the lines", mh == ["30px", "auto", True], mh)

        # 6e. label: auto.
        js("""(() => { window.states['sensor.humidity'].attributes.friendly_name = 'Indoor humidity'; })()""")
        make({"below": [{"entity": "sensor.humidity", "label": "auto"}, {"entity": "sensor.nope", "label": "auto"}], "chips": []})
        labs = js(f"[...{sr}.querySelectorAll('.line')].map(l => [l.querySelector('.label').textContent, l.querySelector('.label').hidden])")
        check("label auto uses the friendly name", labs[0] == ["Indoor humidity", False] and labs[1][1] is True, labs)

        # 7. Lines follow state changes.
        make({"below": [{"entity": "sensor.humidity"}]})
        js("""(() => { window.states['sensor.humidity'] = { state: '61', attributes: { unit_of_measurement: '%' } };
              document.querySelector('area-summary-card').hass = makeHass(); })()""")
        check("a new hass updates the line", js(f"{sr}.querySelector('.value').textContent") == "61 %")

        # 8. Above card.
        make({"above": {"type": "custom:stub-weather", "entity": "weather.x"}, "name": "Hi"})
        check("above card is created with its config", js("window.created") == {"type": "custom:stub-weather", "entity": "weather.x"}, js("window.created"))
        check("above card is mounted", "stub:custom:stub-weather" in js(f"{sr}.querySelector('.above').textContent"))
        check("above card receives hass", js("window.stubHass") >= 1, js("window.stubHass"))
        make({"name": "Hi"})
        check("without an above card nothing is mounted", js(f"{sr}.querySelector('.above').children.length") == 0)

        # 9. Tap actions.
        make({"name": "Hi", "below": [{"entity": "binary_sensor.problem", "tap_action": {"action": "navigate", "navigation_path": "problems"}}, {"entity": "sensor.alarm"}]})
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
        make({"name": "Hi", "tap_action": {"action": "none"}})
        check("action none is not tappable", js(f"{sr}.querySelector('.name').classList.contains('tappable')") is False)

        # 10. Sizes and alignment.
        make({"name": "Hi", "below": ["sensor.humidity"]})
        sizes = js(f"[getComputedStyle({sr}.querySelector('.name')).fontSize, getComputedStyle({sr}.querySelector('.line')).fontSize]")
        check("default sizes are 60px and 18px", sizes == ["60px", "18px"], sizes)
        make({"name": "Hi", "below": ["sensor.humidity"], "name_size": 40, "below_size": "1.5em", "line_height": 1.3})
        sizes = js(f"[getComputedStyle({sr}.querySelector('.name')).fontSize, getComputedStyle({sr}.querySelector('.name')).lineHeight]")
        check("name_size and line_height apply", sizes == ["40px", "52px"], sizes)
        check("below_size applies", js(f"getComputedStyle({sr}.querySelector('.line')).fontSize") != "18px")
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
              name_top({"below": [{"template": "one"}]}),
              name_top({"chips": [{"template": "a"}, {"template": "b"}]}),
              name_top({"chips": [{"template": "a"}], "below": [{"template": "x"}, {"template": "y"}]})]
        check("vertical_align name centers the name", all(abs(y[0] - y[1]) < 2 for y in ys), ys)
        make({"name": "Hi", "vertical_align": "name", "chips": [{"template": "a"}], "below": [{"template": "x"}]})
        o = js(f"(() => {{ const q = s => {sr}.querySelector(s).getBoundingClientRect(); return [q('.chips').bottom <= q('.name').top + 1, q('.lines').top >= q('.name').bottom - 1]; }})()")
        check("chips stay above and lines below the name", o == [True, True], o)
        js("document.getElementById('host').style.height = ''")
        make({"name": "Hi", "vertical_align": "bottom"})
        check("without extra height the card is as tall as its content", js(f"document.querySelector('area-summary-card').getBoundingClientRect().height") < 120, js(f"document.querySelector('area-summary-card').getBoundingClientRect().height"))

        # 10c. Width of the card above.
        wcfg = {"above": {"type": "custom:stub-weather"}, "name": "Hi"}
        make(wcfg)
        check("the card above takes the full width by default", js(f"{sr}.querySelector('.above').getBoundingClientRect().width") > 500)
        make({**wcfg, "above_width": 300})
        check("above_width limits the card above", js(f"{sr}.querySelector('.above').getBoundingClientRect().width") == 300)
        make({**wcfg, "above_width": "50%"})
        check("above_width takes any CSS length", abs(js(f"{sr}.querySelector('.above').getBoundingClientRect().width") - 284) < 20)
        make({**wcfg, "above_width": 300, "align": "right"})
        right = js(f"(() => {{ const a = {sr}.querySelector('.above').getBoundingClientRect(); const r = {sr}.querySelector('.root').getBoundingClientRect(); return r.right - 16 - a.right; }})()")
        check("a narrow card above follows the alignment", abs(right) < 2, right)

        # 10d. Icons on the lines.
        make({"below": [{"entity": "sensor.humidity", "icon": "mdi:water-percent"}, {"entity": "sensor.humidity", "icon": "auto"}, {"entity": "sensor.nope", "icon": "auto"}, {"entity": "sensor.alarm"}]})
        icons = js(f"[...{sr}.querySelectorAll('.line')].map(l => { '{' } const i = l.querySelector('.icon'); return i ? [i.tagName.toLowerCase(), i.getAttribute('icon'), i.hidden] : null; {'}'})")
        check("a line shows its icon", icons[0] == ["ha-icon", "mdi:water-percent", False], icons)
        check("icon auto uses the state icon", icons[1][0] == "ha-state-icon" and icons[1][2] is False, icons)
        check("icon auto hides when the entity is missing", icons[2][2] is True, icons)
        check("a line without icon has none", icons[3] is None, icons)
        st = js(f"{sr}.querySelectorAll('.icon')[1].stateObj.state")
        check("the state icon gets the state object", st == "61", st)

        # 10e. Chips above the name.
        make({"name": "Hi", "chips": [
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
        make({"name": "Hi", "chips": ["sensor.humidity"], "chip_size": 20})
        check("chip_size applies", js(f"getComputedStyle({sr}.querySelector('.chip')).fontSize") == "20px")
        make({"name": "Hi", "chips": ["sensor.humidity"], "align": "center"})
        check("chips follow the alignment", js(f"getComputedStyle({sr}.querySelector('.chips')).justifyContent") == "center")
        make({"name": "Hi"})
        check("no chips, no chip row", hidden(".chips") is True)
        make({"name": "Hi", "chips": ["sensor.nope"]})
        check("a missing chip entity is named", js(f"{sr}.querySelector('.chip .value').textContent") == "sensor.nope not found")

        # 11. Config checks.
        def rejects(config):
            return js("""(c) => { try { document.createElement('area-summary-card').setConfig(c); return false; } catch (e) { return true; } }""", config)

        check("above needs a type", rejects({"above": {"entity": "x"}}))
        check("above must be a mapping", rejects({"above": "weather"}))
        check("a line needs an entity or a template", rejects({"below": [{"label": "x"}]}))
        check("a line must be a string or mapping", rejects({"below": [3]}))
        check("align is checked", rejects({"align": "middle"}))
        check("above and chips together are rejected", rejects({"above": {"type": "custom:stub-weather"}, "chips": ["sensor.humidity"]}))
        check("an empty chips list with above is fine", not rejects({"above": {"type": "custom:stub-weather"}, "chips": []}))
        check("a chip needs an entity or a template", rejects({"chips": [{"icon": "mdi:x"}]}))
        check("vertical_align is checked", rejects({"vertical_align": "middle"}))
        check("above_width must be a length", rejects({"above_width": {}}))
        check("a single mapping for below is accepted", not rejects({"below": {"entity": "sensor.humidity"}}))
        check("a minimal config is accepted", not rejects({}))
        check("not a mapping is rejected", js("""() => { try { document.createElement('area-summary-card').setConfig(null); return false; } catch (e) { return true; } }"""))

        # 12. Grid options.
        make({"name": "Hi"})
        go = js("document.querySelector('area-summary-card').getGridOptions()")
        check("grid options ask for full width and automatic height", go["columns"] == "full" and go["rows"] == "auto", go)

        # 13. Editor.
        js("""() => {
          const ed = document.createElement('area-summary-card-editor');
          ed.setConfig({ type: 'custom:area-summary-card', name: 'Hi', above: { type: 'weather-forecast' }, below: [{ entity: 'sensor.humidity' }] });
          window.ed = ed;
          window.events = [];
          ed.addEventListener('config-changed', (e) => window.events.push(e.detail.config));
          document.body.appendChild(ed);
        }""")
        d = js("window.ed._form.data")
        check("editor shows defaults for unset options", d["align"] == "left" and d["vertical_align"] == "top" and d["name_size"] == "60px" and d["below_size"] == "18px" and d["chip_size"] == "14px" and d["line_height"] == "1.1", d)
        check("editor shows the saved name", d["name"] == "Hi", d)
        names = js("window.ed._form.schema.map(s => s.name)")
        check("editor offers the options", names == ["area", "name", "align", "vertical_align", "above_width", "name_icon", "name_size", "below_size", "below_max_height", "chip_size", "line_height", "tap_action"], names)
        js("window.ed._form.dispatchEvent(new CustomEvent('value-changed', { detail: { value: { ...window.ed._form.data, align: 'center', name_size: '60px', name: 'Hello' } } }))")
        ev = js("window.events[window.events.length - 1]")
        check("editor saves only changed values and keeps above and below", ev.get("align") == "center" and ev.get("name") == "Hello" and "name_size" not in ev and ev["above"] == {"type": "weather-forecast"} and ev["below"] == [{"entity": "sensor.humidity"}], ev)
        js("window.ed._yamls.below.dispatchEvent(new CustomEvent('value-changed', { detail: { isValid: true, value: [{ entity: 'sensor.alarm' }] } }))")
        ev = js("window.events[window.events.length - 1]")
        check("editor saves the below lines", ev["below"] == [{"entity": "sensor.alarm"}] and ev.get("align") == "center", ev)
        n = js("window.events.length")
        js("window.ed._yamls.above.dispatchEvent(new CustomEvent('value-changed', { detail: { isValid: true, value: { entity: 'x' } } }))")
        check("editor ignores an above card without a type", js("window.events.length") == n and "type" in js("window.ed.shadowRoot.querySelector('#above-error').textContent") , js("window.ed.shadowRoot.querySelector('#above-error').textContent"))
        js("window.ed._yamls.chips.dispatchEvent(new CustomEvent('value-changed', { detail: { isValid: true, value: [{ entity: 'sensor.humidity' }] } }))")
        ev = js("window.events[window.events.length - 1]")
        check("setting chips clears the above card", ev["chips"] == [{"entity": "sensor.humidity"}] and "above" not in ev, ev)
        js("window.ed._yamls.above.dispatchEvent(new CustomEvent('value-changed', { detail: { isValid: true, value: { type: 'weather-forecast' } } }))")
        ev = js("window.events[window.events.length - 1]")
        check("setting the above card clears the chips", ev["above"] == {"type": "weather-forecast"} and "chips" not in ev, ev)
        n = js("window.events.length")
        js("window.ed._yamls.above.dispatchEvent(new CustomEvent('value-changed', { detail: { isValid: true, value: null } }))")
        ev = js("window.events[window.events.length - 1]")
        check("clearing the above card removes it", "above" not in ev, ev)
        js("window.ed._yamls.below.dispatchEvent(new CustomEvent('value-changed', { detail: { isValid: false, value: [] } }))")
        check("invalid YAML is ignored", js("window.events.length") == n + 1)

        browser.close()
    server.shutdown()
    print()
    if failures:
        print(f"{len(failures)} failed: " + ", ".join(failures))
        raise SystemExit(1)
    print("all passed")


if __name__ == "__main__":
    run()
