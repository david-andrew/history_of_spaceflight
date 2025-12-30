import io
import json
import time
from datetime import datetime

import pandas as pd
import requests
from astroquery.jplhorizons import Horizons

# --- CONSTANTS ---
START_DATE = '1957-10-01'
END_DATE = '2026-01-01'
STEP_SIZE = '10d' # Daily for planets might be too much data, 10d is ~2500 points
MISSION_STEP_SIZE = '5d' 

# Horizons IDs
# Sun is @sun or 10. Coordinates will be relative to Sun (@sun).
PLANETS = {
    'Mercury': '199',
    'Venus': '299',
    'Earth': '399',
    'Mars': '499',
    'Jupiter': '599',
    'Saturn': '699',
    'Uranus': '799',
    'Neptune': '899',
    'Pluto': '999',
    'Moon': '301'
}

MOONS = {
    # Mars
    'Phobos': {'id': '401', 'parent': 'Mars'},
    'Deimos': {'id': '402', 'parent': 'Mars'},
    # Jupiter (Galilean moons)
    'Io': {'id': '501', 'parent': 'Jupiter'},
    'Europa': {'id': '502', 'parent': 'Jupiter'},
    'Ganymede': {'id': '503', 'parent': 'Jupiter'},
    'Callisto': {'id': '504', 'parent': 'Jupiter'},
    # Saturn
    'Enceladus': {'id': '602', 'parent': 'Saturn'},
    'Titan': {'id': '606', 'parent': 'Saturn'},
    'Rhea': {'id': '605', 'parent': 'Saturn'},
}

SMALL_BODIES = {
    # Visited and/or high-interest small bodies
    '1 Ceres': {'id': 'Ceres'},
    '4 Vesta': {'id': 'Vesta'},
    '433 Eros': {'id': 'Eros'},
    '101955 Bennu': {'id': 'Bennu'},
    '162173 Ryugu': {'id': 'Ryugu'},
    '25143 Itokawa': {'id': 'Itokawa'},
    # Horizons smallbody name lookup is finicky; keep 67P out until we pin an unambiguous ID
}

MISSIONS = {
    'Voyager 1': '-31',
    'Voyager 2': '-32',
    'New Horizons': '-98',
    'Cassini': '-82',
    'Galileo': '-77',
    'Pioneer 10': '-23',
    'Pioneer 11': '-24',
    'Juno': '-61',
    'Perseverance': '-168'
}

MISSION_STARTS = {
    'Voyager 1': '1977-09-07',
    'Voyager 2': '1977-08-22',
    'New Horizons': '2006-01-21',
    'Cassini': '1997-10-17',
    'Galileo': '1989-10-20',
    'Pioneer 10': '1972-03-04',
    'Pioneer 11': '1973-04-08',
    'Juno': '2011-08-07',
    'Perseverance': '2020-08-01'
}

MISSION_ENDS = {
    'Cassini': '2017-09-15',
    'Galileo': '2003-09-21',
    'Pioneer 10': '2003-01-23',
    'Pioneer 11': '1995-09-30'
}

# Approx radii (km) for rendering scale/labels. Keep small bodies visible later in frontend.
BODY_RADII_KM = {
    'Sun': 696340,
    'Mercury': 2439.7,
    'Venus': 6051.8,
    'Earth': 6371.0,
    'Moon': 1737.4,
    'Mars': 3389.5,
    'Jupiter': 69911.0,
    'Saturn': 58232.0,
    'Uranus': 25362.0,
    'Neptune': 24622.0,
    'Pluto': 1188.3,
    'Phobos': 11.1,
    'Deimos': 6.2,
    'Io': 1821.6,
    'Europa': 1560.8,
    'Ganymede': 2634.1,
    'Callisto': 2410.3,
    'Titan': 2574.7,
    'Enceladus': 252.1,
    'Rhea': 763.8,
    '1 Ceres': 469.7,
    '4 Vesta': 262.7,
    '433 Eros': 8.4,
    '101955 Bennu': 0.245,
    '162173 Ryugu': 0.435,
    '25143 Itokawa': 0.167,
    '67P/Churyumov-Gerasimenko': 2.0,
}

# --- HELPERS ---

