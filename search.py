"""The map's search bar: finds a blighted lot by address, parcel, ward, ZIP, or case number.

Styled after the search bar on the City of Jackson's Blight Action Dashboard:
https://jacksonms.gov/government/city-departments/planning-and-development/blightaction/
It uses the fonts that legend.py loads.
"""
import json

import folium

from legend import named_layers, script_object

# Details that each lot carries for searching, but that its popup doesn't show.
SEARCH_ONLY = {'Case number', 'Ward', 'ZIP'}

CSS = """
/* Centered in the window (345px is half the bar), but never left of 414px, just past the legend panel. */
.search{position:fixed;left:max(414px,calc(50% - 345px));top:16px;z-index:1001;width:min(690px,calc(100% - 430px));
  font-family:Poppins,system-ui,sans-serif}
.search-bar{display:flex;margin:0;overflow:hidden;background:#fff;border:1px solid #bfd0df;border-radius:9px;
  box-shadow:0 8px 24px rgba(10,45,75,.18)}
.search-bar:focus-within{border-color:#087dd0;box-shadow:0 0 0 2px rgba(8,125,208,.35),0 8px 24px rgba(10,45,75,.18)}
.search-bar input{flex:1;min-width:0;border:0;outline:0;padding:13px 16px;font-size:14px;line-height:22px;color:#17395f}
.search-bar input::placeholder{color:#5f6f7f;opacity:1;text-overflow:ellipsis}
.search-bar button{border:0;border-radius:5px;padding:0 18px;background:#087dd0;color:#fff;font-size:15px;font-weight:700}
.search-bar .search-clear{padding:0 13px;background:#eef5fa;color:#425e79;font-size:20px}
.search-bar button:focus-visible{outline:2px solid #073869;outline-offset:-4px}
.search-results{max-height:min(300px,60vh);margin-top:2px;overflow:auto;background:#0d4f89;
  border:1px solid #0a3d6d;border-radius:9px;box-shadow:0 18px 48px rgba(20,57,93,.16)}
.search-results[hidden],.search-note[hidden]{display:none}
.search-result{display:block;width:100%;padding:11px 13px;border:0;border-bottom:1px solid rgba(255,255,255,.15);
  background:none;text-align:left;color:#fff}
.search-result:hover,.search-result:focus-visible{background:#0a3d6d}
.search-result:focus-visible{outline:2px solid #fff;outline-offset:-3px}
.search-result strong{display:block;font-size:13px;font-weight:700}
.search-result small{display:block;margin-top:3px;font-size:11px;color:#d7e6f5}
.search-note{margin:0;padding:11px 13px;font-size:12px;color:#d7e6f5}
@media(max-width:700px){
  .search{left:56px;right:12px;top:12px;width:auto}
  .search-bar input{font-size:16px}  /* iPhones zoom the page in on anything smaller */
  .search-bar button{padding:0 12px}
}
"""

HTML = """
<div class="search">
  <form class="search-bar" id="search" role="search">
    <input id="search-input" type="text" autocomplete="off" enterkeyhint="search"
      aria-label="Search address, street, parcel, ward, ZIP or case number"
      placeholder="Search address, street, parcel, ZIP or case number">
    <button type="submit">Search</button>
    <button type="button" id="search-clear" class="search-clear" aria-label="Clear search">&times;</button>
  </form>
  <div id="search-results" class="search-results" hidden>
    <div id="search-list"></div>
    <p id="search-note" class="search-note" role="status"></p>
  </div>
</div>
"""

