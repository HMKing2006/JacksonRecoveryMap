"""The map's legend panel: what each marker means, with checkboxes that turn layers on and off.

Styled after the City of Jackson's Blight Action Dashboard:
https://jacksonms.gov/government/city-departments/planning-and-development/blightaction/
"""
import json

import folium

# Poppins is the dashboard's font; the rest of the page's libraries come from the same host.
FONT_URL = 'https://cdn.jsdelivr.net/npm/@fontsource/poppins@5.2.6/{weight}.css'

CSS = """
.map-pin{background:none;border:none}
/* folium removes the space Leaflet leaves for a popup's arrow, which drops the popup onto its marker. */
.leaflet-popup.foliumpopup{margin-bottom:20px}
.legend-panel,.legend-open{position:fixed;left:72px;top:16px;z-index:1000;font-family:Poppins,system-ui,sans-serif}
.legend-panel{width:326px;max-height:calc(100vh - 32px);display:flex;flex-direction:column;
  background:#fff;border-radius:10px;box-shadow:0 18px 48px rgba(20,55,90,.28);overflow:hidden}
.legend-panel[hidden],.legend-open[hidden]{display:none}
.legend-top{display:flex;flex:0 0 auto;background:linear-gradient(135deg,#073869,#0a4e88);color:#fff}
.legend-title{flex:1;margin:0;padding:14px 10px;background:#087dd0;border-radius:0 5px 5px 0;
  font-size:16px;font-weight:500;line-height:1.5;text-align:center}
.legend-close{border:0;background:transparent;color:#fff;font-size:22px;line-height:1;padding:6px 14px}
.legend-open{border:0;border-radius:9px;background:#083969;color:#fff;padding:11px 15px;
  font-size:14px;font-weight:600;box-shadow:0 8px 20px rgba(8,45,76,.18)}
.legend-body{overflow:auto;padding:5px 17px 14px}
.legend-category{display:flex;gap:11px;align-items:flex-start;margin:0;padding:11px 0;
  border-bottom:1px solid #e6edf3;cursor:pointer}
.legend-category input{flex:0 0 auto;width:18px;height:18px;margin:3px 0 0;accent-color:#0b80d3}
.legend-category .legend-mark{width:24px;height:24px;font-size:18px}
.legend-category strong{display:block;font-size:14px;font-weight:600;line-height:1.5;color:#122f55}
.legend-category small{display:block;margin-top:2px;font-size:11px;line-height:1.35;color:#5f7386}
.legend-items{margin:4px 0 8px 31px;padding-left:15px;border-left:2px solid #e8eef4}
.legend-item{display:flex;align-items:center;gap:9px;margin:1px 0 1px -8px;padding:5px 8px;
  border-radius:7px;font-size:13px;line-height:1.2;color:#183d63;cursor:pointer}
.legend-item:hover{background:#eef5fa}
.legend-item input{flex:0 0 auto;width:16px;height:16px;margin:0;accent-color:#0b80d3}
.legend-mark{flex:0 0 auto;width:20px;display:flex;align-items:center;justify-content:center}
.legend-note{border-top:1px solid #e6edf3;padding-top:10px;font-size:11px;line-height:1.45;color:#5f7386}
.legend-panel :focus-visible,.legend-open:focus-visible{outline:2px solid #168bd2;outline-offset:2px}
.legend-close:focus-visible{outline-color:#fff;outline-offset:-6px}
@media(max-width:700px){
  .legend-panel{left:8px;right:8px;top:auto;bottom:8px;width:auto;max-height:70vh;border-radius:16px}
  .legend-open{left:60px;top:12px}
}
"""

