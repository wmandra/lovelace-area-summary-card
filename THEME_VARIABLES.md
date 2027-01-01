# Area summary card: theme variables

Set these in a theme (under the theme's name in `themes.yaml`) or with card-mod. Each one falls back to the default shown, so you only set what you want to change. Sizes and colors can also be set per card with options (noted where one exists); an option wins over a theme variable. Lengths are any CSS length (`16px`, `1.2rem`); colors are any CSS color.

## Layout and text

| Variable | Default | What it does |
| --- | --- | --- |
| `--area-summary-card-padding` | `0 16px` | Space inside the card (CSS `padding` shorthand). The `padding` option wins. |
| `--area-summary-card-gap` | `8px` | Space between the name, the chips and the status lines. |
| `--area-summary-card-radius` | `--ha-card-border-radius`, then `12px` | Corner radius of the card and of its background image. |
| `--area-summary-card-text-color` | `--primary-text-color` | Color of all text in the card. |
| `--area-summary-card-font-family` | `inherit` | Font of all text in the card. |

## Area name

| Variable | Default | What it does |
| --- | --- | --- |
| `--area-summary-card-name-size` | `60px` | Font size of the area name. Also the icon size, and the glow size is based on it (five times this). The `name_size` option wins. |
| `--area-summary-card-name-weight` | `400` | Font weight of the area name. |
| `--area-summary-card-name-letter-spacing` | `normal` | Letter spacing of the area name. |
| `--area-summary-card-line-height` | `1.1` | Line height of the area name. The `line_height` option wins. |
| `--area-summary-card-name-icon-size` | 80% of the name size | Size of the icon shown before the name (`show_icon`). |
| `--area-summary-card-name-icon-color` | the text color | Color of the icon shown before the name. |
| `--area-summary-card-name-icon-gap` | `0.2em` | Space between the name icon and the name. |

## Chips (the sensor values under the name)

| Variable | Default | What it does |
| --- | --- | --- |
| `--area-summary-card-chip-size` | `14px` | Font size of a chip. The `sensor_size` option wins. |
| `--area-summary-card-chip-weight` | `400` | Font weight of a chip. |
| `--area-summary-card-chip-gap` | `6px 16px` | Space between chips (row gap, then column gap). |
| `--area-summary-card-label-opacity` | `0.7` | Opacity of a chip's or line's label text (for example the unit or caption). |
| `--area-summary-card-icon-color` | the text color | Color of the icons in chips and status lines. |

## Status lines

| Variable | Default | What it does |
| --- | --- | --- |
| `--area-summary-card-status-size` | `18px` | Font size of a status line. The `status_size` option wins. |
| `--area-summary-card-status-weight` | `400` | Font weight of a status line. |
| `--area-summary-card-line-gap` | `4px` | Space between status lines. |
| `--area-summary-card-status-max-height` | `none` | Tallest the block of status lines may be before it scrolls. The `status_max_height` option sets it. |

## Occupancy glow

| Variable | Default | What it does |
| --- | --- | --- |
| `--area-summary-card-glow-color` | the theme's occupancy color, then amber | Color of the glow. The `glow.color` option wins. Without a theme value it follows `--state-binary_sensor-occupancy-on-color`, then `--state-binary_sensor-on-color`, then `--state-binary_sensor-active-color`. |
| `--area-summary-card-glow-strength` | `30%` | How bright the glow is. The `glow.strength` option wins. |
| `--area-summary-card-glow-size` | 5 times the name size | Width of the glow. |
| `--area-summary-card-glow-x` | `25%` | Horizontal position of a left-aligned glow. Centered and right-aligned cards set `50%` and `75%` themselves, so this only moves the glow when `align` is left. |

The `name_size`, `status_size` and `line_height` options set the matching variables on the card, so they win over a theme value.

[Back to the README](README.md)
