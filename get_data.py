import pandas as pd
import requests
import json
import io

def download_and_process_space_data():
    print("Downloading Jonathan McDowell's GCAT SatCat...")
    
    # URL for the TSV (Tab Separated Values) Master Satellite Catalog
    # This file contains launch/decay dates and orbital params for 50k+ objects
    url = "https://planet4589.org/space/gcat/data/cat/satcat.tsv"
    
    response = requests.get(url)
    if response.status_code != 200:
        print("Failed to download data.")
        return

    # Parse the TSV. Note: GCAT uses a specific fixed-width-like TSV format
    # We read it into a DataFrame, skipping the header documentation lines
    df = pd.read_csv(io.StringIO(response.text), sep='\t', low_memory=False)

    # Clean up column names (GCAT sometimes has leading # or spaces)
    df.columns = [c.strip().replace('#', '') for c in df.columns]

    processed_data = []

    print(f"Processing {len(df)} entries...")
    
    for _, row in df.iterrows():
        # Filter for Payloads (P) and ignore debris/stages (R/D) if you want a cleaner list
        # Remove this check if you want EVERY piece of space junk ever
        if str(row.get('Type')) != 'P': 
            continue

        # Extract core fields
        # Note: Column names in GCAT: Satcat (NORAD ID), LDate (Launch), DDate (Decay)
        name = str(row.get('Name', 'Unknown'))
        norad_id = str(row.get('Satcat', ''))
        launch_date = str(row.get('LDate', ''))
        decay_date = str(row.get('DDate', ''))
        
        # Orbital parameters for drawing the trajectory trail
        try:
            inc = float(row.get('Inc', 0))
            perigee = float(row.get('Perigee', 0))
            apogee = float(row.get('Apogee', 0))
        except:
            inc, perigee, apogee = 0, 0, 0

        # Only add if it has a valid launch date
        if launch_date and launch_date != '-':
            processed_data.append({
                "id": norad_id,
                "name": name,
                "launch": launch_date,
                "decay": decay_date if decay_date != '-' else None,
                "orbit": {
                    "inclination": inc,
                    "perigee": perigee,
                    "apogee": apogee
                },
                # Placeholder for image - you'd fetch this from Launch Library 2 API later
                "image": f"https://images.nasa.gov/placeholder.jpg" 
            })

    # Save to JSON for your Three.js app
    with open('spacecraft_data.json', 'w') as f:
        json.dump(processed_data, f, indent=2)

    print(f"Success! {len(processed_data)} spacecraft exported to spacecraft_data.json")

if __name__ == "__main__":
    download_and_process_space_data()