def fetch_wiki_image(query):
    """
    Search Wikipedia for the query and return the thumbnail URL.
    """
    try:
        # 1. Search for the page
        search_url = "https://en.wikipedia.org/w/api.php"
        params = {
            "action": "query",
            "list": "search",
            "srsearch": query,
            "format": "json"
        }
        r = requests.get(search_url, params=params, headers={'User-Agent': 'SpaceflightSim/1.0'})
        data = r.json()
        if not data['query']['search']:
            return None
        title = data['query']['search'][0]['title']

        # 2. Get page info and main image
        details_url = "https://en.wikipedia.org/w/api.php"
        params = {
            "action": "query",
            "titles": title,
            "prop": "pageimages|extracts",
            "pithumbsize": 300,
            "exintro": True,
            "explaintext": True,
            "format": "json"
        }
        r = requests.get(details_url, params=params, headers={'User-Agent': 'SpaceflightSim/1.0'})
        pages = r.json()['query']['pages']
        page = next(iter(pages.values()))
        
        image_url = page.get('thumbnail', {}).get('source')
        extract = page.get('extract', '') or ''
        description = (extract[:200] + "...") if extract else None
        return {"imageUrl": image_url, "description": description}
    except Exception as e:
        print(f"Error fetching wiki for {query}: {e}")
        return None

def fetch_horizons_trajectory(target_id, start_date, end_date, step, location='@sun', id_type=None):
    """
    Fetch ephemeris data from JPL Horizons.
    Returns a list of {t: timestamp, p: [x, y, z]}
    Units: AU (distance), converted to km? No, keep in AU or convert to km.
    Simulation uses km. Horizons default is AU. 1 AU = 149,597,870.7 km.
    Let's convert to simplified units for the visualization?
    The current sim uses km (Earth radius 6371). Solar system is HUGE.
    We'll store in km.
    """
    print(f"Fetching Horizons data for {target_id}...")
    try:
        kwargs = {}
        if id_type:
            kwargs['id_type'] = id_type
        obj = Horizons(
            id=target_id,
            location=location,
            epochs={'start': start_date, 'stop': end_date, 'step': step},
            **kwargs,
        )
        eph = obj.vectors()
        
        trajectory = []
        # 'x', 'y', 'z' are in AU. Convert to km.
        AU_TO_KM = 149597870.7
        
        # Convert pandas/astropy table to list of dicts
        # eph columns: 'datetime_str', 'x', 'y', 'z'
        # dates are usually YYYY-MMM-DD HH:MM:SS.sss
        
        for row in eph:
            # Parse date using astropy's datetime_str or similar
            dt_str = row['datetime_str'] 
            # Format: 'A.D. 1957-Oct-01 00:00:00.0000'
            # Simplify date parsing
            try:
                # Remove 'A.D. ' prefix if present
                clean_dt = dt_str.replace('A.D. ', '')
                dt = datetime.strptime(clean_dt.split('.')[0], '%Y-%b-%d %H:%M:%S')
                ts = dt.timestamp() * 1000 # ms
            except:
                continue
                
            trajectory.append({
                'ts': ts,
                'pos': [
                    float(row['x']) * AU_TO_KM,
                    float(row['y']) * AU_TO_KM,
                    float(row['z']) * AU_TO_KM
                ],
                'vel': [
                    float(row['vx']) * AU_TO_KM / 86400, # AU/d -> km/s
                    float(row['vy']) * AU_TO_KM / 86400,
                    float(row['vz']) * AU_TO_KM / 86400
                ]
            })
        return trajectory
    except Exception as e:
        print(f"Failed to fetch {target_id}: {e}")
        return []

def get_earth_satellites():
    """
    Fetch and parse GCAT data for Earth satellites.
    """
    CATALOG_URL = "https://planet4589.org/space/gcat/tsv/cat/psatcat.tsv"
    headers = {'User-Agent': 'Mozilla/5.0'}
    
    print("Downloading GCAT...")
    response = requests.get(CATALOG_URL, headers=headers)
    df = pd.read_csv(io.StringIO(response.text), sep='\t', low_memory=False)
    df.columns = [c.strip().replace('#', '') for c in df.columns]

    processed_data = []

    def clean_date(date_str):
        try:
            date_str = str(date_str).split('?')[0].strip()
            if len(date_str) < 4 or date_str == '-': return None
            dt = pd.to_datetime(date_str)
            return dt.strftime('%Y-%m-%d')
        except:
            return None

    def clean_number(value):
        try:
            if pd.isna(value) or value == '-' or value == '':
                return 0.0
            return float(value)
        except:
            return 0.0

    print(f"Processing {len(df)} GCAT entries...")
    for _, row in df.iterrows():
        l_date = clean_date(row.get('LDate'))
        if not l_date: continue
        
        # Only include things with valid orbits or that are historically significant
        # To reduce size, maybe only include items with Apogee > 0 or specific types?
        # For now, keep the logic loose but safe.
        
        try:
            apogee = clean_number(row.get('UNApogee')) or clean_number(row.get('DispApo'))
            perigee = clean_number(row.get('UNPerigee')) or clean_number(row.get('DispPeri'))
            inc = clean_number(row.get('UNInc')) or clean_number(row.get('DispInc'))
            satcat = str(row.get('JCAT', '')) or str(row.get('Satcat', ''))
            
            # Simple filter: Must have some orbit info OR be very early (Sputnik)
            if (apogee == 0 and perigee == 0) and 'sputnik' not in str(row.get('Name')).lower():
                 continue

            processed_data.append({
                "id": satcat,
                "name": str(row.get('Name', 'Unknown')),
                "launch": l_date,
                "decay": clean_date(row.get('DDate')),
                "orbit": {
                    "inc": inc,
                    "perigee": perigee,
                    "apogee": apogee
                },
                "type": "satellite"
            })
        except:
            continue
            
    return processed_data

