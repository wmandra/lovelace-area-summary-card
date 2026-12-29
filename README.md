# Area Summary Card

[![CI](https://github.com/wmandra/lovelace-area-summary-card/actions/workflows/ci.yml/badge.svg)](https://github.com/wmandra/lovelace-area-summary-card/actions/workflows/ci.yml)

A large headline with sensors or a card above it and status lines below. It is the text block for a room page or a welcome page: the area's name in big type, a weather card or a temperature above it, and a status line or two under it.

- **Headline:** an area's name, or your own text. The text can be a template, so a greeting can follow the time of day.
- **Above the name:** a row of small sensors, or any card (a weather card, say). Both can be set up; `show_sensors` picks which one is shown.
- **Status lines:** each line is an entity's state, an entity attribute, or a template. Each line can have its own tap action.

Everything is drawn inside the card, so sizes and backgrounds are options and CSS variables, with no card-mod needed. The background is transparent and the height is automatic.

## Install

Copy `lovelace-area-summary-card.js` to `config/www/` and add it as a JavaScript module resource (`/local/lovelace-area-summary-card.js`), or add this repository to HACS as a custom repository in the dashboard category.

## Examples

A room page:

```yaml
type: custom:area-summary-card
area: great_room
status:
  - template: "Humidity is {{ 'good' if states('sensor.average_indoor_humidity')|float(0) < 60 else 'high' }} at {{ states('sensor.average_indoor_humidity') }}%"
```

A room page with sensors above the name:

```yaml
type: custom:area-summary-card
area: great_room
sensors:
  - entity: sensor.main_hvac_indoor_temperature
    icon: mdi:thermometer
  - entity: sensor.average_indoor_humidity
    icon: mdi:water-percent
  - entity: switch.great_room_outlet_scent_diffuser
    icon: auto
  - entity: sensor.exterior_ambient_illuminance
    icon: mdi:brightness-5
```

A welcome page with a weather card above, a greeting, and a status line that opens the problems page:

```yaml
type: custom:area-summary-card
heading_card:
  type: custom:simple-weather-card
  entity: weather.kteb_daynight
name: |-
  {% if now().hour < 5 %}Good night 😴
  {% elif now().hour < 12 %}Good morning ☕️
  {% elif now().hour < 18 %}Good afternoon 👋
  {% elif now().hour < 22 %}Good evening 👋
  {% else %}Good night 😴{% endif %}
status:
  - entity: binary_sensor.problem_status
    attribute: status
    label: Status
    tap_action:
      action: navigate
      navigation_path: problems
  - entity: sensor.alarm_status
    label: Alarm
    tap_action:
      action: navigate
      navigation_path: alarm
```

## Options

| Option | Default | Description |
| --- | --- | --- |
| `area` | | An area id. The headline shows the area's name. |
| `name` | | The headline text. Wins over `area`. Plain text, or a template (anything with `{{`, `{%` or `{#` is rendered by Home Assistant and updates live). `""` shows no headline. With neither `area` nor `name` there is no headline. |
| `heading_card` | | Any card configuration, shown above the name. It gets the same `hass` as this card. Both `heading_card` and `sensors` can be configured; `show_sensors` picks which one is shown. |
| `show_sensors` | `true` | `true` shows the sensors above the name, `false` shows the `heading_card` there instead (the sensors stay in the config, unused). Without `show_sensors`, the sensors show, except that a config with a card and no sensors shows the card. |
| `sensors` | `[]` | A row of small readouts above the name. Same entries as the status lines (see below), shown in a row that wraps. A single mapping or a bare entity id also works. |
| `status` | `[]` | A list of status lines under the name (see below). A single mapping or a bare entity id also works. |
| `tap_action` | `none` | What tapping the headline does. Any Home Assistant action, for example `navigate`. |
| `disable_tap_actions` | `false` | `true` turns off every tap action in the card: the headline, the sensors (`sensor_tap_action` and each `tap_action`) and the status lines. Nothing is tappable, so a tap goes to whatever holds the card, for example a tile of a navigation card in `mode: page`. The actions stay in the configuration and work again when this is off. It cannot reach inside a `heading_card`, which is a separate card with its own actions. |
| `align` | `left` | `left`, `center` or `right`. |
| `vertical_align` | `top` | `top`, `center`, `bottom` or `name`. Where the content sits when the card is taller than it needs to be. `name` keeps the name at the exact vertical middle of the card, with the chips or card above and the lines below growing outward, so the name is at the same height on every page whatever else the card shows. The card is only taller when you give it rows in the layout options (`grid_options: rows: 4`); with `rows: auto` it fits its content and this makes no difference. |
| `heading_width` | full width | Width of the heading card: a number (pixels) or any CSS length such as `300px` or `50%`. A narrower card follows `align`. |
| `sensor_width` | full width | Width of the row of sensors, same units. A narrower row follows `align`. |
| `show_icon` | `false` | Shows an icon before the headline. The icon is `icon` or, without one, the area's own icon (nothing is shown if there is neither). Before this option existed, setting `icon` was enough to show it; now `show_icon: true` is needed. |
| `icon` | none | The icon used when `show_icon` is on, for example `mdi:weather-lightning`. `area` means the area's own icon (the default). Size follows `name_size`; colour and size can be set with `--area-summary-card-name-icon-color` and `--area-summary-card-name-icon-size`. |
| `height` | none | Height of the card: a number (pixels) or any CSS length. Without it the layout decides (use `grid_options: rows: auto` to fit the content). With it the card is exactly this tall, so `vertical_align` has room to work. |
| `padding` | `0 16px` | Space inside the card: a number (pixels, all sides) or CSS shorthand, for example `12px 16px 0` (top, sides, bottom). A theme can also set `--area-summary-card-padding`. |
| `margin` | none | Space around the card: a number (pixels, all sides) or one to four CSS lengths, negatives allowed, for example `-10px 0 0` pulls the card up 10px. Replaces a `card_mod` `:host { margin-top: ... }`. |
| `show_background` | `false` | Shows an image behind the card: `background` if you set one, otherwise the area's picture (nothing if the area has none). |
| `background` | none | An image path or URL, such as `/local/kitchen.jpg`, shown when `show_background` is on. Anything that is not a path or URL is used as a CSS `background` (a gradient or a color). The image covers the card; the corners follow `--area-summary-card-radius` or the theme's card radius. |
| `background_opacity` | `100` | How strongly the background shows, from 0 to 100 percent. It dims only the background, not the text. |
| `name_size` | `60px` | Headline size. A number (pixels) or any CSS length. |
| `status_size` | `18px` | Size of the status lines. |
| `status_max_height` | no limit | Maximum height of the status lines: a number (pixels) or any CSS length. Taller content scrolls inside the card. |
| `sensor_size` | `14px` | Size of the sensors. (Was `chip_size`; the old name is now an error.) |
| `sensor_tap_action` | `none` | The tap action for every sensor that has no `tap_action` of its own. `more-info` opens that sensor's entity. |
| `line_height` | `1.1` | Headline line height. |

### Occupancy glow (`occupancy`)

A soft glow pulses behind the name while the room is occupied. The glow fades out sideways and is clipped vertically at the bottom of the window (and a little above the card), so a large glow never makes the page scroll and is not cut off at the card's own edges.

```yaml
occupancy:
  entity: binary_sensor.kitchen_occupancy   # one entity, or a list: the glow runs while any is "on"
  options:                                  # all optional
    color: green                            # any CSS color, default is your theme's active color
    strength: 30                            # percent, 0 to 100
    pulse: 8                                # seconds per cycle
    edge: medium                            # soft, medium or crisp
    size: 300                               # optional, default follows the name size
    style: "translate: 20px -10px"          # optional extra CSS for the glow
    contain: true                           # optional, clip the glow to the card
```

| Option | Default | |
| --- | --- | --- |
| `color` | the theme's color for an occupancy sensor that is on: `--state-binary_sensor-occupancy-on-color`, then `--state-binary_sensor-on-color`, then `--state-binary_sensor-active-color` (amber if the theme has none) | Any CSS color, for example `green`, `#ffc45a` or `var(--primary-color)`. A theme can also set `--area-summary-card-glow-color`. |
| `strength` | `30` | How bright the glow is, in percent. A theme can also set `--area-summary-card-glow-strength` (for example `30%`). |
| `pulse` | `8` | Seconds for one full pulse. |
| `edge` | `medium` | How soft the edge is: `soft` fades from the centre, `crisp` stays solid almost to the edge. |
| `size` | 5 × `name_size` | Width of the glow: a number (pixels) or any CSS length. |
| `contain` | `false` | `true` clips the glow to the card (with its rounded corners), so a big glow cannot spill over the cards around it, for example in a list of rooms. |
| `style` | none | Extra CSS for the glow, as text (`"translate: 20px -10px"`) or a mapping (`translate: 20px -10px`). Use `translate` rather than `transform` to move it: `transform` is used by the pulse. `left`, `top` and `filter` work too. |

The glow follows `align`. With reduced motion turned on in the device it stays on without pulsing. Its size follows `name_size`; set `--area-summary-card-glow-size` to change it. Unless `contain` is on, the glow is not clipped, so it fades out into whatever is around the card.

### Status lines (`status`) and sensors

| Option | Description |
| --- | --- |
| `entity` | The entity to show. Without `attribute` the line shows the state, formatted the way Home Assistant formats it (translated state, unit). |
| `attribute` | Show this attribute instead of the state, formatted by Home Assistant. A line whose attribute is missing is hidden. |
| `label` | Dimmed text before the value, for example `Status`. `auto` uses the entity's name (its friendly name), so it follows renames. |
| `prefix`, `suffix` | Text around the value. |
| `template` | A template for the whole line. Used instead of `entity`. |
| `icon` | An icon shown before the line, for example `mdi:water-percent`. `auto` uses the entity's own icon (it follows the state). A line added in the visual editor starts with `auto`. The size follows the text size; the color is `--area-summary-card-icon-color` or the text color. |
| `tap_action` | Any Home Assistant action. Without one the line is not tappable. |

A line's text keeps its line breaks, so one template can list several items, one per line (`{% for a in items %}{{ a }}\n{% endfor %}`). Leading and trailing blank space is trimmed.

#### One row per item (`for_each`)

An attribute that holds a list can become one row per item, without a template:

```yaml
status:
  - entity: sensor.nws_alerts
    attribute: Alerts
    for_each: "{Event}: {Headline}"
    icon: mdi:alert-circle
    empty: No current alerts
```

`{Field}` is replaced by that field of each item (an item that is plain text or a number is `{value}`). Each row has its own icon and the line's `tap_action`. `empty` is the one row shown when the list is empty; leave it out to show nothing. It updates with the entity, and needs an `entity` and an `attribute`. For anything beyond filling in fields, use a `template` line.

Sensors and status lines take the same options. An entry needs an `entity` or a `template`. A missing entity shows `entity_id not found`. A template that fails shows `Template error`.

### Templates

Templates run in Home Assistant, so they update on their own when the entities they use change. The variables `area_id` and `area_name` are available when `area` is set. The card ends its subscriptions when it leaves the page, and starts them again when it comes back.

## Area templates (dashboard level)

A dashboard can define what each room shows once, under a top-level `area_templates` key (next to `views`; edit the dashboard in raw configuration mode). Entries are keyed by the **Home Assistant area id**:

```yaml
area_templates:
  kitchen:
    vertical_align: name
    sensors:
      - entity: sensor.kitchen_environment_temperature
        icon: auto
    occupancy:
      entity: binary_sensor.room_presence_kitchen
```

A card whose `area` is `kitchen` takes that entry as its base, so this is a complete card:

```yaml
type: custom:area-summary-card
area: kitchen
```

Anything set on the card wins over the entry:

- Mappings merge key by key (`occupancy.options.strength` on the card changes only that option).
- Lists are replaced as a whole (a `sensors` list on the card replaces the entry's list).
- `null` removes what the entry gives for that option (`status: null`), and gives back the card's default for an option that has one.
- Leave `status` out of the entry and set it on the card (a view-only line), so a room tile built from the same entry does not show it.

The entry's keys follow this card's options. This card owns that schema and ignores keys it does not know. A card that is not this one prefixes every key it reads with its own name (the navigation card reads `navigation_path`), so the same entry can serve both.

Notes:

- The card reads the dashboard configuration once when it loads (a few seconds of cache; no polling). Before it arrives the card shows its own config, then redraws if the entry adds something. Without access to the dashboard configuration it works with its own config.
- Only the dashboard the card sits in is read. There is no import from another dashboard yet.
- An entry that is not a mapping is ignored. An invalid value in an entry (for example `vertical_align: sideways`) is shown on the card as an error.

## Styling

CSS variables (card-mod or a theme): `--area-summary-card-text-color`, `--area-summary-card-font-family`, `--area-summary-card-padding` (default `0 16px`), `--area-summary-card-gap`, `--area-summary-card-chip-size`, `--area-summary-card-chip-weight`, `--area-summary-card-chip-gap`, `--area-summary-card-name-size`, `--area-summary-card-name-weight`, `--area-summary-card-name-letter-spacing`, `--area-summary-card-line-height`, `--area-summary-card-status-size`, `--area-summary-card-status-weight`, `--area-summary-card-line-gap`, `--area-summary-card-label-opacity`, `--area-summary-card-icon-color`.

The `name_size`, `status_size` and `line_height` options set the matching variables on the card, so they win over a theme value.

## Layout

The card asks for the full width of its section with an automatic height. If you give it `grid_options` yourself, use `rows: auto` to keep the automatic height.

## Development

```
python3 tests/run_tests.py
```

The tests run in Chromium against `tests/harness.html`, which stubs the Home Assistant pieces the card uses. Set `CHROME_PATH` to use an installed Chrome.

## License

MIT

## Editor

The visual editor has five tabs: Main, Sensors, Heading, Status and Occupancy. The card has a live preview in the card picker: it uses an area that has a picture (if any does) with the most temperature, humidity and light level sensors, shows up to three of them, the area's occupancy sensor as the glow and the area's picture as the background.

- **Main:** the area, then collapsible Content (name, icon), Features (`show_sensors`), Appearance (alignment, vertical alignment, name size, line height, show icon, height, show background, background, background opacity) and Interactions (tap action, disable all tap actions).
- **Sensors:** each sensor is its own row: an entity picker, a drag handle to reorder, an X to remove and a pencil that opens that sensor's own editor with a back button (entity, icon or the entity's own icon, label, attribute, before and after the value, template, and a collapsible Interactions with the tap action; a code switch shows the sensor as YAML). While the card has an area, the picker that adds a sensor lists only the entities of that area (an entity's own area, or else its device's); to use an entity from elsewhere, such as an outdoor light level, put it in the YAML. The Status tab works the same way. Below the list are collapsible Appearance (sensor size and width) and Interactions (the tap action for all sensors).
- **Heading:** the `heading_card`, chosen with the card picker and edited with the card's own visual editor (with a code switch and a delete button), and a collapsible Appearance with its width.
- **Status:** the status lines, as rows with the same per-row editor plus the repeat-for-each-item fields (`for_each` and `empty`), and a collapsible Appearance with the size and maximum height.
- **Occupancy:** the occupancy sensors (one or several; the picker lists only binary sensors with device class occupancy, in the card's area), and a collapsible Appearance with the glow color, strength, pulse length, edge, size and style.

The Sensors and Heading tabs are always there and both can be set up; `show_sensors` only decides which one is shown, and the other tab says it is not shown right now.
