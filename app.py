import os
import json
import math
import requests
import sys
import traceback
from datetime import datetime, timedelta
from flask import Flask, request, jsonify, render_template
from flask_cors import CORS
import pytz

try:
    import swisseph as swe
except ImportError:
    print("ERROR: swisseph not installed. Install with: pip install pyswisseph")
    sys.exit(1)

app = Flask(__name__, template_folder='templates', static_folder='static')
CORS(app)

# =============== LOGGING ===============
import logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s [%(levelname)s] %(message)s',
    stream=sys.stdout
)
logger = logging.getLogger(__name__)

# =============== CONSTANTS ===============
ZODIAC_SIGNS = [
    "Aries", "Taurus", "Gemini", "Cancer", "Leo", "Virgo",
    "Libra", "Scorpio", "Sagittarius", "Capricorn", "Aquarius", "Pisces"
]

NAKSHATRAS = [
    "Ashwini", "Bharani", "Krittika", "Rohini", "Mrigashira", "Ardra",
    "Punarvasu", "Pushya", "Ashlesha", "Magha", "Purva Phalguni", "Uttara Phalguni",
    "Hasta", "Chitra", "Swati", "Vishakha", "Anuradha", "Jyeshtha",
    "Moola", "Purva Ashadha", "Uttara Ashadha", "Shravana", "Dhanishtha", "Shatabhisha",
    "Purva Bhadrapada", "Uttara Bhadrapada", "Revati"
]

NAKSHATRA_LORDS = [
    "Ketu", "Venus", "Sun", "Moon", "Mars", "Rahu", "Jupiter", "Saturn", "Mercury",
    "Ketu", "Venus", "Sun", "Moon", "Mars", "Rahu", "Jupiter", "Saturn", "Mercury",
    "Ketu", "Venus", "Sun", "Moon", "Mars", "Rahu", "Jupiter", "Saturn", "Mercury"
]

PLANETS = ["Sun", "Moon", "Mars", "Mercury", "Jupiter", "Venus", "Saturn", "Rahu", "Ketu"]
PLANET_IDS = [swe.SUN, swe.MOON, swe.MARS, swe.MERCURY, swe.JUPITER, swe.VENUS, swe.SATURN, swe.TRUE_NODE, swe.TRUE_NODE]

PLANET_SYMBOLS = {
    "Sun": "☉", "Moon": "☽", "Mars": "♂", "Mercury": "☿",
    "Jupiter": "♃", "Venus": "♀", "Saturn": "♄", "Rahu": "☊", "Ketu": "☋"
}

EXALTATION = {
    "Sun": (1, 10), "Moon": (2, 3), "Mars": (10, 28), "Mercury": (6, 15),
    "Jupiter": (4, 5), "Venus": (11, 27), "Saturn": (7, 20)
}

DEBILITATION = {
    "Sun": (7, 10), "Moon": (8, 3), "Mars": (4, 28), "Mercury": (12, 15),
    "Jupiter": (10, 5), "Venus": (5, 27), "Saturn": (1, 20)
}

OWN_SIGNS = {
    "Sun": [5], "Moon": [4], "Mars": [1, 8], "Mercury": [3, 6],
    "Jupiter": [9, 12], "Venus": [2, 7], "Saturn": [10, 11]
}

MOOL_TRIKONA = {
    "Sun": (5, 0, 20), "Moon": (2, 3, 30), "Mars": (1, 0, 12), 
    "Mercury": (6, 16, 20), "Jupiter": (9, 0, 10), 
    "Venus": (7, 0, 15), "Saturn": (11, 0, 20)
}

DASHA_PERIODS = {
    "Sun": 6, "Moon": 10, "Mars": 7, "Mercury": 17, "Jupiter": 16,
    "Venus": 20, "Saturn": 19, "Rahu": 18, "Ketu": 7
}

DASHA_ORDER = ["Ketu", "Venus", "Sun", "Moon", "Mars", "Rahu", "Jupiter", "Saturn", "Mercury"]

HOUSE_MEANINGS = {
    1: "Self, personality, appearance, first impressions",
    2: "Wealth, family, speech, food",
    3: "Siblings, communication, short travels, courage",
    4: "Mother, home, property, emotions, inner peace",
    5: "Children, creativity, romance, intellect",
    6: "Health, enemies, debts, daily work",
    7: "Marriage, partnerships, public image",
    8: "Longevity, inheritance, transformation, secrets",
    9: "Father, luck, higher education, spirituality",
    10: "Career, public reputation, authority",
    11: "Gains, friends, dreams, aspirations",
    12: "Loss, isolation, spiritual practice, foreign lands"
}

# Planetary aspects (Vedic aspects)
ASPECTS = {
    "Sun": [7], "Moon": [7], "Mars": [4, 7, 8], "Mercury": [7],
    "Jupiter": [5, 7, 9], "Venus": [7], "Saturn": [3, 7, 10],
    "Rahu": [5, 7, 9], "Ketu": [5, 7, 9]
}

# =============== EPHEMERIS SETUP ===============
ephemeris_ready = False

def initialize_ephemeris():
    """Initialize Swiss Ephemeris using built-in data (no external files)"""
    global ephemeris_ready
    logger.info("🌙 Using SwissEph built-in ephemeris")
    try:
        # Test calculation with a known date
        test_jd = swe.julday(2000, 1, 1, 12.0)
        swe.set_sid_mode(swe.SIDM_LAHIRI, 0, 0)
        
        # Perform calculation and handle return value safely
        result = swe.calc_ut(test_jd, swe.SUN, swe.FLG_SIDEREAL)
        
        # Check if result is a tuple (expected) and extract longitude
        if isinstance(result, tuple) and len(result) >= 2:
            lon = result[1]   # longitude is the second element
            logger.info(f"✓ Built-in ephemeris working - Sun: {lon:.2f}°")
            ephemeris_ready = True
            return True
        else:
            logger.warning(f"Unexpected return type from calc_ut: {type(result)}")
            ephemeris_ready = False
            return False
    except Exception as e:
        logger.error(f"❌ Ephemeris initialization error: {e}")
        ephemeris_ready = False
        return False

# Run initialization
initialize_ephemeris()

