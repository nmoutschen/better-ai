# Theme: better-ai's pages in the user's brand

One JSON file: `colours`, with every role below as `#RRGGBB`, and optionally `fonts`. The default column is better-ai's own look, for reference only.

| Role | What it colours on the pages | Default |
|---|---|---|
| `background` | the page background, and the inside of boxes | `#FFFCF7` |
| `surface` | the agent's messages, code, a quiet panel | `#F2EDE5` |
| `field` | inside text fields; the user's own messages | `#FFFFFF` |
| `primary` | the banner, the band, primary buttons, "waiting for you"; also text on background, surface and field | `#5C4033` |
| `on-primary` | text and outlines on primary, done, error and ink fills | `#FFFCF7` |
| `ink` | body text, rules between parts of the conversation | `#33302B` |
| `heading` | headings, names | `#1C1A17` |
| `muted` | times, metadata, hints; on background and field only | `#78736B` |
| `highlight` | the item a chart's point is about, the "working" bar, a selected outline; never text | `#E8725C` |
| `highlight-text` | the highlight as text, such as a link on hover | `#AA5141` |
| `done` | done, accepted, as text and as a mark | `#66795A` |
| `done-fill` | a done mark's fill, never text | `#6B7F5E` |
| `border` | thin borders of boxes, a quiet fill | `#C4B69C` |
| `rule` | hairlines between rows and around panels | `#DDD6CA` |
| `error` | failure, blocked | `#9A3B2A` |
| `series-1` … `series-4` | a chart's data, in this order; text on them is on-primary, on-primary, heading, ink | `#5C4033`, `#66795A`, `#C4B69C`, `#F2EDE5` |

`fonts` holds `sans`, used for the interface and chart labels, and `serif`, used for titles; each is optional. A font gives `family`, `regular` and `bold`, the paths of its 400 and 700 files from the theme file's folder, and optionally `url`.

```json
{"colours": {"background": "#FFFFFF", "surface": "#F1F4F9", "field": "#FFFFFF", "primary": "#12306B",
             "on-primary": "#FFFFFF", "ink": "#1F2430", "heading": "#0B0F19", "muted": "#535B6B",
             "highlight": "#F2A900", "highlight-text": "#7A4F00", "done": "#1E6B3A", "done-fill": "#2E8B57",
             "border": "#A9B4C8", "rule": "#D5DBE6", "error": "#A1162B", "series-1": "#1D4E9E",
             "series-2": "#2F6B4F", "series-3": "#9DB3D9", "series-4": "#E3E8F2"},
 "fonts": {"sans": {"family": "Acme Sans", "regular": "fonts/AcmeSans-Regular.ttf",
                    "bold": "fonts/AcmeSans-Bold.ttf", "url": "https://fonts.example.com/acme-sans.css"}}}
```
