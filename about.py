"""What visitors need to know about the map: its title, and an "About this map" window that says
what the map can't tell them, where its data comes from, and how to download it.

Update the dates in HTML when the data in data/ is replaced. It uses the fonts that legend.py loads.
"""
import folium

TITLE = "Reusing Jackson's Blighted Lots"
DESCRIPTION = ('A map of blighted lots in Jackson, Mississippi, with a suggested reuse for each: '
               'parks, flood control, housing, or growing food.')

CSS = """
/* Sits under the zoom buttons and matches them. */
.about-open{position:fixed;left:10px;top:84px;z-index:999;box-sizing:border-box;width:34px;height:34px;padding:0;
  background:#fff;background-clip:padding-box;border:2px solid rgba(0,0,0,.2);border-radius:4px;color:#333;font-size:14px}
.about-open:hover{background-color:#f4f4f4}
.about{width:min(560px,calc(100vw - 24px));max-height:calc(100vh - 32px);margin:auto;padding:0;overflow:auto;border:0;
  border-radius:10px;font:400 13px/1.5 Poppins,system-ui,sans-serif;color:#183d63;box-shadow:0 18px 48px rgba(20,57,93,.3)}
.about::backdrop{background:rgba(7,40,74,.45)}
.about-top{position:sticky;top:0;display:flex;align-items:center;background:#073869;color:#fff}
.about-top h2{flex:1;margin:0;padding:14px 20px;font-size:16px;font-weight:500;line-height:1.5}
.about-top button{align-self:stretch;border:0;background:#005a9e;color:#fff;font-size:20px;padding:0 16px}
.about-body{padding:16px 20px 20px}
.about h3{margin:16px 0 4px;font-size:14px;font-weight:700;line-height:1.4;color:#122f55}
.about p{margin:0 0 8px}
.about ul{margin:0;padding-left:18px}
.about li{margin:0 0 5px}
.about a{color:#005a9e;text-decoration:underline}
.about .about-download{display:inline-block;margin:2px 0 8px;padding:9px 14px;border-radius:5px;background:#087dd0;
  color:#fff;font-weight:700;text-decoration:none}
.about-open:focus-visible,.about a:focus-visible{outline:2px solid #168bd2;outline-offset:2px}
.about-top button:focus-visible{outline:2px solid #fff;outline-offset:-5px}
"""

HTML = f"""
<button id="about-open" class="about-open" type="button" title="About this map" aria-label="About this map">
  <i class="fa-solid fa-info" aria-hidden="true"></i></button>
<dialog id="about" class="about" aria-labelledby="about-title">
  <div class="about-top"><h2 id="about-title">{TITLE}</h2>
    <button id="about-close" type="button" aria-label="Close">&times;</button></div>
  <div class="about-body">
    <p>This map suggests a new use for blighted lots in Jackson, Mississippi: parks, flood control,
      housing, or growing food. Click a lot to see the suggestion and the reason for it.</p>

    <h3>Before you rely on it</h3>
    <ul>
      <li><strong>These are suggestions, not decisions.</strong> The City of Jackson does not run this map,
        and a suggestion does not mean a lot is for sale or that anything is planned there.</li>
      <li><strong>Brownfield labels are not site assessments.</strong> They come from public records, and
        no soil was tested. &ldquo;Possible&rdquo; and &ldquo;likely&rdquo; mean that a lot&rsquo;s
        records or a nearby site suggest pollution. &ldquo;Confirmed&rdquo; means that EPA has a brownfield
        on record at that address, which may have been cleaned up since. A lot that is not flagged
        could still be polluted.</li>
      <li><strong>Flooding is estimated.</strong> Flow paths come from elevation data and leave out storm
        drains. For official flood zones, use
        <a href="https://msc.fema.gov/portal/search?AddressQuery=Jackson%20MS" target="_blank" rel="noopener">FEMA&rsquo;s
        flood maps</a>.</li>
      <li><strong>Records can be wrong or out of date.</strong> Visit a lot and check with the city before
        making plans for it.</li>
    </ul>

    <h3>Download the data</h3>
    <p>The spreadsheet has one row for each blight case, with its suggested use and the facts behind it.</p>
    <a class="about-download" href="data/lot_reuses.csv" download>Download the lots (CSV, 2 MB)</a>

    <h3>Where the data comes from</h3>
    <ul>
      <li>Blighted lots: City of Jackson
        <a href="https://jacksonms.gov/government/city-departments/planning-and-development/blightaction/"
        target="_blank" rel="noopener">Blight Action Dashboard</a>, November 2026</li>
      <li>Drainage reports: 311 requests, January 2024 to July 2025</li>
      <li>Parcels, zoning, streets, and flood zones: City of Jackson layers hosted by the Central Mississippi
        Planning and Development District, December 2026</li>
      <li>Brownfields on record: EPA, December 2026</li>
      <li>Elevation: U.S. Geological Survey. Population: 2020 Census</li>
      <li>Schools, houses of worship, and parks: OpenStreetMap. Parks also come from city records</li>
    </ul>

    <h3>Questions and corrections</h3>
    <p>See something wrong?
      <a href="https://github.com/HMKing2006/JacksonRecoveryMap/issues" target="_blank" rel="noopener">Report
      it on GitHub</a>, where the code is also posted.</p>
  </div>
</dialog>
"""

SCRIPT = """
window.addEventListener('load', () => {
    const about = document.getElementById('about');
    document.getElementById('about-open').addEventListener('click', () => about.showModal());
    document.getElementById('about-close').addEventListener('click', () => about.close());
    // The window's contents cover all of it, so a click on the dialog itself is a click outside.
    about.addEventListener('click', event => { if (event.target === about) about.close(); });
});
"""


def add_about(map_object):
    """Give the page its title, the summary that shared links show, and the About window."""
    root = map_object.get_root()
    root.title = TITLE
    root.header.add_child(folium.Element(
        f'<meta name="description" content="{DESCRIPTION}">'
        f'<meta property="og:title" content="{TITLE}">'
        f'<meta property="og:description" content="{DESCRIPTION}">'
        f'<style>{CSS}</style>'))
    root.html.add_child(folium.Element(HTML))
    root.script.add_child(folium.Element(SCRIPT))