# =============== HELPER FUNCTIONS ===============
def get_nakshatra(longitude):
    """Get Nakshatra from longitude"""
    try:
        idx = int(longitude // (360 / 27))
        nak_name = NAKSHATRAS[idx % 27]
        nak_lord = NAKSHATRA_LORDS[idx % 27]
        nak_pct = ((longitude % (360 / 27)) / (360 / 27)) * 100
        pada = int((nak_pct / 25)) + 1
        return nak_name, round(nak_pct, 2), nak_lord, pada
    except Exception as e:
        logger.error(f"Error in get_nakshatra: {e}")
        return "Ashwini", 0, "Ketu", 1

def get_sign(deg):
    """Get zodiac sign from degree"""
    try:
        idx = int(deg // 30) % 12
        sign_name = ZODIAC_SIGNS[idx]
        return sign_name, idx
    except Exception as e:
        logger.error(f"Error in get_sign: {e}")
        return "Aries", 0

def get_planet_dignity(planet, sign_idx, degree):
    """Determine planet dignity (exalted, debilitated, own sign, moolatrikona, neutral)"""
    try:
        # Check exaltation
        if planet in EXALTATION:
            ex_sign, ex_deg = EXALTATION[planet]
            if sign_idx == ex_sign - 1:
                if abs(degree - ex_deg) < 2:
                    return "exalted"
        
        # Check debilitation
        if planet in DEBILITATION:
            deb_sign, deb_deg = DEBILITATION[planet]
            if sign_idx == deb_sign - 1:
                if abs(degree - deb_deg) < 2:
                    return "debilitated"
        
        # Check moolatrikona
        if planet in MOOL_TRIKONA:
            mt_sign, mt_start, mt_end = MOOL_TRIKONA[planet]
            if sign_idx == mt_sign - 1 and mt_start <= degree <= mt_end:
                return "moolatrikona"
        
        # Check own sign
        if planet in OWN_SIGNS:
            own_signs = [s - 1 for s in OWN_SIGNS[planet]]
            if sign_idx in own_signs:
                return "own_sign"
        
        return "neutral"
    except Exception as e:
        logger.error(f"Error in get_planet_dignity: {e}")
        return "neutral"

def compute_strength(planet, sign_idx, house_num, retrograde, dignity):
    """Compute planetary strength (0-100) with enhanced logic"""
    try:
        strength = 50
        
        # Dignity bonuses
        if dignity == "exalted":
            strength += 25
        elif dignity == "moolatrikona":
            strength += 20
        elif dignity == "own_sign":
            strength += 15
        elif dignity == "debilitated":
            strength -= 20
        
        # House bonuses (Kendra and Trikona houses)
        if house_num in [1, 4, 7, 10]:  # Kendra (Angular)
            strength += 15
        elif house_num in [5, 9]:  # Trikona (Trinal)
            strength += 12
        elif house_num in [11]:  # Upachaya
            strength += 8
        elif house_num in [6, 8, 12]:  # Dusthana
            strength -= 12
        
        # Retrograde consideration
        if retrograde:
            if planet in ["Jupiter", "Saturn", "Mars"]:
                strength += 10
            else:
                strength += 5
        
        # Natural benefic/malefic
        if planet in ["Jupiter", "Venus", "Moon"]:
            strength += 5
        elif planet in ["Saturn", "Mars", "Rahu", "Ketu"]:
            strength -= 5
        
        return max(0, min(100, strength))
    except Exception as e:
        logger.error(f"Error in compute_strength: {e}")
        return 50

def functional_ben_mal(planet, asc_sign_idx):
    """Determine functional benefic or malefic"""
    try:
        sign_to_house = [(asc_sign_idx + i) % 12 for i in range(12)]
        owned = OWN_SIGNS.get(planet, [])
        owned_houses = [sign_to_house[sign - 1] for sign in owned if sign - 1 < len(sign_to_house)]
        
        if any(h in [6, 8, 12] for h in owned_houses):
            return "Malefic"
        elif any(h in [1, 4, 5, 7, 9, 10] for h in owned_houses):
            return "Benefic"
        return "Neutral"
    except Exception as e:
        logger.error(f"Error in functional_ben_mal: {e}")
        return "Neutral"

def check_combustion(planets_data):
    """Check if planets are combust (too close to Sun)"""
    sun_data = next((p for p in planets_data if p['name'] == 'Sun'), None)
    if not sun_data:
        return
    
    sun_long = sun_data['longitude']
    
    combustion_orbs = {
        "Moon": 12, "Mars": 17, "Mercury": 14, 
        "Jupiter": 11, "Venus": 10, "Saturn": 15
    }
    
    for planet in planets_data:
        if planet['name'] in combustion_orbs:
            diff = abs(planet['longitude'] - sun_long)
            if diff > 180:
                diff = 360 - diff
            
            if diff <= combustion_orbs[planet['name']]:
                planet['combust'] = True
                planet['combustion_degree'] = round(diff, 2)
            else:
                planet['combust'] = False

def calculate_aspects(planets_data):
    """Calculate planetary aspects between all planets"""
    aspects_list = []
    
    for i, planet1 in enumerate(planets_data):
        if planet1['name'] in ASPECTS:
            aspect_houses = ASPECTS[planet1['name']]
            p1_house = planet1['house']
            
            for planet2 in planets_data:
                if planet1['name'] != planet2['name']:
                    p2_house = planet2['house']
                    
                    # Calculate house difference
                    house_diff = (p2_house - p1_house) % 12
                    if house_diff == 0:
                        house_diff = 12
                    
                    if house_diff in aspect_houses:
                        aspect_type = "Full" if house_diff == 7 else "Special"
                        strength = "Strong" if planet1['strength'] > 70 else "Moderate" if planet1['strength'] > 50 else "Weak"
                        
                        aspects_list.append({
                            "from": planet1['name'],
                            "to": planet2['name'],
                            "type": aspect_type,
                            "house_distance": house_diff,
                            "strength": strength,
                            "benefic": planet1.get('functional_benefic_malefic', 'Neutral')
                        })
    
    return aspects_list

def detect_yogas(planets, asc_sign, moon_sign):
    """Detect auspicious and inauspicious yogas - ENHANCED VERSION"""
    yogas = []
    try:
        # Get planet positions for easy lookup
        planet_dict = {p['name']: p for p in planets}
        
        # === GAJA KESARI YOGA ===
        jup = planet_dict.get('Jupiter')
        moon = planet_dict.get('Moon')
        if jup and moon:
            house_diff = abs(jup['house'] - moon['house'])
            if house_diff in [1, 4, 7, 10] or house_diff == 0:
                yogas.append({
                    "name": "Gaja Kesari Yoga",
                    "description": "Jupiter-Moon combination bringing wisdom, wealth & prosperity",
                    "strength": "Strong" if jup['strength'] > 60 and moon['strength'] > 60 else "Moderate",
                    "effects": "Enhanced intelligence, good reputation, financial gains, respected in society"
                })
        
        # === DHANA YOGA (Wealth) ===
        strong_in_wealth = [p for p in planets if p['house'] in [2, 11] and p['strength'] > 65]
        if len(strong_in_wealth) >= 2:
            yogas.append({
                "name": "Dhana Yoga",
                "description": "Multiple planets in wealth houses ensuring prosperity",
                "strength": "Strong",
                "effects": "Multiple income sources, wealth accumulation, financial security"
            })
        
        # === PANCHA MAHAPURUSHA YOGAS ===
        # Hamsa Yoga - Jupiter in Kendra in own/exalted sign
        if jup and jup['house'] in [1, 4, 7, 10]:
            if jup.get('exalted') or jup.get('own_sign'):
                yogas.append({
                    "name": "Hamsa Yoga (Mahapurusha)",
                    "description": "Jupiter in angular house in dignity - spiritual & wealthy life",
                    "strength": "Very Strong",
                    "effects": "Righteous nature, wealth, philosophical mind, respect & honor"
                })
        
        # Malavya Yoga - Venus in Kendra in own/exalted sign
        ven = planet_dict.get('Venus')
        if ven and ven['house'] in [1, 4, 7, 10]:
            if ven.get('exalted') or ven.get('own_sign'):
                yogas.append({
                    "name": "Malavya Yoga (Mahapurusha)",
                    "description": "Venus in angular house in dignity - luxury & beauty",
                    "strength": "Very Strong",
                    "effects": "Attractive personality, artistic talents, luxurious lifestyle, happy marriage"
                })
        
        # Ruchaka Yoga - Mars in Kendra in own/exalted sign
        mar = planet_dict.get('Mars')
        if mar and mar['house'] in [1, 4, 7, 10]:
            if mar.get('exalted') or mar.get('own_sign'):
                yogas.append({
                    "name": "Ruchaka Yoga (Mahapurusha)",
                    "description": "Mars in angular house in dignity - courage & victory",
                    "strength": "Very Strong",
                    "effects": "Brave, athletic, military success, leadership, property gains"
                })
        
        # Bhadra Yoga - Mercury in Kendra in own/exalted sign
        mer = planet_dict.get('Mercury')
        if mer and mer['house'] in [1, 4, 7, 10]:
            if mer.get('exalted') or mer.get('own_sign'):
                yogas.append({
                    "name": "Bhadra Yoga (Mahapurusha)",
                    "description": "Mercury in angular house in dignity - intellectual brilliance",
                    "strength": "Very Strong",
                    "effects": "Sharp intellect, business success, excellent communication, witty"
                })
        
        # Shasha Yoga - Saturn in Kendra in own/exalted sign
        sat = planet_dict.get('Saturn')
        if sat and sat['house'] in [1, 4, 7, 10]:
            if sat.get('exalted') or sat.get('own_sign'):
                yogas.append({
                    "name": "Shasha Yoga (Mahapurusha)",
                    "description": "Saturn in angular house in dignity - authority & longevity",
                    "strength": "Very Strong",
                    "effects": "Leadership in masses, political success, long life, disciplined"
                })
        
        # === RAJA YOGAS (Power & Authority) ===
        # Check for lords of Kendra and Trikona connection
        kendra_planets = [p for p in planets if p['house'] in [1, 4, 7, 10] and p['strength'] > 60]
        trikona_planets = [p for p in planets if p['house'] in [5, 9] and p['strength'] > 60]
        
        if kendra_planets and trikona_planets:
            yogas.append({
                "name": "Raja Yoga",
                "description": "Combination of angular & trinal house lords - power & success",
                "strength": "Strong",
                "effects": "High social status, authority, leadership roles, recognition"
            })
        
        # === BUDHA-ADITYA YOGA ===
        sun = planet_dict.get('Sun')
        if sun and mer:
            if sun['house'] == mer['house']:
                yogas.append({
                    "name": "Budha-Aditya Yoga",
                    "description": "Sun-Mercury conjunction bringing sharp intellect",
                    "strength": "Strong" if not mer.get('combust') else "Moderate",
                    "effects": "Excellent communication, writing skills, intelligent, quick learner"
                })
        
        # === CHANDRA-MANGAL YOGA ===
        if moon and mar:
            if moon['house'] == mar['house']:
                yogas.append({
                    "name": "Chandra-Mangal Yoga",
                    "description": "Moon-Mars conjunction for wealth through effort",
                    "strength": "Moderate",
                    "effects": "Wealth through hard work, property gains, materialistic success"
                })
        
        # === VIPAREETA RAJA YOGA ===
        dusthana_lords = [p for p in planets if p['house'] in [6, 8, 12]]
        if len(dusthana_lords) >= 2:
            yogas.append({
                "name": "Vipareeta Raja Yoga",
                "description": "Lords of difficult houses creating success through challenges",
                "strength": "Moderate",
                "effects": "Success after struggles, gains from enemies' failures, resilience"
            })
        
        # === NEECHA BHANGA RAJA YOGA ===
        for planet in planets:
            if planet.get('debilitated'):
                # Check if debilitation is cancelled
                dispositor_in_kendra = any(
                    p['house'] in [1, 4, 7, 10] and p['strength'] > 60 
                    for p in planets if p['name'] != planet['name']
                )
                if dispositor_in_kendra:
                    yogas.append({
                        "name": "Neecha Bhanga Raja Yoga",
                        "description": f"{planet['name']} debilitation cancelled - rise after fall",
                        "strength": "Moderate to Strong",
                        "effects": "Success despite initial setbacks, unconventional achievements"
                    })
        
        # === KEMADRUMA YOGA (Challenging) ===
        if moon:
            # Check if there are no planets in houses before and after Moon
            moon_house = moon['house']
            prev_house = (moon_house - 2) % 12 + 1
            next_house = moon_house % 12 + 1
            
            planets_around = [p for p in planets if p['house'] in [prev_house, next_house] and p['name'] != 'Moon']
            if not planets_around:
                yogas.append({
                    "name": "Kemadruma Yoga",
                    "description": "Moon isolated - potential for loneliness or hardships",
                    "strength": "Challenging",
                    "effects": "May face isolation, emotional challenges, need for spiritual development"
                })
        
        # === ANAPHA/SUNAPHA/DURUDHARA YOGAS ===
        if moon:
            prev_house = (moon['house'] - 2) % 12 + 1
            next_house = moon['house'] % 12 + 1
            
            planets_before = [p for p in planets if p['house'] == prev_house and p['name'] not in ['Moon', 'Sun']]
            planets_after = [p for p in planets if p['house'] == next_house and p['name'] not in ['Moon', 'Sun']]
            
            if planets_after and not planets_before:
                yogas.append({
                    "name": "Sunapha Yoga",
                    "description": "Planet after Moon - self-made success",
                    "strength": "Moderate",
                    "effects": "Wealth through own efforts, intelligent, respected"
                })
            elif planets_before and not planets_after:
                yogas.append({
                    "name": "Anapha Yoga",
                    "description": "Planet before Moon - prosperity & good health",
                    "strength": "Moderate",
                    "effects": "Good health, attractive, famous, charitable"
                })
            elif planets_before and planets_after:
                yogas.append({
                    "name": "Durudhara Yoga",
                    "description": "Planets on both sides of Moon - wealth & luxury",
                    "strength": "Strong",
                    "effects": "Wealthy, comfortable life, vehicles, servants, generous"
                })
        
        # === PARIVARTANA YOGA (Exchange) ===
        # Check for sign exchanges between planets
        for i, p1 in enumerate(planets):
            for p2 in planets[i+1:]:
                if p1['sign'] == p2['sign']:
                    continue
                # This is a simplified check - in full implementation would check sign lordship
                if p1['house'] == p2['house']:
                    yogas.append({
                        "name": "Parivartana Yoga",
                        "description": f"{p1['name']}-{p2['name']} exchange creating special results",
                        "strength": "Moderate to Strong",
                        "effects": "Mutual empowerment, unexpected gains, unique talents"
                    })
                    break
        
        # === KALA SARPA YOGA (Challenging) ===
        rahu = planet_dict.get('Rahu')
        ketu = planet_dict.get('Ketu')
        if rahu and ketu:
            # Check if all planets are between Rahu and Ketu axis
            rahu_house = rahu['house']
            ketu_house = ketu['house']
            
            all_between = True
            for planet in planets:
                if planet['name'] not in ['Rahu', 'Ketu']:
                    p_house = planet['house']
                    # Check if planet is in the hemisphere between Rahu and Ketu
                    if rahu_house < ketu_house:
                        if not (rahu_house < p_house < ketu_house):
                            all_between = False
                            break
                    else:
                        if not (p_house > rahu_house or p_house < ketu_house):
                            all_between = False
                            break
            
            if all_between:
                yogas.append({
                    "name": "Kala Sarpa Yoga",
                    "description": "All planets between Rahu-Ketu axis - karmic challenges",
                    "strength": "Challenging",
                    "effects": "Intense life experiences, spiritual growth through hardships, success after 36"
                })
        
    except Exception as e:
        logger.error(f"Error detecting yogas: {e}")
        logger.error(traceback.format_exc())
    
    return yogas

def calculate_navamsa(longitude):
    """Calculate Navamsa (D9) position"""
    try:
        sign_num = int(longitude // 30)
        degree_in_sign = longitude % 30
        navamsa_num = int(degree_in_sign // (30/9))
        
        # Calculate navamsa sign
        if sign_num % 2 == 0:  # Even sign (movable)
            navamsa_sign = (sign_num * 9 + navamsa_num) % 12
        else:  # Odd sign (fixed)
            navamsa_sign = (sign_num * 9 + navamsa_num) % 12
        
        return ZODIAC_SIGNS[navamsa_sign], navamsa_sign
    except Exception as e:
        logger.error(f"Error in calculate_navamsa: {e}")
        return "Aries", 0

def calculate_ashtakavarga(planets_data):
    """Calculate simplified Ashtakavarga scores"""
    try:
        scores = {}
        for planet in planets_data:
            if planet['name'] in ['Rahu', 'Ketu']:
                continue
            
            # Simplified scoring based on house position and strength
            base_score = planet['strength'] / 100 * 8
            
            # Bonuses
            if planet['house'] in [1, 4, 7, 10]:
                base_score += 2
            if planet.get('exalted'):
                base_score += 2
            if planet.get('own_sign'):
                base_score += 1
            
            scores[planet['name']] = min(8, max(0, round(base_score, 1)))
        
        return scores
    except Exception as e:
        logger.error(f"Error in calculate_ashtakavarga: {e}")
        return {}

def vimshottari_dasha(jd_ut, moon_nak_idx):
    """Calculate Vimshottari Dasha with Antardasha details"""
    try:
        birth_date = swe.revjul(jd_ut)
        birth_dt = datetime(birth_date[0], birth_date[1], birth_date[2])
        current_dt = datetime.now()
        years_elapsed = (current_dt - birth_dt).days / 365.25
        
        dasha_lord = DASHA_ORDER[moon_nak_idx % 9]
        total_elapsed = 0
        
        # Calculate current Mahadasha
        for i in range(9):
            planet = DASHA_ORDER[(moon_nak_idx + i) % 9]
            period = DASHA_PERIODS[planet]
            
            if total_elapsed + period > years_elapsed:
                years_in_dasha = years_elapsed - total_elapsed
                remaining = period - years_in_dasha
                
                # Calculate Antardasha
                antardasha_elapsed = 0
                current_antardasha = planet
                
                for j in range(9):
                    sub_planet = DASHA_ORDER[(moon_nak_idx + i + j) % 9]
                    sub_period = (DASHA_PERIODS[sub_planet] * period) / 120  # Proportional antardasha
                    
                    if antardasha_elapsed + sub_period > years_in_dasha:
                        current_antardasha = sub_planet
                        break
                    antardasha_elapsed += sub_period
                
                return planet, remaining, current_antardasha, antardasha_elapsed
            
            total_elapsed += period
        
        return dasha_lord, 0, dasha_lord, 0
    except Exception as e:
        logger.error(f"Error in vimshottari_dasha: {e}")
        return "Moon", 5, "Moon", 0

def generate_ai_insights(kundli_data, api_key):
    """Generate AI insights using DeepSeek with enhanced prompts"""
    try:
        # Prepare detailed context
        planets_summary = "\n".join([
            f"- {p['name']} in {p['sign']} (House {p['house']}), "
            f"Strength: {p['strength']}%, {p.get('functional_benefic_malefic', 'Neutral')}"
            for p in kundli_data['planets']
        ])
        
        yogas_summary = "\n".join([
            f"- {y.get('name', 'Unknown')}: {y.get('description', '')}"
            for y in kundli_data.get('yogas', [])
        ])
        
        # Enhanced AI prompt for detailed insights
        prompt = f"""You are an expert Vedic astrologer analyzing a birth chart. Provide detailed, personalized insights.

Birth Chart Summary:
Name: {kundli_data['name']}
Ascendant: {kundli_data['lagna']['sign']} (Nakshatra: {kundli_data['lagna']['nakshatra']})
Current Dasha: {kundli_data['dasha']['current_mahadasha']} Mahadasha, {kundli_data['dasha']['current_antardasha']} Antardasha

Planetary Positions:
{planets_summary}

Active Yogas:
{yogas_summary}

Provide comprehensive insights for these life areas:

1. OVERALL PERSONALITY & LIFE PATH (150-200 words):
   - Core personality traits from Lagna
   - Life purpose and soul mission
   - Major karmic lessons
   - Overall life trajectory

2. CAREER & PROFESSIONAL LIFE (150-200 words):
   - Best career fields (be specific with examples)
   - Timing of career peaks
   - Professional strengths and challenges
   - Business vs job suitability

3. WEALTH & FINANCIAL PROSPECTS (120-150 words):
   - Income potential and sources
   - Investment aptitude
   - Property/asset accumulation
   - Financial challenges to watch

4. LOVE, RELATIONSHIPS & MARRIAGE (150-200 words):
   - Relationship patterns
   - Marriage timing and partner traits
   - Compatibility factors
   - Romance vs arranged marriage indication

5. HEALTH & WELLNESS (120-150 words):
   - Body constitution
   - Vulnerable areas (specific organs/systems)
   - Preventive measures
   - Mental/emotional health

6. SPIRITUAL EVOLUTION (100-120 words):
   - Spiritual inclinations
   - Meditation/practice recommendations
   - Past life indications
   - Moksha potential

7. TIMING & CURRENT PERIOD (100-120 words):
   - What current Dasha brings
   - Next 2-3 years overview
   - Important upcoming transits

8. REMEDIES (be specific with 5-7 actionable items):
   - Specific mantras with count and timing
   - Gemstones with finger and day
   - Charity recommendations
   - Fasting days
   - Colors to wear
   - Deity worship

Format as JSON with keys: overview, career, wealth, love, health, spiritual, timing, remedies.
Each field should be detailed and personal, not generic.
"""

        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json"
        }
        
        payload = {
            "model": "deepseek-chat",
            "messages": [{"role": "user", "content": prompt}],
            "temperature": 0.7,
            "max_tokens": 3000
        }
        
        response = requests.post(
            "https://api.deepseek.com/v1/chat/completions",
            headers=headers,
            json=payload,
            timeout=30
        )
        
        if response.status_code == 200:
            result = response.json()
            content = result['choices'][0]['message']['content']
            
            # Try to parse as JSON
            try:
                insights = json.loads(content)
                return insights
            except:
                # If not JSON, return as text blocks
                return {
                    "overview": content[:500],
                    "career": "AI analysis in progress...",
                    "wealth": "AI analysis in progress...",
                    "love": "AI analysis in progress...",
                    "health": "AI analysis in progress...",
                    "spiritual": "AI analysis in progress...",
                    "timing": "AI analysis in progress...",
                    "remedies": "AI analysis in progress..."
                }
        else:
            logger.warning(f"DeepSeek API failed: {response.status_code}")
            return None
            
    except Exception as e:
        logger.error(f"AI insights error: {e}")
        return None

def fallback_insights(kundli_data):
    """Enhanced fallback insights when AI is not available"""
    try:
        planets = {p['name']: p for p in kundli_data['planets']}
        lagna_sign = kundli_data['lagna']['sign']
        
        # Determine dominant planet
        strongest_planet = max(kundli_data['planets'], key=lambda x: x['strength'])
        
        # Career analysis
        career_house_planets = [p for p in kundli_data['planets'] if p['house'] == 10]
        career_text = f"""**Your Professional Destiny:**

With {lagna_sign} Ascendant, your career path is influenced by {strongest_planet['name']} which is your strongest planet at {strongest_planet['strength']}% strength. """
        
        if career_house_planets:
            career_text += f"\n\n**10th House Analysis:** {', '.join([p['name'] for p in career_house_planets])} in your career house indicates "
            if 'Saturn' in [p['name'] for p in career_house_planets]:
                career_text += "success in structured fields like engineering, government, administration, or construction. Patience and persistence are your keys."
            elif 'Jupiter' in [p['name'] for p in career_house_planets]:
                career_text += "excellence in teaching, advisory roles, finance, law, or spiritual leadership. Your wisdom will be recognized."
            elif 'Mars' in [p['name'] for p in career_house_planets]:
                career_text += "success in technical fields, military, sports, surgery, or real estate. Your courage sets you apart."
            elif 'Mercury' in [p['name'] for p in career_house_planets]:
                career_text += "brilliance in communication, writing, business, accounting, or technology. Your analytical mind is your asset."
            else:
                career_text += "unique career combinations. Multiple income sources likely."
        
        career_text += f"\n\n**Current Period:** You are in {kundli_data['dasha']['current_mahadasha']} Mahadasha with {kundli_data['dasha']['remaining_years']:.1f} years remaining. "
        
        # Wealth analysis
        wealth_planets = [p for p in kundli_data['planets'] if p['house'] in [2, 11]]
        wealth_text = f"""**Financial Prospects:**

Your 2nd house (wealth) and 11th house (gains) contain: {', '.join([p['name'] for p in wealth_planets]) if wealth_planets else 'no planets (self-made wealth)'}. """
        
        if any(p['name'] in ['Jupiter', 'Venus'] for p in wealth_planets):
            wealth_text += "\n\nStrong wealth indicators present. Jupiter or Venus in wealth houses brings prosperity through multiple channels. Property investments favorable."
        
        if planets.get('Saturn', {}).get('house') in [2, 11]:
            wealth_text += "\n\nSaturn in wealth house: Slow but steady accumulation. Wealth increases significantly after age 35."
        
        # Love & Marriage
        seventh_house = [p for p in kundli_data['planets'] if p['house'] == 7]
        love_text = f"""**Love & Relationships:**

Your 7th house of marriage contains: {', '.join([p['name'] for p in seventh_house]) if seventh_house else 'no planets'}. """
        
        if planets.get('Venus', {}).get('strength', 0) > 70:
            love_text += "\n\nStrong Venus indicates romantic nature, happy marriage, and artistic inclinations. You value beauty and harmony in relationships."
        
        if 'Saturn' in [p['name'] for p in seventh_house]:
            love_text += "\n\nSaturn in 7th house: Marriage may be delayed but will be stable and long-lasting. Partner may be mature, serious, or older."
        elif 'Mars' in [p['name'] for p in seventh_house]:
            love_text += "\n\nMars in 7th house: Passionate relationships. Check for Mangal Dosha. Partner may be energetic, athletic, or assertive."
        elif 'Jupiter' in [p['name'] for p in seventh_house]:
            love_text += "\n\nJupiter in 7th house: Blessed with wise, educated partner. Happy marriage bringing growth and prosperity."
        
        # Health
        sixth_house = [p for p in kundli_data['planets'] if p['house'] == 6]
        health_text = f"""**Health & Wellness:**

6th house (health) analysis: {', '.join([p['name'] for p in sixth_house]) if sixth_house else 'generally good vitality'}. """
        
        if planets.get('Mars', {}).get('strength', 0) > 70:
            health_text += "\n\nStrong Mars gives good immunity and physical strength. Suitable for sports and physical activities."
        
        if planets.get('Saturn', {}).get('strength', 0) < 40:
            health_text += "\n\nWeak Saturn may cause issues with bones, joints, or chronic conditions. Regular exercise and calcium intake important."
        
        # Spiritual
        ninth_house = [p for p in kundli_data['planets'] if p['house'] == 9]
        spiritual_text = f"""**Spiritual Path:**

Your 9th house (dharma & spirituality) has: {', '.join([p['name'] for p in ninth_house]) if ninth_house else 'natural spiritual inclination'}. """
        
        if planets.get('Jupiter', {}).get('house') in [1, 9, 12]:
            spiritual_text += "\n\nJupiter's placement indicates strong spiritual inclinations. Philosophy, meditation, and higher wisdom attract you naturally."
        
        if planets.get('Ketu', {}).get('house') in [9, 12]:
            spiritual_text += "\n\nKetu in spiritual houses shows past-life spiritual practices. Natural inclination toward moksha. Mystical experiences possible."
        
        # Remedies based on weak planets
        weak_planets = [p for p in kundli_data['planets'] if p['strength'] < 40 and p['name'] not in ['Rahu', 'Ketu']]
        remedies_text = "**Personalized Remedies:**\n\n"
        
        for planet in weak_planets[:3]:  # Top 3 weak planets
            if planet['name'] == 'Sun':
                remedies_text += "🌞 **For Sun:** Chant 'Om Suryaya Namaha' 108 times at sunrise. Wear ruby on ring finger (Sunday). Donate wheat on Sundays.\n\n"
            elif planet['name'] == 'Moon':
                remedies_text += "🌙 **For Moon:** Chant 'Om Chandraya Namaha' 108 times. Wear pearl on little finger (Monday). Donate white rice.\n\n"
            elif planet['name'] == 'Mars':
                remedies_text += "♂️ **For Mars:** Chant 'Om Angarakaya Namaha' 108 times. Wear red coral on ring finger (Tuesday). Donate jaggery.\n\n"
            elif planet['name'] == 'Mercury':
                remedies_text += "☿ **For Mercury:** Chant 'Om Budhaya Namaha' 108 times. Wear emerald on little finger (Wednesday). Feed green vegetables to cows.\n\n"
            elif planet['name'] == 'Jupiter':
                remedies_text += "♃ **For Jupiter:** Chant 'Om Gurave Namaha' 108 times. Wear yellow sapphire on index finger (Thursday). Donate yellow clothes.\n\n"
            elif planet['name'] == 'Venus':
                remedies_text += "♀ **For Venus:** Chant 'Om Shukraya Namaha' 108 times. Wear diamond on middle finger (Friday). Donate white sweets.\n\n"
            elif planet['name'] == 'Saturn':
                remedies_text += "♄ **For Saturn:** Chant 'Om Shanaischaraya Namaha' 108 times. Wear blue sapphire on middle finger (Saturday). Serve elderly people.\n\n"
        
        remedies_text += "\n**General Practices:**\n"
        remedies_text += "- Meditate daily during sunrise\n"
        remedies_text += "- Perform charity on your birth Nakshatra days\n"
        remedies_text += f"- Fast on {kundli_data.get('lucky', {}).get('fasting_day', 'Thursday')}\n"
        remedies_text += "- Visit temples regularly, especially during Dasha transitions"
        
        return {
            "overview": f"**Your Cosmic Blueprint:**\n\nBorn with {lagna_sign} Ascendant under {kundli_data['lagna']['nakshatra']} Nakshatra, your soul chose this incarnation for specific karmic purposes. {strongest_planet['name']} is your guiding force with {strongest_planet['strength']}% strength. Currently in {kundli_data['dasha']['current_mahadasha']} Mahadasha, you are experiencing the themes of {kundli_data['dasha']['current_mahadasha'].lower()} energy in full force.",
            "career": career_text,
            "wealth": wealth_text,
            "love": love_text,
            "health": health_text,
            "spiritual": spiritual_text,
            "timing": f"**Current Cosmic Weather:**\n\nYou are in {kundli_data['dasha']['current_mahadasha']} Mahadasha with {kundli_data['dasha']['remaining_years']:.1f} years remaining, currently passing through {kundli_data['dasha']['current_antardasha']} Antardasha. This combination determines your current life experiences and opportunities. The next major shift occurs when {kundli_data['dasha']['timeline'][1]['dasha'] if len(kundli_data['dasha']['timeline']) > 1 else 'next'} Mahadasha begins.",
            "remedies": remedies_text
        }
        
    except Exception as e:
        logger.error(f"Error in fallback insights: {e}")
        return {
            "overview": "Astrological analysis prepared based on Vedic calculations.",
            "career": "Career insights based on 10th house analysis.",
            "wealth": "Wealth potential analysis based on 2nd and 11th houses.",
            "love": "Relationship insights based on 7th house.",
            "health": "Health analysis based on 6th house.",
            "spiritual": "Spiritual path indicated by 9th and 12th houses.",
            "timing": "Current Dasha period analysis.",
            "remedies": "Personalized remedies based on planetary positions."
        }

def compute_kundli(data):
    """Main function to compute complete Kundli with all enhancements"""
    try:
        if not ephemeris_ready:
            raise Exception("Ephemeris not initialized")
        
        # Extract input data
        name = data.get('name', 'Unknown')
        dob = data.get('date', '2000-01-01')
        tob = data.get('time', '12:00')
        timezone_str = data.get('timezone', 'Asia/Kolkata')
        latitude = float(data.get('latitude', 28.6139))
        longitude = float(data.get('longitude', 77.2090))
        
        logger.info(f"Computing Kundli for {name}")
        logger.info(f"DOB: {dob}, TOB: {tob}, TZ: {timezone_str}")
        logger.info(f"Location: {latitude:.4f}, {longitude:.4f}")
        
        # Parse datetime
        tz = pytz.timezone(timezone_str)
        dt_str = f"{dob} {tob}"
        local_dt = datetime.strptime(dt_str, "%Y-%m-%d %H:%M")
        local_dt = tz.localize(local_dt)
        utc_dt = local_dt.astimezone(pytz.UTC)
        
        # Calculate Julian Day
        jd_ut = swe.julday(
            utc_dt.year, utc_dt.month, utc_dt.day,
            utc_dt.hour + utc_dt.minute / 60.0 + utc_dt.second / 3600.0
        )
        
        # Set sidereal mode (Lahiri ayanamsa)
        swe.set_sid_mode(swe.SIDM_LAHIRI, 0, 0)
        
        # Calculate Ascendant
        houses_result = swe.houses_ex(jd_ut, latitude, longitude, b'P')
        ascendant = houses_result[1][0]
        houses = houses_result[0]
        
        lagna_sign, lagna_sign_idx = get_sign(ascendant)
        lagna_nakshatra, lagna_nak_pct, lagna_nak_lord, lagna_pada = get_nakshatra(ascendant)
        
        logger.info(f"Lagna: {lagna_sign} ({lagna_nakshatra})")
        
        # Calculate planets
        planets_data = []
        for i, p_name in enumerate(PLANETS):
            try:
                planet_id = PLANET_IDS[i]
                
                if p_name == "Ketu":
                    # Ketu is 180° opposite to Rahu
                    rahu_lon = next((p['longitude'] for p in planets_data if p['name'] == 'Rahu'), 0)
                    lon_deg = (rahu_lon + 180) % 360
                    retro = False
                else:
                    result = swe.calc_ut(jd_ut, planet_id, swe.FLG_SIDEREAL)
                    
                    if isinstance(result, tuple):
                        lon_deg = result[0]
                        speed = result[3]
                        retro = speed < 0 if len(result) > 3 else False
                    else:
                        lon_deg = result if isinstance(result, (int, float)) else 0
                        retro = False
                
                sign, sign_idx = get_sign(lon_deg)
                nakshatra, nak_pct, nak_lord, pada = get_nakshatra(lon_deg)
                
                # Calculate Navamsa
                navamsa_sign, navamsa_idx = calculate_navamsa(lon_deg)
                
                # Determine house
                house_num = 1
                for i_h in range(12):
                    h1 = houses[i_h]
                    h2 = houses[(i_h + 1) % 12]
                    if h1 < h2:
                        if h1 <= lon_deg < h2:
                            house_num = i_h + 1
                            break
                    else:
                        if lon_deg >= h1 or lon_deg < h2:
                            house_num = i_h + 1
                            break
                
                dignity = get_planet_dignity(p_name, sign_idx, lon_deg % 30)
                strength = compute_strength(p_name, sign_idx, house_num, retro, dignity)
                fun_ben_mal = functional_ben_mal(p_name, lagna_sign_idx)
                
                planets_data.append({
                    "name": p_name,
                    "sign": sign,
                    "house": house_num,
                    "nakshatra": nakshatra,
                    "nakshatra_lord": nak_lord,
                    "nakshatra_pada": pada,
                    "degree": round(lon_deg % 30, 2),
                    "longitude": lon_deg,
                    "retrograde": retro,
                    "exalted": dignity == "exalted",
                    "debilitated": dignity == "debilitated",
                    "moolatrikona": dignity == "moolatrikona",
                    "own_sign": dignity == "own_sign",
                    "functional_benefic_malefic": fun_ben_mal,
                    "strength": round(strength),
                    "navamsa_sign": navamsa_sign,
                    "symbol": PLANET_SYMBOLS.get(p_name, p_name[0])
                })
            except Exception as e:
                logger.warning(f"⚠ Error calculating {p_name}: {e}")
                planets_data.append({
                    "name": p_name,
                    "sign": "N/A",
                    "house": 1,
                    "nakshatra": "N/A",
                    "nakshatra_lord": "N/A",
                    "nakshatra_pada": 1,
                    "degree": 0,
                    "longitude": 0,
                    "retrograde": False,
                    "exalted": False,
                    "debilitated": False,
                    "moolatrikona": False,
                    "own_sign": False,
                    "functional_benefic_malefic": "Neutral",
                    "strength": 50,
                    "navamsa_sign": "N/A",
                    "symbol": p_name[0]
                })
        
        # Check for combustion
        check_combustion(planets_data)
        
        # Calculate aspects
        aspects = calculate_aspects(planets_data)
        
        # Houses analysis
        houses_data = []
        for i_h in range(12):
            h_sign = get_sign(houses[i_h])[0]
            planets_in = [p['name'] for p in planets_data if p['house'] == i_h + 1]
            houses_data.append({
                "house_number": i_h + 1,
                "sign": h_sign,
                "degree": round(houses[i_h] % 30, 2),
                "planets_in_house": planets_in,
                "meaning": HOUSE_MEANINGS.get(i_h + 1, "")
            })
        
        # Dasha calculation with Antardasha
        moon_nak_idx = NAKSHATRAS.index(
            next((p['nakshatra'] for p in planets_data if p['name'] == 'Moon'), 'Ashwini')
        )
        current_dasha, remaining_years, sub_dasha, antardasha_elapsed = vimshottari_dasha(jd_ut, moon_nak_idx)
        
        # Build detailed Dasha timeline
        dasha_timeline = []
        cumulative = 0
        for i in range(9):
            p = DASHA_ORDER[(moon_nak_idx + i) % 9]
            period = DASHA_PERIODS[p]
            
            # Calculate Antardasha for this Mahadasha
            antardashas = []
            for j in range(9):
                sub_p = DASHA_ORDER[(moon_nak_idx + i + j) % 9]
                sub_period = (DASHA_PERIODS[sub_p] * period) / 120
                antardashas.append({
                    "planet": sub_p,
                    "years": round(sub_period, 2)
                })
            
            dasha_timeline.append({
                "dasha": p,
                "years": period,
                "start_offset": round(cumulative),
                "antardashas": antardashas
            })
            cumulative += period
        
        # Yogas and other data
        moon_sign = next((p['sign'] for p in planets_data if p['name'] == 'Moon'), '')
        yogas_list = detect_yogas(planets_data, lagna_sign, moon_sign)
        
        # Strength radar
        strength_radar = {p['name']: p['strength'] for p in planets_data}
        
        # Ashtakavarga scores
        ashtakavarga_scores = calculate_ashtakavarga(planets_data)
        
        # Important years prediction
        important_years = []
        for i, entry in enumerate(dasha_timeline):
            if i > 0 and i < 7:
                event_desc = f"{entry['dasha']} Mahadasha begins"
                if entry['dasha'] in ['Jupiter', 'Venus']:
                    event_desc += " - Period of growth & prosperity"
                elif entry['dasha'] in ['Saturn', 'Rahu']:
                    event_desc += " - Transformative period, karmic lessons"
                elif entry['dasha'] in ['Sun', 'Mars']:
                    event_desc += " - Active, dynamic period"
                
                important_years.append({
                    "year_offset": entry['start_offset'],
                    "event": event_desc
                })
        
        # Enhanced lucky elements based on strong planets
        strongest = max(planets_data, key=lambda x: x['strength'])
        lucky_colors = ["Deep Blue", "Gold", "Purple"]
        lucky_numbers = [3, 7, 9]
        lucky_gems = ["Yellow Sapphire", "Pearl", "Ruby"]
        
        if strongest['name'] == 'Jupiter':
            lucky_colors = ["Yellow", "Gold", "Orange"]
            lucky_gems = ["Yellow Sapphire", "Topaz"]
        elif strongest['name'] == 'Venus':
            lucky_colors = ["White", "Pink", "Light Blue"]
            lucky_gems = ["Diamond", "White Sapphire"]
        elif strongest['name'] == 'Mars':
            lucky_colors = ["Red", "Scarlet", "Maroon"]
            lucky_gems = ["Red Coral", "Carnelian"]
        elif strongest['name'] == 'Saturn':
            lucky_colors = ["Blue", "Black", "Dark Grey"]
            lucky_gems = ["Blue Sapphire", "Amethyst"]
        
        lucky = {
            "colors": lucky_colors,
            "numbers": lucky_numbers,
            "gemstones": lucky_gems,
            "mantras": ["Om Namah Shivaya", f"Om {strongest['name']}aya Namaha"],
            "fasting_day": "Thursday" if strongest['name'] == 'Jupiter' else "Saturday"
        }
        
        logger.info("✓ Kundli calculation completed successfully")
        
        return {
            "name": name,
            "birth_details": {
                "date": dob,
                "time": tob,
                "timezone": timezone_str,
                "latitude": latitude,
                "longitude": longitude
            },
            "lagna": {
                "sign": lagna_sign,
                "nakshatra": lagna_nakshatra,
                "nakshatra_lord": lagna_nak_lord,
                "pada": lagna_pada,
                "degree": round(ascendant % 30, 2),
                "percentage": round(lagna_nak_pct, 2)
            },
            "planets": planets_data,
            "houses": houses_data,
            "aspects": aspects,
            "dasha": {
                "current_mahadasha": current_dasha,
                "current_antardasha": sub_dasha,
                "remaining_years": round(remaining_years, 2),
                "timeline": dasha_timeline
            },
            "yogas": yogas_list,
            "ashtakavarga": ashtakavarga_scores,
            "important_years": important_years,
            "strength_radar": strength_radar,
            "lucky": lucky,
            "nakshatra_details": {
                "moon_nakshatra": next((p['nakshatra'] for p in planets_data if p['name'] == 'Moon'), ''),
                "moon_nakshatra_lord": next((p['nakshatra_lord'] for p in planets_data if p['name'] == 'Moon'), ''),
                "lagna_nakshatra": lagna_nakshatra,
                "lagna_nakshatra_lord": lagna_nak_lord
            }
        }
    except Exception as e:
        logger.error(f"❌ Calculation error: {str(e)}")
        logger.error(traceback.format_exc())
        raise Exception(f"Calculation error: {str(e)}")

# =============== FLASK ROUTES ===============
@app.route('/')
def index():
    logger.info("📄 Serving index.html")
    return render_template('index.html')

@app.route('/health')
def health():
    """Health check endpoint"""
    return jsonify({
        "status": "healthy",
        "ephemeris_ready": ephemeris_ready
    })

@app.route('/api/kundli', methods=['POST'])
def kundli_api():
    """Main Kundli calculation API"""
    try:
        data = request.get_json()
        logger.info(f"\n{'='*70}")
        logger.info(f"📥 New Kundli request: {data.get('name', 'Unknown')}")

        # Validate required fields
        required_fields = ['name', 'date', 'time', 'latitude', 'longitude']
        missing_fields = [f for f in required_fields if f not in data]
        if missing_fields:
            return jsonify({"error": f"Missing fields: {', '.join(missing_fields)}"}), 400

        # Calculate Kundli
        result = compute_kundli(data)

        # Generate AI insights
        deepseek_key = data.get('deepseek_api_key', '').strip()
        if deepseek_key:
            ai_insights = generate_ai_insights(result, deepseek_key)
            if ai_insights:
                result['ai_insights'] = ai_insights
                logger.info("✓ AI insights added")
            else:
                logger.info("ℹ Using fallback insights (DeepSeek failed)")
                result['ai_insights'] = fallback_insights(result)
        else:
            logger.info("ℹ Using fallback insights (no API key provided)")
            result['ai_insights'] = fallback_insights(result)

        logger.info(f"✓ Response prepared")
        logger.info(f"{'='*70}\n")
        return jsonify(result)

    except Exception as e:
        logger.error(f"❌ API Error: {str(e)}")
        logger.error(traceback.format_exc())
        return jsonify({
            "error": str(e),
            "message": "Kundli calculation failed. Check logs for details."
        }), 400

@app.route('/api/test', methods=['GET'])
def test_api():
    """Test endpoint"""
    return jsonify({
        "status": "OK",
        "message": "Kundli API is running",
        "ephemeris_ready": ephemeris_ready
    })

@app.errorhandler(404)
def not_found(error):
    return jsonify({"error": "Not found"}), 404

@app.errorhandler(500)
def server_error(error):
    logger.error(f"Server error: {error}")
    return jsonify({"error": "Internal server error"}), 500

if __name__ == '__main__':
    port = int(os.environ.get('PORT', 7860))
    logger.info(f"\n{'='*70}")
    logger.info(f"🌙 COSMIC DESTINY - AI Vedic Kundli Calculator")
    logger.info(f"{'='*70}")
    logger.info(f"🚀 Starting Flask server on port {port}")
    logger.info(f"📊 Ephemeris ready: {ephemeris_ready}")
    logger.info(f"🌐 Open http://localhost:{port} in your browser")
    logger.info(f"{'='*70}\n")
    
    app.run(debug=False, host='0.0.0.0', port=port)