# --- MAIN ---

def main():
    final_data = {
        "solarSystem": {},
        "missions": [],
        "earthSatellites": []
    }

    # 1. Solar System Bodies (planets relative to Sun)
    final_data["solarSystem"]["Sun"] = {
        "name": "Sun",
        "type": "body",
        "kind": "star",
        "parent": None,
        "radius_km": BODY_RADII_KM["Sun"],
        "trajectory": [{"ts": datetime.fromisoformat(START_DATE).timestamp() * 1000, "pos": [0, 0, 0], "vel": [0, 0, 0]}],
        "info": fetch_wiki_image("Sun"),
    }

    for name, hid in PLANETS.items():
        traj = fetch_horizons_trajectory(hid, START_DATE, END_DATE, STEP_SIZE, location='@sun')
        info = fetch_wiki_image(name + " planet") if name != 'Moon' else fetch_wiki_image("Moon")
        final_data["solarSystem"][name] = {
            "name": name,
            "id": hid,
            "type": "body",
            "kind": "planet" if name not in {"Moon"} else "moon",
            "parent": "Sun",
            "radius_km": BODY_RADII_KM.get(name),
            "trajectory": traj,
            "info": info,
        }
        time.sleep(0.5) # Be nice to APIs

    # Moons relative to their parent planet
    for moon_name, moon in MOONS.items():
        parent = moon["parent"]
        parent_id = PLANETS[parent]
        traj = fetch_horizons_trajectory(moon["id"], START_DATE, END_DATE, STEP_SIZE, location=f"@{parent_id}")
        final_data["solarSystem"][moon_name] = {
            "name": moon_name,
            "id": moon["id"],
            "type": "body",
            "kind": "moon",
            "parent": parent,
            "radius_km": BODY_RADII_KM.get(moon_name),
            "trajectory": traj,
            "info": fetch_wiki_image(moon_name + " moon"),
        }
        time.sleep(0.5)

    # Selected asteroids/comets (heliocentric)
    for body_name, body in SMALL_BODIES.items():
        traj = fetch_horizons_trajectory(body["id"], START_DATE, END_DATE, STEP_SIZE, location='@sun', id_type='smallbody')
        final_data["solarSystem"][body_name] = {
            "name": body_name,
            "id": body["id"],
            "type": "body",
            "kind": "smallbody",
            "parent": "Sun",
            "radius_km": BODY_RADII_KM.get(body_name),
            "trajectory": traj,
            "info": fetch_wiki_image(body_name),
        }
        time.sleep(0.5)

    # 2. Missions
    for name, hid in MISSIONS.items():
        start_date = MISSION_STARTS.get(name, START_DATE)
        end_date = MISSION_ENDS.get(name, END_DATE)
        traj = fetch_horizons_trajectory(hid, start_date, end_date, MISSION_STEP_SIZE)
        if not traj: continue
        
        # Determine launch date from first trajectory point
        launch_ts = traj[0]['ts']
        launch_date = datetime.fromtimestamp(launch_ts/1000).strftime('%Y-%m-%d')
        
        info = fetch_wiki_image(name + " spacecraft")
        
        final_data["missions"].append({
            "name": name,
            "id": hid,
            "trajectory": traj,
            "info": info,
            "launch": launch_date,
            "type": "mission"
        })
        time.sleep(0.5)

    # 3. Earth Satellites
    final_data["earthSatellites"] = get_earth_satellites()

    # Save
    with open('spacecraft_data.json', 'w') as f:
        json.dump(final_data, f)
    
    print("Done! Data saved to spacecraft_data.json")

if __name__ == "__main__":
    main()