# Runs once the map is ready. LAYERS maps each layer name to its Leaflet layer.
SCRIPT = """
window.addEventListener('load', () => {
    const map = MAP, layers = LAYERS, underDots = UNDER_DOTS;
    const panel = document.getElementById('legend'), opener = document.getElementById('legend-open');

    // Match every checkbox to the map. A category is checked when everything in it is on,
    // and shows a dash when only some of it is.
    function updateCheckboxes() {
        panel.querySelectorAll('.legend-group').forEach(group => {
            const items = [...group.querySelectorAll('[data-layer]')];
            items.forEach(item => { item.checked = map.hasLayer(layers[item.dataset.layer]); });
            const shown = items.filter(item => item.checked).length;
            const category = group.querySelector('[data-category]');
            category.checked = shown === items.length;
            category.indeterminate = shown > 0 && shown < items.length;
        });
    }

    function showLayers(names, show) {
        names.forEach(name => { show ? map.addLayer(layers[name]) : map.removeLayer(layers[name]); });
        // A layer turned on later draws on top, so put these back under the dots. The last ends up lowest.
        underDots.filter(name => map.hasLayer(layers[name])).forEach(name => layers[name].bringToBack());
        updateCheckboxes();
    }

    panel.addEventListener('change', event => {
        const box = event.target;
        const items = box.dataset.layer ? [box] : box.closest('.legend-group').querySelectorAll('[data-layer]');
        showLayers([...items].map(item => item.dataset.layer), box.checked);
    });

    const wide = window.innerWidth > 700;  // on a phone the panel would cover the map, so it starts closed
    function openPanel(open) {
        panel.hidden = !open;
        opener.hidden = open;
        // Keep popups from opening behind the panel.
        L.Popup.prototype.options.autoPanPaddingTopLeft = open && wide ? [410, 10] : null;
    }
    document.getElementById('legend-close').addEventListener('click', () => { openPanel(false); opener.focus(); });
    opener.addEventListener('click', () => { openPanel(true); document.getElementById('legend-close').focus(); });
    openPanel(wide);
    if (wide) map.panBy([-180, 0], {animate: false});  // start with the whole city clear of the panel
    updateCheckboxes();
});
"""


def category_html(title, icon, color, description, items):
    """One category: a checkbox for everything in it, then a checkbox for each layer.

    items: list of (layer name, HTML for the layer's marker).
    """
    rows = ''.join(
        f'<label class="legend-item"><input type="checkbox" data-layer="{name}">'
        f'<span class="legend-mark" aria-hidden="true">{mark}</span>{name}</label>'
        for name, mark in items)
    return (f'<div class="legend-group" role="group" aria-label="{title}">'
            '<label class="legend-category"><input type="checkbox" data-category>'
            f'<span class="legend-mark" aria-hidden="true" style="color:{color}">'
            f'<i class="fa-solid fa-{icon}"></i></span>'
            f'<span><strong>{title}</strong><small>{description}</small></span></label>'
            f'<div class="legend-items">{rows}</div></div>')


def add_legend(map_object, categories, note, under_dots):
    """Add the legend panel. It replaces folium's layer control, so add it after every layer.

    categories: list of (title, Font Awesome icon, icon color, description, items), where items
    is a list of (layer name, HTML for the layer's marker). Layers the map doesn't have
    are left out.
    note: HTML shown at the bottom.
    under_dots: names of layers to keep under the others, lowest last.
    """
    layers = {child.layer_name: child.get_name() for child in map_object._children.values()
              if isinstance(child, folium.map.Layer) and child.control}
    unlisted = set(layers) - {name for *_, items in categories for name, _ in items}
    if unlisted:
        raise ValueError(f'Layers missing from the legend, so nobody could turn them on or off: {unlisted}')
    groups = [(*heading, [item for item in items if item[0] in layers]) for *heading, items in categories]
    body = ''.join(category_html(*group) for group in groups if group[-1])

    root = map_object.get_root()
    fonts = ''.join(f'<link rel="stylesheet" href="{FONT_URL.format(weight=weight)}">'
                    for weight in (400, 500, 600))
    root.header.add_child(folium.Element(f'{fonts}<style>{CSS}</style>'))
    root.html.add_child(folium.Element(
        '<button id="legend-open" class="legend-open" type="button" hidden>Legend</button>'
        '<aside id="legend" class="legend-panel" aria-label="Legend">'
        '<div class="legend-top"><h2 class="legend-title">Legend</h2>'
        '<button id="legend-close" class="legend-close" type="button" aria-label="Close legend">&times;</button></div>'
        f'<div class="legend-body">{body}<div class="legend-note">{note}</div></div></aside>'))
    layer_variables = ', '.join(f'{json.dumps(name)}: {variable}' for name, variable in layers.items())
    root.script.add_child(folium.Element(
        SCRIPT.replace('MAP', map_object.get_name(), 1)
        .replace('LAYERS', f'{{{layer_variables}}}', 1)
        .replace('UNDER_DOTS', json.dumps([name for name in under_dots if name in layers]), 1)))