# Runs once the map is ready. LAYERS maps each layer name to its Leaflet layer.
SCRIPT = """
window.addEventListener('load', () => {
    const map = MAP, layers = LAYERS, skipLayers = SKIP_LAYERS;
    const MOST_SHOWN = 50, LOT_ZOOM = 17;
    const input = document.getElementById('search-input'), results = document.getElementById('search-results');
    const list = document.getElementById('search-list'), note = document.getElementById('search-note');

    // The city's list abbreviates these, though not always.
    const SHORT_FORMS = {street: 'st', road: 'rd', avenue: 'ave', boulevard: 'blvd', drive: 'dr', lane: 'ln',
        court: 'ct', circle: 'cir', cr: 'cir', place: 'pl', parkway: 'pkwy', highway: 'hwy', trail: 'trl',
        terrace: 'ter', cove: 'cv', north: 'n', south: 's', east: 'e', west: 'w', mississippi: 'ms'};
    const SHORTENED = Object.entries(SHORT_FORMS).flat();

    // Split text into words written one way, so "1018 AME Logan Street" finds "1018 A.M.E LOGAN ST".
    // Parcel and case numbers keep their hyphens, and "ward 5" becomes one word, so neither is mistaken
    // for a street number.
    function toWords(text) {
        return text.toLowerCase().replace(/,/g, ' ').replace(/[^a-z0-9 -]/g, '').replace(/\\bward +(\\d)/g, 'ward-$1')
            .split(/\\s+/).filter(Boolean).map(word => SHORT_FORMS[word] || word);
    }

    const lots = [];
    for (const [layerName, layer] of Object.entries(layers)) {
        if (skipLayers.includes(layerName)) continue;
        layer.eachLayer(marker => {
            const details = marker.feature.properties;
            if (!details['Case number']) return;  // not a blighted lot
            const use = details['Suggested use'].replace('None yet', 'No suggested use yet');
            const ward = details.Ward === '—' ? '' : `Ward ${details.Ward}`;
            lots.push({marker, layerName, address: details.Address,
                summary: [details['Case number'], ward, use].filter(Boolean).join(' · '),
                words: toWords([details.Address, details.Parcel, details['Case number'], ward, details.ZIP,
                                'Jackson MS'].join(' '))});  // some addresses are cut off before the city
        });
    }
    lots.sort((a, b) => a.address.localeCompare(b.address, 'en', {numeric: true}));

    // True if the words are the same but for one letter added, dropped, or changed.
    function oneLetterOff(a, b) {
        const shorter = Math.min(a.length, b.length);
        let start = 0, end = 0;
        while (start < shorter && a[start] === b[start]) start++;
        while (end < shorter - start && a[a.length - 1 - end] === b[b.length - 1 - end]) end++;
        return Math.max(a.length, b.length) - start - end <= 1;
    }

    // Lots where every word of the query starts some word of the lot, whole-word matches first.
    // If there are none, allow a wrong letter in longer words, and a wrong or half-typed street type.
    function findLots(query) {
        const words = toWords(query);
        if (!words.length) return [];
        const starts = (lot, word) => lot.words.some(other => other.startsWith(word));
        const wholeWords = lot => words.filter(word => lot.words.includes(word)).length;
        const exact = lots.filter(lot => words.every(word => starts(lot, word)));
        if (exact.length) return exact.sort((a, b) => wholeWords(b) - wholeWords(a));

        const isStreetType = word => SHORTENED.some(form => form.startsWith(word));
        const close = (lot, word) => starts(lot, word)
            || /^[a-z]{5,}$/.test(word) && lot.words.some(other => oneLetterOff(word, other));
        const telling = words.filter(word => !isStreetType(word));
        return telling.length ? lots.filter(lot => telling.every(word => close(lot, word))) : [];
    }

    function showResults() {
        const found = findLots(input.value);
        // Addresses and other details were already escaped in map.py.
        list.innerHTML = found.slice(0, MOST_SHOWN).map(lot => '<button type="button" class="search-result">'
            + `<strong>${lot.address}</strong><small>${lot.summary}</small></button>`).join('');
        [...list.children].forEach((button, index) => button.addEventListener('click', () => {
            input.value = button.querySelector('strong').textContent;
            goToLot(found[index]);
        }));
        note.textContent = !found.length ? 'No blighted lots found. Try an address, parcel, ZIP, ward or case number.'
            : found.length > MOST_SHOWN ? `Showing ${MOST_SHOWN} of ${found.length.toLocaleString()} lots. Type more to narrow the list.`
            : '';
        note.hidden = !note.textContent;
        results.hidden = false;
        results.scrollTop = 0;
        return found;
    }

    let chosen = null;
    function goToLot(lot) {
        chosen = lot;
        results.hidden = true;
        input.blur();  // puts away a phone's keyboard
        // Turn the lot's layer on through the legend, so its checkboxes stay right.
        const box = document.querySelector(`[data-layer="${lot.layerName}"]`);
        if (!box.checked) box.click();
        map.stop();
        map.closePopup();
        const latlng = lot.marker.getLatLng();
        // Popups belong to the whole layer, so pass it a click on this marker instead of calling openPopup.
        map.once('moveend', () => { if (chosen === lot) lot.marker.fire('click', {latlng}, true); });
        map.flyTo(latlng, Math.max(map.getZoom(), LOT_ZOOM), {duration: 0.7});
    }

    function showResultsWhenTyped() {
        if (input.value.trim().length >= 3) showResults();
        else results.hidden = true;
    }
    input.addEventListener('input', showResultsWhenTyped);
    input.addEventListener('focus', showResultsWhenTyped);
    document.getElementById('search').addEventListener('submit', event => {
        event.preventDefault();
        if (!input.value.trim()) return;
        const found = showResults();
        if (found.length === 1) goToLot(found[0]);
    });
    document.getElementById('search-clear').addEventListener('click', () => {
        chosen = null;
        input.value = '';
        results.hidden = true;
        map.closePopup();
        input.focus();
    });
    const search = document.querySelector('.search');
    search.addEventListener('keydown', event => { if (event.key === 'Escape') results.hidden = true; });
    document.addEventListener('click', event => { if (!search.contains(event.target)) results.hidden = true; });
});
"""


def add_search(map_object, skip_layers):
    """Add the search bar. Add it after the legend, which it uses to turn a found lot's layer on.

    It finds every marker whose details include a case number.
    skip_layers: names of layers that mark lots a second time, such as the brownfield rings.
    """
    root = map_object.get_root()
    root.header.add_child(folium.Element(f'<style>{CSS}</style>'))
    root.html.add_child(folium.Element(HTML))
    root.script.add_child(folium.Element(
        SCRIPT.replace('MAP', map_object.get_name(), 1)
        .replace('SKIP_LAYERS', json.dumps(skip_layers), 1)
        .replace('LAYERS', script_object(named_layers(map_object)), 1)))
