"""What visitors need to know about the map: its title, and an "About this map" window with a data
download, the data sources, how each lot's use was chosen, and a contact.

Update the dates in HTML when the data in data/ is replaced, and the list of uses when the rules in
map.suggested_uses change. It uses the fonts that legend.py loads.
"""
import folium

from settings import (MAX_FLOW_DISTANCE_M, MAX_HOUSING_SLOPE_PERCENT, MIN_EFFECTIVE_DRAINAGE_RATIO,
                      MIN_HOUSING_LOT_SQFT, MIN_POND_ACRES, PRIORITY_PARK_COUNT)

FEET_PER_METER = 3.28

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
.about ul,.about ol{margin:0 0 8px;padding-left:18px}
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
    <p>This is a student project to reimagine Jackson&rsquo;s blighted lots. Click a lot on the map to see a
      suggested new use and the reason for it. These are ideas, not City of Jackson plans.</p>
    <a class="about-download" href="data/lot_reuses.csv" download>Download the lots (CSV, 2 MB)</a>

    <h3>Data sources</h3>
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

    <h3>How each lot&rsquo;s use was chosen</h3>
    <p>Each lot gets the first use on this list that fits:</p>
    <ol>
      <li><strong>Park:</strong> the {PRIORITY_PARK_COUNT} sites that bring a park within a 10 minute walk of the
        most people who don&rsquo;t have one. The lot must have no building on record and suitable zoning.</li>
      <li><strong>Flood control:</strong> lots in a FEMA flood zone are suggested for floodplain restoration. Other
        lots qualify if they are in a cluster of drainage reports, or drain into a cluster or flood zone within
        about {MAX_FLOW_DISTANCE_M * FEET_PER_METER:,.0f} feet, and receive at least
        {MIN_EFFECTIVE_DRAINAGE_RATIO} times as much runoff as the rain that falls on them. Those of
        {MIN_POND_ACRES} acres or more get a pond, and smaller ones a rain garden or bioswale.</li>
      <li><strong>Housing:</strong> lots zoned for homes, outside FEMA flood zones, with a slope of
        {MAX_HOUSING_SLOPE_PERCENT}% or less, at least {MIN_HOUSING_LOT_SQFT:,} square feet, and within a
        10 minute walk of an existing or suggested park.</li>
      <li><strong>Pocket park:</strong> lots that pass every housing test but are too small for a house.</li>
      <li><strong>Growing food:</strong> other lots where zoning allows it. Growing is indoors on commercial,
        industrial, and some mixed use land, and on likely or confirmed brownfields.</li>
    </ol>
    <p>Brownfield labels come from past uses in public records and from EPA&rsquo;s list of sites. No soil was
      tested, so test a lot before reusing it.</p>

    <h3>Contact</h3>
    <p><a href="mailto:hking16@jh.edu">hking16@jh.edu</a></p>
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
