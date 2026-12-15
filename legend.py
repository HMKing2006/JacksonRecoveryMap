"""The map's legend panel: what each marker means, with checkboxes that turn layers on and off.
Also holds the styles for the popups.

Both are styled after the City of Jackson's Blight Action Dashboard:
https://jacksonms.gov/government/city-departments/planning-and-development/blightaction/
"""
import json

import folium

# The dashboard's fonts: Poppins for the panel, and Jost for popup titles. The rest of the page's
# libraries come from the same host.
FONT_URLS = [f'https://cdn.jsdelivr.net/npm/@fontsource/{font}.css' for font in (
    'poppins@5.2.6/400', 'poppins@5.2.6/500', 'poppins@5.2.6/700', 'jost@5.2.6/700')]

CSS = """
.map-pin{background:none;border:none}
/* folium removes the space Leaflet leaves for a popup's arrow, which drops the popup onto its marker. */
.leaflet-popup.foliumpopup{margin-bottom:20px}
.foliumpopup .leaflet-popup-content-wrapper{border-radius:9px;font-family:Arial,Helvetica,sans-serif;color:#333}
/* folium puts a popup's details in a table. The first one, the address or name, becomes the title. */
.foliumpopup table{display:block;margin:0}
.foliumpopup tbody{display:grid;grid-template-columns:auto 1fr;gap:4px 8px;width:max-content;max-width:300px}
.foliumpopup tr{display:contents}
.foliumpopup th,.foliumpopup td{padding:0;font-size:11px;line-height:1.3;vertical-align:top}
.leaflet-popup.foliumpopup th{padding:0;color:#6d7e8f;font-weight:400}
.foliumpopup td{font-weight:700}
.foliumpopup tr:first-child th{display:none}
.foliumpopup tr:first-child td{grid-column:1/-1;margin-bottom:3px;font:700 14px/1.2 Jost,sans-serif;color:#0b3565}
.legend-panel,.legend-open{position:fixed;left:72px;top:16px;z-index:1000;font-family:Poppins,system-ui,sans-serif}
.legend-panel{width:326px;max-height:calc(100vh - 32px);display:flex;flex-direction:column;
  background:#fff;border-radius:10px;box-shadow:0 18px 48px rgba(20,57,93,.16);overflow:hidden}
.legend-panel[hidden],.legend-open[hidden]{display:none}
.legend-top{display:flex;flex:0 0 auto;background:linear-gradient(135deg,#073869,#0a4e88);color:#fff}
.legend-title{flex:1;margin:0;padding:14px 10px;background:#087dd0;border-radius:5px;
  font-size:16px;font-weight:500;line-height:1.5;text-align:center}
.legend-close{border:0;border-radius:5px;background:#005a9e;color:#fff;font-size:16px;font-weight:500;padding:6px 12px}
.legend-open{border:0;border-radius:5px;background:#005a9e;color:#fff;padding:11px 15px;
  font-size:16px;font-weight:500;box-shadow:0 8px 20px rgba(8,45,76,.18)}
.legend-body{overflow:auto;padding:13px 17px 17px}
.legend-category{display:flex;gap:11px;align-items:flex-start;margin:0;padding:11px 0;
  border-bottom:1px solid #e6edf3;cursor:pointer}
.legend-category input{flex:0 0 auto;width:18px;height:18px;margin:3px 0 0;accent-color:#0b80d3}
.legend-category .legend-mark{width:24px;height:24px;margin-top:-1px;font-size:18px}
.legend-category strong{display:block;font-size:14px;font-weight:700;line-height:1;color:#122f55}
.legend-category small{display:block;margin-top:3px;font-size:11px;line-height:1.35;color:#6b7f92}
.legend-items{margin:2px 0 12px 31px;padding-left:15px;border-left:2px solid #e8eef4}
.legend-item{display:flex;align-items:center;gap:9px;margin:1px 0 1px -8px;padding:6px 8px;
  border-radius:7px;font-size:13px;line-height:1.2;color:#183d63;cursor:pointer}
.legend-item:hover{background:#eef5fa}
.legend-item input{flex:0 0 auto;width:16px;height:16px;margin:0;accent-color:#0b80d3}
.legend-mark{flex:0 0 auto;width:20px;display:flex;align-items:center;justify-content:center}
.legend-panel :focus-visible,.legend-open:focus-visible{outline:2px solid #168bd2;outline-offset:2px}
.legend-close:focus-visible{outline-color:#fff;outline-offset:-6px}
@media(max-width:700px){
  .legend-panel{left:8px;right:8px;top:auto;bottom:8px;width:auto;max-height:70vh;border-radius:16px}
  .legend-open{left:56px;top:70px}  /* under the search bar */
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
        // Keep popups from opening behind the panel, the search bar, or a phone's Legend button.
        L.Popup.prototype.options.autoPanPaddingTopLeft = [open && wide ? 410 : 5, wide ? 76 : 124];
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


def named_layers(map_object):
    """Return {layer name: JavaScript variable} for every layer that can be turned on and off."""
    return {child.layer_name: child.get_name() for child in map_object._children.values()
            if isinstance(child, folium.map.Layer) and child.control}


def script_object(variables):
    """Write {name: JavaScript variable} as a JavaScript object."""
    return '{' + ', '.join(f'{json.dumps(name)}: {variable}' for name, variable in variables.items()) + '}'


def add_legend(map_object, categories, under_dots):
    """Add the legend panel. It replaces folium's layer control, so add it after every layer.

    categories: list of (title, Font Awesome icon, icon color, description, items), where items
    is a list of (layer name, HTML for the layer's marker). Layers the map doesn't have
    are left out.
    under_dots: names of layers to keep under the others, lowest last.
    """
    layers = named_layers(map_object)
    unlisted = set(layers) - {name for *_, items in categories for name, _ in items}
    if unlisted:
        raise ValueError(f'Layers missing from the legend, so nobody could turn them on or off: {unlisted}')
    groups = [(*heading, [item for item in items if item[0] in layers]) for *heading, items in categories]
    body = ''.join(category_html(*group) for group in groups if group[-1])

    root = map_object.get_root()
    fonts = ''.join(f'<link rel="stylesheet" href="{url}">' for url in FONT_URLS)
    root.header.add_child(folium.Element(f'{fonts}<style>{CSS}</style>'))
    root.html.add_child(folium.Element(
        '<button id="legend-open" class="legend-open" type="button" hidden>Legend</button>'
        '<aside id="legend" class="legend-panel" aria-label="Legend">'
        '<div class="legend-top"><h2 class="legend-title">Legend</h2>'
        '<button id="legend-close" class="legend-close" type="button" aria-label="Close legend">&times;</button></div>'
        f'<div class="legend-body">{body}</div></aside>'))
    root.script.add_child(folium.Element(
        SCRIPT.replace('MAP', map_object.get_name(), 1)
        .replace('LAYERS', script_object(layers), 1)
        .replace('UNDER_DOTS', json.dumps([name for name in under_dots if name in layers]), 1)))
