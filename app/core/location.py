"""
India zone / district-HQ lookup.

Single source of truth: GEO[state][zone][city] = (lat, lng)

ZONE_MAPPING and CITY_COORDINATES are DERIVED from GEO, so names can never
drift apart. City keys are globally unique (duplicates are suffixed, e.g.
"Hamirpur (HP)" / "Hamirpur (UP)"). Coordinates are approximate district-HQ
centres (about +/-0.05 deg); verify against LGD before production use.

Sub-district units (mandal / taluk / tehsil / block) can be added at runtime
with load_subdistrict_units() from an official CSV (see bottom of file).
"""
import csv
from app.core.geo import calculate_distance

GEO = {
    "Andhra Pradesh": {
        "North Andhra": {
            "Srikakulam": (18.2949, 83.8938), "Vizianagaram": (18.1067, 83.4116),
            "Parvathipuram": (18.7833, 83.4250), "Paderu": (18.0833, 82.6667),
            "Visakhapatnam": (17.6868, 83.2185), "Anakapalli": (17.6910, 83.0037),
        },
        "Coastal Andhra": {
            "Kakinada": (16.9891, 82.2475), "Amalapuram": (16.5790, 82.0060),
            "Rajahmundry": (17.0005, 81.8040), "Bhimavaram": (16.5449, 81.5212),
            "Eluru": (16.7107, 81.0952), "Vijayawada": (16.5062, 80.6480),
            "Machilipatnam": (16.1875, 81.1389), "Guntur": (16.3067, 80.4365),
            "Tenali": (16.2375, 80.6475), "Narasaraopet": (16.2352, 80.0490),
            "Bapatla": (15.9044, 80.4670), "Ongole": (15.5057, 80.0499),
            "Nellore": (14.4426, 79.9865),
        },
        "Rayalaseema": {
            "Kurnool": (15.8281, 78.0373), "Nandyal": (15.4786, 78.4836),
            "Anantapur": (14.6819, 77.6006), "Puttaparthi": (14.1650, 77.8110),
            "Kadapa": (14.4673, 78.8242), "Rayachoti": (14.0570, 78.7500),
            "Chittoor": (13.2172, 79.1003), "Tirupati": (13.6288, 79.4192),
        },
    },
    "Arunachal Pradesh": {
        "West Arunachal": {
            "Tawang": (27.5859, 91.8594), "West Kameng": (27.2646, 92.4159),
            "East Kameng": (27.3167, 93.0500), "Itanagar": (27.0844, 93.6053),
            "Kra Daadi": (27.6500, 93.5500), "Kurung Kumey": (27.9333, 93.3333),
            "Lower Subansiri": (27.5486, 93.8300), "Upper Subansiri": (27.9833, 94.2167),
        },
        "Central Arunachal": {
            "West Siang": (28.1667, 94.8000), "Siang": (28.0833, 95.0833),
            "East Siang": (28.0667, 95.3333), "Upper Siang": (28.6500, 95.0500),
            "Lower Siang": (27.6500, 94.6833),
        },
        "East Arunachal": {
            "Lohit": (27.9167, 96.1667), "Namsai": (27.6667, 95.8667),
            "Anjaw": (28.0667, 96.8333), "Dibang Valley": (28.8000, 95.9000),
            "Lower Dibang Valley": (28.1500, 95.8333), "Tirap": (26.9961, 95.5619),
            "Changlang": (27.1300, 95.7167), "Longding": (26.8500, 95.3333),
        },
    },
    "Assam": {
        "Lower Assam": {
            "Guwahati": (26.1445, 91.7362), "Kamrup": (26.4500, 91.6000),
            "Barpeta": (26.3223, 91.0055), "Bajali": (26.5000, 91.1833),
            "Bongaigaon": (26.4769, 90.5583), "Dhubri": (26.0173, 89.9836),
            "South Salmara": (25.9500, 89.9500), "Goalpara": (26.1667, 90.6167),
            "Kokrajhar": (26.4000, 90.2700), "Chirang": (26.3600, 90.5800),
            "Baksa": (26.6500, 91.4167), "Nalbari": (26.4500, 91.4333),
        },
        "North Assam": {
            "Tezpur": (26.6528, 92.7926), "Darrang": (26.4333, 92.0333),
            "Udalguri": (26.7500, 92.1000), "Tamulpur": (26.6667, 91.5667),
            "Biswanath": (26.7333, 93.1500), "Lakhimpur": (27.2350, 94.1000),
            "Dhemaji": (27.4833, 94.5833),
        },
        "Central Assam": {
            "Nagaon": (26.3475, 92.6842), "Morigaon": (26.2500, 92.3333),
            "Hojai": (26.0000, 92.8500), "Karbi Anglong": (25.8444, 93.4311),
            "West Karbi Anglong": (25.8800, 92.9600), "Dima Hasao": (25.1667, 93.0167),
        },
        "Upper Assam": {
            "Jorhat": (26.7509, 94.2037), "Majuli": (26.9500, 94.1667),
            "Golaghat": (26.5167, 93.9667), "Sivasagar": (26.9850, 94.6367),
            "Charaideo": (26.9500, 95.0167), "Dibrugarh": (27.4728, 94.9120),
            "Tinsukia": (27.4922, 95.3550),
        },
        "Barak Valley": {
            "Silchar": (24.8333, 92.7789), "Sribhumi": (24.8697, 92.3576),
            "Hailakandi": (24.6833, 92.5667),
        },
    },
    "Bihar": {
        "Mithila": {
            "Darbhanga": (26.1542, 85.8918), "Madhubani": (26.3547, 86.0725),
            "Samastipur": (25.8624, 85.7794), "Begusarai": (25.4182, 86.1272),
        },
        "Tirhut": {
            "Muzaffarpur": (26.1225, 85.3906), "Sitamarhi": (26.5945, 85.4903),
            "Sheohar": (26.5167, 85.2983), "Motihari": (26.6487, 84.9168),
            "Bettiah": (26.8000, 84.5000), "Hajipur": (25.6867, 85.2090),
        },
        "Kosi": {
            "Saharsa": (25.8800, 86.5900), "Madhepura": (25.9200, 86.7900),
            "Supaul": (26.1200, 86.6000),
        },
        "Seemanchal": {
            "Purnia": (25.7771, 87.4753), "Kishanganj": (26.1042, 87.9430),
            "Katihar": (25.5394, 87.5800), "Araria": (26.1500, 87.5167),
        },
        "Anga": {
            "Munger": (25.3757, 86.4735), "Bhagalpur": (25.2445, 86.9718),
            "Banka": (24.8833, 86.9167), "Lakhisarai": (25.1739, 86.0917),
            "Jamui": (24.9264, 86.2236), "Khagaria": (25.5000, 86.4700),
            "Sheikhpura": (25.1400, 85.8500),
        },
        "Magadh": {
            "Patna": (25.5941, 85.1376), "Gaya": (24.7955, 84.9994),
            "Nalanda": (25.1961, 85.5236), "Nawada": (24.8858, 85.5386),
            "Jehanabad": (25.2131, 84.9866), "Arwal": (25.2500, 84.6800),
            "Aurangabad (BR)": (24.7500, 84.3700),
        },
        "Bhojpur": {
            "Ara": (25.5563, 84.6636), "Buxar": (25.5642, 83.9775),
            "Sasaram": (24.9500, 84.0167), "Kaimur": (25.0500, 83.6167),
            "Chapra": (25.7800, 84.7500), "Siwan": (26.2200, 84.3600),
            "Gopalganj": (26.4700, 84.4400),
        },
    },
    "Chhattisgarh": {
        "Raipur Plains": {
            "Raipur": (21.2514, 81.6296), "Durg": (21.1904, 81.2849),
            "Bhilai": (21.2093, 81.4285), "Rajnandgaon": (21.0974, 81.0389),
            "Bemetara": (21.7167, 81.5333), "Balod": (20.7333, 81.2000),
            "Dhamtari": (20.7071, 81.5497), "Mahasamund": (21.1100, 82.1000),
            "Gariaband": (20.6333, 82.0667), "Baloda Bazar": (21.6500, 82.1667),
            "Kawardha": (22.0167, 81.2500), "Khairagarh": (21.4167, 80.9833),
            "Mohla": (20.8000, 80.7500),
        },
        "Bilaspur Region": {
            "Bilaspur (CG)": (22.0797, 82.1409), "Korba": (22.3595, 82.7501),
            "Mungeli": (22.0667, 81.6833), "Janjgir": (22.0100, 82.5800),
            "Sakti": (22.0333, 82.9667), "Raigarh (CG)": (21.8974, 83.3950),
            "Sarangarh": (21.5833, 83.0833), "Gaurela": (22.7500, 81.9000),
        },
        "Bastar": {
            "Jagdalpur": (19.0748, 82.0286), "Bijapur (CG)": (18.8386, 80.8531),
            "Sukma": (18.3833, 81.6667), "Dantewada": (18.8958, 81.3517),
            "Narayanpur": (19.7167, 81.2667), "Kondagaon": (19.5833, 81.6667),
            "Kanker": (20.2700, 81.4900),
        },
        "Surguja": {
            "Ambikapur": (23.1200, 83.1950), "Koriya": (23.2500, 82.5667),
            "Jashpur": (22.8833, 84.1333), "Balrampur (CG)": (23.6167, 83.6167),
            "Surajpur": (23.2167, 82.8667), "Manendragarh": (23.2000, 82.2000),
        },
    },
    "Goa": {
        "North Goa": {
            "Panaji": (15.4909, 73.8278), "Mapusa": (15.5937, 73.8142),
            "Bicholim": (15.5967, 73.9483), "Pernem": (15.7167, 73.7967),
            "Ponda": (15.4027, 74.0078), "Valpoi": (15.5333, 74.1333),
        },
        "South Goa": {
            "Margao": (15.2832, 73.9862), "Vasco da Gama": (15.3982, 73.8113),
            "Quepem": (15.2167, 74.0833), "Canacona": (14.9967, 74.0500),
            "Sanguem": (15.2333, 74.1667),
        },
    },
    "Gujarat": {
        "North Gujarat": {
            "Mehsana": (23.5880, 72.3693), "Patan": (23.8493, 72.1266),
            "Banaskantha": (24.1722, 72.4383), "Sabarkantha": (23.5970, 72.9660),
            "Gandhinagar": (23.2156, 72.6369), "Aravalli": (23.4630, 73.2980),
        },
        "Central Gujarat": {
            "Ahmedabad": (23.0225, 72.5714), "Vadodara": (22.3072, 73.1812),
            "Anand": (22.5645, 72.9289), "Kheda": (22.6939, 72.8615),
            "Panchmahal": (22.7788, 73.6144), "Mahisagar": (23.1280, 73.6100),
            "Dahod": (22.8350, 74.2550), "Chhota Udaipur": (22.3050, 74.0140),
        },
        "South Gujarat": {
            "Surat": (21.1702, 72.8311), "Navsari": (20.9467, 72.9520),
            "Valsad": (20.5992, 72.9342), "Bharuch": (21.7051, 72.9959),
            "Tapi": (21.1100, 73.3900), "Dang": (20.7500, 73.6833),
            "Narmada": (21.8700, 73.5000),
        },
        "Saurashtra": {
            "Rajkot": (22.3039, 70.8022), "Jamnagar": (22.4707, 70.0577),
            "Junagadh": (21.5222, 70.4577), "Bhavnagar": (21.7645, 72.1519),
            "Porbandar": (21.6417, 69.6293), "Amreli": (21.6032, 71.2172),
            "Surendranagar": (22.7270, 71.6480), "Morbi": (22.8173, 70.8377),
            "Botad": (22.1690, 71.6670), "Veraval": (20.9070, 70.3670),
            "Khambhalia": (22.2050, 69.6560),
        },
        "Kutch": {
            "Bhuj": (23.2420, 69.6669), "Gandhidham": (23.0833, 70.1333),
            "Mandvi": (22.8333, 69.3500),
        },
    },
    "Haryana": {
        "South Haryana": {
            "Gurugram": (28.4595, 77.0266), "Faridabad": (28.4089, 77.3178),
            "Rewari": (28.1994, 76.6198), "Mahendragarh": (28.2833, 76.1500),
            "Palwal": (28.1433, 77.3260), "Nuh": (28.1050, 77.0010),
        },
        "Central Haryana": {
            "Rohtak": (28.8955, 76.6066), "Jhajjar": (28.6100, 76.6560),
            "Sonipat": (28.9931, 77.0151), "Panipat": (29.3909, 76.9635),
            "Jind": (29.3157, 76.3145), "Karnal": (29.6857, 76.9905),
        },
        "North Haryana": {
            "Ambala": (30.3752, 76.7821), "Kurukshetra": (29.9695, 76.8783),
            "Kaithal": (29.8025, 76.3986), "Panchkula": (30.6942, 76.8606),
            "Yamunanagar": (30.1290, 77.2674),
        },
        "West Haryana": {
            "Hisar": (29.1492, 75.7217), "Bhiwani": (28.7833, 76.1333),
            "Sirsa": (29.5321, 75.0280), "Fatehabad": (29.5150, 75.4520),
            "Charkhi Dadri": (28.5921, 76.2653),
        },
    },
    "Himachal Pradesh": {
        "Lower HP": {
            "Kangra": (32.1010, 76.2673), "Una": (31.4685, 76.2708),
            "Hamirpur (HP)": (31.6862, 76.5215), "Bilaspur (HP)": (31.3350, 76.7568),
            "Solan": (30.9045, 77.0967),
        },
        "Central HP": {
            "Shimla": (31.1048, 77.1734), "Mandi": (31.7079, 76.9317),
            "Sirmaur": (30.5590, 77.2960), "Chamba": (32.5560, 76.1260),
            "Kullu": (31.9576, 77.1095),
        },
        "Tribal Belt": {
            "Kinnaur": (31.5400, 78.2800), "Lahaul and Spiti": (32.5700, 77.0300),
        },
    },
    "Jharkhand": {
        "North Chotanagpur": {
            "Hazaribagh": (23.9925, 85.3637), "Ramgarh": (23.6300, 85.5100),
            "Bokaro": (23.6693, 86.1511), "Dhanbad": (23.7957, 86.4304),
            "Giridih": (24.1913, 86.3050), "Koderma": (24.4667, 85.6000),
            "Chatra": (24.2070, 84.8700),
        },
        "South Chotanagpur": {
            "Ranchi": (23.3441, 85.3096), "Khunti": (23.0714, 85.2778),
            "Gumla": (23.0500, 84.5333), "Simdega": (22.6167, 84.5167),
            "Lohardaga": (23.4333, 84.6833), "Latehar": (23.7440, 84.5000),
        },
        "Kolhan": {
            "Jamshedpur": (22.8046, 86.2029), "West Singhbhum": (22.5500, 85.8000),
            "Saraikela-Kharsawan": (22.7000, 85.9333),
        },
        "Santhal Pargana": {
            "Dumka": (24.2676, 87.2497), "Deoghar": (24.4823, 86.6942),
            "Godda": (24.8267, 87.2136), "Sahibganj": (25.2500, 87.6333),
            "Pakur": (24.6333, 87.8500), "Jamtara": (23.9667, 86.8000),
        },
        "Palamu": {
            "Palamu": (24.0300, 84.0700), "Garhwa": (24.1600, 83.8000),
        },
    },
    "Karnataka": {
        "Coastal Karnataka": {
            "Mangalore": (12.9141, 74.8560), "Udupi": (13.3409, 74.7421),
            "Uttara Kannada": (14.8137, 74.1290),
        },
        "Malnad": {
            "Shimoga": (13.9299, 75.5681), "Chikmagalur": (13.3161, 75.7720),
            "Kodagu": (12.4244, 75.7382), "Hassan": (13.0072, 76.1004),
        },
        "Old Mysore": {
            "Mysore": (12.2958, 76.6394), "Mandya": (12.5242, 76.8958),
            "Chamarajanagar": (11.9236, 76.9456),
        },
        "Bengaluru/Central": {
            "Bengaluru Urban": (12.9716, 77.5946), "Bengaluru Rural": (13.2957, 77.5377),
            "Ramanagara": (12.7217, 77.2812), "Tumkur": (13.3379, 77.1173),
            "Kolar": (13.1362, 78.1298), "Chikkaballapur": (13.4351, 77.7315),
            "Chitradurga": (14.2251, 76.3980), "Davangere": (14.4644, 75.9218),
        },
        "North Karnataka": {
            "Hubli-Dharwad": (15.3647, 75.1240), "Belgaum": (15.8497, 74.4977),
            "Bijapur (KA)": (16.8302, 75.7100), "Gulbarga": (17.3297, 76.8343),
            "Bellary": (15.1394, 76.9214), "Raichur": (16.2076, 77.3463),
            "Bagalkot": (16.1817, 75.6960), "Bidar": (17.9104, 77.5199),
            "Koppal": (15.3500, 76.1500), "Gadag": (15.4298, 75.6297),
            "Haveri": (14.7937, 75.3992), "Yadgir": (16.7700, 77.1400),
            "Hosapete": (15.2689, 76.3909),
        },
    },
    "Kerala": {
        "Malabar": {
            "Kasaragod": (12.4996, 74.9869), "Kannur": (11.8745, 75.3704),
            "Kozhikode": (11.2588, 75.7804), "Wayanad": (11.6854, 76.1320),
            "Malappuram": (11.0510, 76.0711),
        },
        "Central Kerala": {
            "Thrissur": (10.5276, 76.2144), "Palakkad": (10.7867, 76.6548),
            "Ernakulam": (9.9816, 76.2999), "Idukki": (9.8494, 76.9681),
        },
        "Travancore": {
            "Kottayam": (9.5916, 76.5222), "Alappuzha": (9.4981, 76.3388),
            "Pathanamthitta": (9.2648, 76.7870), "Kollam": (8.8932, 76.6141),
            "Thiruvananthapuram": (8.5241, 76.9366),
        },
    },
    "Madhya Pradesh": {
        "Malwa MP": {
            "Indore": (22.7196, 75.8577), "Ujjain": (23.1765, 75.7885),
            "Dewas": (22.9676, 76.0534), "Ratlam": (23.3315, 75.0367),
            "Mandsaur": (24.0760, 75.0690), "Neemuch": (24.4700, 74.8700),
            "Shajapur": (23.4260, 76.2740), "Agar Malwa": (23.7100, 76.0100),
            "Dhar": (22.6000, 75.3000), "Jhabua": (22.7670, 74.5900),
            "Alirajpur": (22.3050, 74.3600),
        },
        "Nimar": {
            "Khandwa": (21.8225, 76.3505), "Khargone": (21.8225, 75.6100),
            "Burhanpur": (21.3009, 76.2291), "Barwani": (22.0330, 74.9000),
        },
        "Central MP": {
            "Bhopal": (23.2599, 77.4126), "Sehore": (23.2000, 77.0830),
            "Raisen": (23.3300, 77.7900), "Vidisha": (23.5251, 77.8081),
            "Rajgarh": (24.0050, 76.7330), "Narmadapuram": (22.7550, 77.7240),
            "Harda": (22.3440, 77.0950), "Betul": (21.9050, 77.9000),
        },
        "Gwalior-Chambal": {
            "Gwalior": (26.2183, 78.1828), "Morena": (26.5000, 78.0000),
            "Bhind": (26.5600, 78.7800), "Datia": (25.6700, 78.4600),
            "Shivpuri": (25.4230, 77.6580), "Guna": (24.6470, 77.3110),
            "Ashoknagar": (24.5800, 77.7300), "Sheopur": (25.6700, 76.7000),
        },
        "Bundelkhand MP": {
            "Sagar": (23.8388, 78.7378), "Chhatarpur": (24.9180, 79.5941),
            "Tikamgarh": (24.7447, 78.8300), "Damoh": (23.8315, 79.4421),
            "Panna": (24.7175, 80.1815), "Niwari": (25.3700, 78.8200),
        },
        "Mahakoshal": {
            "Jabalpur": (23.1815, 79.9864), "Narsinghpur": (22.9469, 79.1948),
            "Seoni": (22.0864, 79.5449), "Mandla": (22.5978, 80.3711),
            "Balaghat": (21.8064, 80.1836), "Chhindwara": (22.0574, 78.9382),
            "Pandhurna": (21.6000, 78.5200), "Katni": (23.8300, 80.4000),
            "Dindori": (22.9420, 81.0800),
        },
        "Baghelkhand": {
            "Rewa": (24.5362, 81.3037), "Satna": (24.5734, 80.8322),
            "Sidhi": (24.4167, 81.8833), "Singrauli": (24.1994, 82.6753),
            "Shahdol": (23.2955, 81.3572), "Umaria": (23.5240, 80.8370),
            "Anuppur": (23.1000, 81.6900), "Maihar": (24.2650, 80.7650),
            "Mauganj": (24.6800, 81.8800),
        },
    },
    "Maharashtra": {
        "Vidarbha": {
            "Nagpur": (21.1458, 79.0882), "Amravati": (20.9374, 77.7796),
            "Akola": (20.7002, 77.0082), "Yavatmal": (20.3888, 78.1204),
            "Chandrapur": (19.9615, 79.2961), "Wardha": (20.7453, 78.6022),
            "Bhandara": (21.1667, 79.6500), "Gondia": (21.4600, 80.1900),
            "Gadchiroli": (20.1800, 80.0000), "Buldhana": (20.5300, 76.1800),
            "Washim": (20.1100, 77.1500),
        },
        "Marathwada": {
            "Chhatrapati Sambhajinagar": (19.8762, 75.3433), "Nanded": (19.1383, 77.3210),
            "Latur": (18.4088, 76.5604), "Beed": (18.9894, 75.7601),
            "Parbhani": (19.2608, 76.7749), "Jalna": (19.8410, 75.8864),
            "Hingoli": (19.7150, 77.1450), "Dharashiv": (18.1860, 76.0420),
        },
        "Khandesh": {
            "Jalgaon": (21.0077, 75.5626), "Dhule": (20.9042, 74.7749),
            "Nandurbar": (21.3667, 74.2400),
        },
        "Western Maharashtra": {
            "Pune": (18.5204, 73.8567), "Satara": (17.6805, 74.0183),
            "Sangli": (16.8524, 74.5815), "Kolhapur": (16.7050, 74.2433),
            "Solapur": (17.6599, 75.9064), "Nashik": (19.9975, 73.7898),
            "Ahmednagar": (19.0948, 74.7480),
        },
        "Konkan": {
            "Mumbai": (19.0760, 72.8777), "Mumbai Suburban": (19.0596, 72.8295),
            "Thane": (19.2183, 72.9781), "Palghar": (19.6970, 72.7650),
            "Raigad": (18.6414, 72.8722), "Ratnagiri": (16.9902, 73.3120),
            "Sindhudurg": (16.0667, 73.6833),
        },
    },
    "Manipur": {
        "Imphal Valley": {
            "Imphal East": (24.8170, 93.9368), "Imphal West": (24.8170, 93.9000),
            "Thoubal": (24.6333, 94.0167), "Bishnupur": (24.6300, 93.7600),
            "Kakching": (24.4964, 93.9836), "Jiribam": (24.8000, 93.1200),
        },
        "North Hills Manipur": {
            "Senapati": (25.2667, 94.0167), "Tamenglong": (24.9833, 93.5000),
            "Kangpokpi": (25.1975, 93.9800), "Ukhrul": (25.0500, 94.3667),
            "Noney": (24.8000, 93.5000), "Kamjong": (24.9800, 94.4000),
        },
        "South Hills Manipur": {
            "Churachandpur": (24.3333, 93.6833), "Chandel": (24.3300, 94.0200),
            "Pherzawl": (24.2500, 93.3667), "Tengnoupal": (24.3333, 94.2667),
        },
    },
    "Meghalaya": {
        "Khasi Hills": {
            "Shillong": (25.5788, 91.8933), "West Khasi Hills": (25.5167, 91.2667),
            "Ri-Bhoi": (25.9000, 91.8833), "South West Khasi Hills": (25.3000, 91.3667),
            "Eastern West Khasi Hills": (25.5667, 91.6333),
        },
        "Jaintia Hills": {
            "Jowai": (25.4500, 92.2000), "East Jaintia Hills": (25.3667, 92.3667),
        },
        "Garo Hills": {
            "Tura": (25.5138, 90.2029), "East Garo Hills": (25.4833, 90.6167),
            "South Garo Hills": (25.2000, 90.6333), "North Garo Hills": (25.7833, 90.5333),
            "South West Garo Hills": (25.1667, 90.1333),
        },
    },
    "Mizoram": {
        "North Mizoram": {
            "Aizawl": (23.7271, 92.7176), "Kolasib": (24.2245, 92.6785),
            "Mamit": (23.9300, 92.4900),
        },
        "Central Mizoram": {
            "Serchhip": (23.3000, 92.8500), "Champhai": (23.4667, 93.3333),
            "Khawzawl": (23.4333, 93.0500), "Saitual": (23.6600, 92.8300),
        },
        "South Mizoram": {
            "Lunglei": (22.8874, 92.7392), "Lawngtlai": (22.5333, 92.9000),
            "Saiha": (22.4833, 92.9667), "Hnahthial": (22.9500, 92.9333),
        },
    },
    "Nagaland": {
        "North Nagaland": {
            "Mokokchung": (26.3236, 94.5153), "Wokha": (26.1000, 94.2667),
            "Zunheboto": (26.0000, 94.5167), "Longleng": (26.5000, 94.8500),
        },
        "Central Nagaland": {
            "Kohima": (25.6751, 94.1086), "Dimapur": (25.9095, 93.7264),
            "Peren": (25.5167, 93.7333), "Chumoukedima": (25.7800, 93.7700),
            "Niuland": (25.7500, 93.9000), "Tseminyu": (25.8167, 94.0000),
            "Phek": (25.6667, 94.4667),
        },
        "East Nagaland": {
            "Tuensang": (26.2833, 94.8333), "Mon": (26.7500, 95.0500),
            "Kiphire": (25.7500, 94.7833), "Noklak": (26.1000, 94.9500),
            "Shamator": (26.0500, 94.7500),
        },
    },
    "Odisha": {
        "Coastal Odisha": {
            "Bhubaneswar": (20.2961, 85.8245), "Cuttack": (20.4625, 85.8830),
            "Puri": (19.8135, 85.8312), "Jagatsinghpur": (20.2667, 86.1667),
            "Kendrapara": (20.5000, 86.4167), "Jajpur": (20.8500, 86.3300),
        },
        "North Odisha": {
            "Balasore": (21.4942, 86.9317), "Bhadrak": (21.0543, 86.5153),
            "Mayurbhanj": (21.9333, 86.7167), "Keonjhar": (21.6297, 85.5817),
        },
        "Central Odisha": {
            "Dhenkanal": (20.6591, 85.5983), "Angul": (20.8397, 85.1017),
            "Nayagarh": (20.1289, 85.0983), "Boudh": (20.8300, 84.3300),
            "Kandhamal": (20.4667, 84.2333),
        },
        "Western Odisha": {
            "Sambalpur": (21.4669, 83.9756), "Bargarh": (21.3300, 83.6200),
            "Bolangir": (20.7100, 83.4900), "Sundargarh": (22.1167, 84.0333),
            "Jharsuguda": (21.8550, 84.0060), "Deogarh (OD)": (21.5300, 84.7300),
            "Subarnapur": (20.8400, 83.9100), "Nuapada": (20.8100, 82.5400),
        },
        "Southern Odisha": {
            "Koraput": (18.8111, 82.7108), "Malkangiri": (18.3500, 81.9000),
            "Nabarangpur": (19.2333, 82.5500), "Rayagada": (19.1667, 83.4167),
            "Kalahandi": (19.9067, 83.1667), "Berhampur": (19.3149, 84.7941),
            "Gajapati": (18.7800, 84.1000),
        },
    },
    "Punjab": {
        "Majha": {
            "Amritsar": (31.6340, 74.8723), "Gurdaspur": (32.0410, 75.4053),
            "Tarn Taran": (31.4500, 74.9167), "Pathankot": (32.2643, 75.6421),
        },
        "Malwa Punjab": {
            "Ludhiana": (30.9010, 75.8573), "Patiala": (30.3398, 76.3869),
            "Bathinda": (30.2110, 74.9455), "Ferozepur": (30.9331, 74.6225),
            "Sangrur": (30.2458, 75.8421), "Moga": (30.8158, 75.1712),
            "Mohali": (30.7046, 76.7179), "Rupnagar": (30.9660, 76.5330),
            "Fatehgarh Sahib": (30.6450, 76.3900), "Faridkot": (30.6700, 74.7500),
            "Muktsar": (30.4740, 74.5160), "Mansa": (29.9880, 75.4000),
            "Barnala": (30.3780, 75.5490), "Malerkotla": (30.5300, 75.8800),
            "Fazilka": (30.4020, 74.0280),
        },
        "Doaba": {
            "Jalandhar": (31.3260, 75.5762), "Hoshiarpur": (31.5322, 75.9114),
            "Kapurthala": (31.3800, 75.3808), "Nawanshahr": (31.1250, 76.1150),
        },
    },
    "Rajasthan": {
        "Marwar": {
            "Jodhpur": (26.2389, 73.0243), "Barmer": (25.7521, 71.3967),
            "Jaisalmer": (26.9157, 70.9083), "Pali": (25.7714, 73.3234),
            "Jalore": (25.3500, 72.6200), "Sirohi": (24.8860, 72.8590),
            "Nagaur": (27.2020, 73.7330),
        },
        "Mewar": {
            "Udaipur (RJ)": (24.5854, 73.7125), "Chittorgarh": (24.8887, 74.6269),
            "Rajsamand": (25.0667, 73.8833), "Bhilwara": (25.3407, 74.6313),
            "Pratapgarh (RJ)": (24.0300, 74.7800), "Banswara": (23.5460, 74.4420),
            "Dungarpur": (23.8430, 73.7140),
        },
        "Shekhawati": {
            "Sikar": (27.6094, 75.1399), "Jhunjhunu": (28.1289, 75.3996),
            "Churu": (28.2917, 74.9633),
        },
        "Dhundhar": {
            "Jaipur": (26.9124, 75.7873), "Ajmer": (26.4499, 74.6399),
            "Tonk": (26.1667, 75.7833), "Dausa": (26.8925, 76.3315),
            "Sawai Madhopur": (26.0170, 76.3500),
        },
        "Matsya": {
            "Alwar": (27.5530, 76.6346), "Bharatpur": (27.2152, 77.5030),
            "Dholpur": (26.7000, 77.8900), "Karauli": (26.4990, 77.0200),
        },
        "Hadoti": {
            "Kota": (25.2138, 75.8648), "Bundi": (25.4305, 75.6499),
            "Baran": (25.1000, 76.5167), "Jhalawar": (24.5980, 76.1630),
        },
        "Bikaner Division": {
            "Bikaner": (28.0229, 73.3119), "Sri Ganganagar": (29.9200, 73.8800),
            "Hanumangarh": (29.5800, 74.3200),
        },
    },
    "Sikkim": {
        "East Sikkim": {"Gangtok": (27.3389, 88.6065), "Pakyong": (27.2333, 88.5833)},
        "West Sikkim": {"Gyalshing": (27.2833, 88.2667), "Soreng": (27.1500, 88.2000)},
        "North Sikkim": {"Mangan": (27.5167, 88.5333)},
        "South Sikkim": {"Namchi": (27.1667, 88.3500)},
    },
    "Tamil Nadu": {
        "Chennai Metro": {
            "Chennai": (13.0827, 80.2707), "Tiruvallur": (13.1231, 79.9120),
            "Kanchipuram": (12.8342, 79.7036), "Chengalpattu": (12.6819, 79.9888),
        },
        "Northern TN": {
            "Vellore": (12.9165, 79.1325), "Ranipet": (12.9270, 79.3330),
            "Tirupathur": (12.4950, 78.5730), "Tiruvannamalai": (12.2253, 79.0747),
            "Villupuram": (11.9390, 79.4920), "Kallakurichi": (11.7380, 78.9590),
            "Cuddalore": (11.7480, 79.7714), "Krishnagiri": (12.5266, 78.2140),
            "Dharmapuri": (12.1210, 78.1582),
        },
        "Kongu Nadu": {
            "Coimbatore": (11.0168, 76.9558), "Erode": (11.3410, 77.7172),
            "Salem": (11.6643, 78.1460), "Tiruppur": (11.1085, 77.3411),
            "Namakkal": (11.2189, 78.1677), "Karur": (10.9601, 78.0766),
            "The Nilgiris": (11.4102, 76.6950),
        },
        "Cauvery Delta": {
            "Thanjavur": (10.7870, 79.1378), "Tiruchirappalli": (10.7905, 78.7047),
            "Nagapattinam": (10.7654, 79.8420), "Thiruvarur": (10.7661, 79.6345),
            "Mayiladuthurai": (11.1030, 79.6500), "Ariyalur": (11.1400, 79.0800),
            "Perambalur": (11.2330, 78.8800), "Pudukkottai": (10.3800, 78.8200),
        },
        "Southern TN": {
            "Madurai": (9.9252, 78.1198), "Tirunelveli": (8.7139, 77.7567),
            "Thoothukudi": (8.7642, 78.1348), "Virudhunagar": (9.5850, 77.9624),
            "Tenkasi": (8.9600, 77.3160), "Dindigul": (10.3624, 77.9695),
            "Theni": (10.0104, 77.4977), "Kanyakumari": (8.1833, 77.4119),
            "Sivaganga": (9.8470, 78.4800), "Ramanathapuram": (9.3639, 78.8395),
        },
    },
    "Telangana": {
        "Central Telangana": {
            "Hyderabad": (17.3850, 78.4867), "Medchal": (17.6294, 78.4808),
            "Rangareddy": (17.3833, 78.3833), "Medak": (18.0460, 78.2696),
            "Sangareddy": (17.6190, 78.0820), "Vikarabad": (17.3380, 77.9040),
            "Siddipet": (18.1018, 78.8520),
        },
        "North Telangana": {
            "Nizamabad": (18.6725, 78.0941), "Karimnagar": (18.4386, 79.1288),
            "Adilabad": (19.6667, 78.5333), "Kamareddy": (18.3200, 78.3400),
            "Jagtial": (18.7950, 78.9130), "Peddapalli": (18.6150, 79.3720),
            "Sircilla": (18.3860, 78.8120), "Nirmal": (19.0960, 78.3440),
            "Mancherial": (18.8710, 79.4590), "Asifabad": (19.3600, 79.2800),
        },
        "South Telangana": {
            "Mahabubnagar": (16.7488, 77.9855), "Nagarkurnool": (16.4833, 78.3167),
            "Wanaparthy": (16.3667, 78.0667), "Gadwal": (16.2300, 77.8000),
            "Narayanpet": (16.7450, 77.4980), "Nalgonda": (17.0575, 79.2690),
            "Suryapet": (17.1405, 79.6236), "Bhongir": (17.5128, 78.8886),
        },
        "East Telangana": {
            "Warangal": (17.9689, 79.5941), "Hanumakonda": (18.0000, 79.5800),
            "Khammam": (17.2473, 80.1514), "Bhadradri Kothagudem": (17.5500, 80.6167),
            "Mahabubabad": (17.6000, 80.0000), "Jangaon": (17.7260, 79.1520),
            "Bhupalpally": (18.4300, 79.8700), "Mulugu": (18.1900, 80.0000),
        },
    },
    "Tripura": {
        "West Tripura": {
            "Agartala": (23.8315, 91.2868), "Sepahijala": (23.6500, 91.3500),
            "Khowai": (24.0667, 91.6000),
        },
        "South Tripura": {
            "Udaipur (TR)": (23.5333, 91.4833), "Belonia": (23.2500, 91.4500),
        },
        "North Tripura": {
            "Dharmanagar": (24.3667, 92.1667), "Kailashahar": (24.3283, 92.0089),
            "Ambassa": (23.9300, 91.8500),
        },
    },
    "Uttar Pradesh": {
        "Western UP": {
            "Meerut": (28.9845, 77.7064), "Ghaziabad": (28.6692, 77.4538),
            "Noida": (28.5355, 77.3910), "Agra": (27.1767, 78.0081),
            "Aligarh": (27.8974, 78.0880), "Saharanpur": (29.9680, 77.5460),
            "Muzaffarnagar": (29.4727, 77.7085), "Shamli": (29.4500, 77.3160),
            "Baghpat": (28.9480, 77.2180), "Bulandshahr": (28.4070, 77.8500),
            "Hapur": (28.7306, 77.7759), "Mathura": (27.4924, 77.6737),
            "Hathras": (27.5970, 78.0530), "Firozabad": (27.1500, 78.3950),
            "Mainpuri": (27.2350, 79.0270), "Etah": (27.5600, 78.6600),
            "Kasganj": (27.8100, 78.6400),
        },
        "Rohilkhand": {
            "Bareilly": (28.3670, 79.4304), "Moradabad": (28.8386, 78.7733),
            "Rampur": (28.7983, 79.0250), "Pilibhit": (28.6314, 79.8050),
            "Shahjahanpur": (27.8814, 79.9080), "Bijnor": (29.3720, 78.1360),
            "Amroha": (28.9030, 78.4670), "Sambhal": (28.5904, 78.5718),
            "Badaun": (28.0300, 79.1200),
        },
        "Awadh": {
            "Lucknow": (26.8467, 80.9462), "Unnao": (26.5464, 80.4879),
            "Sitapur": (27.5666, 80.6820), "Barabanki": (26.9270, 81.1830),
            "Raebareli": (26.2300, 81.2330), "Hardoi": (27.3940, 80.1300),
            "Lakhimpur Kheri": (27.9470, 80.7790), "Ayodhya": (26.7922, 82.1998),
            "Ambedkar Nagar": (26.4330, 82.5400), "Sultanpur": (26.2648, 82.0727),
            "Amethi": (26.1500, 81.8000), "Bahraich": (27.5740, 81.5940),
            "Shravasti": (27.5000, 81.8500), "Balrampur (UP)": (27.4300, 82.1800),
            "Gonda": (27.1330, 81.9610), "Pratapgarh (UP)": (25.8970, 81.9450),
        },
        "Central UP": {
            "Kanpur": (26.4499, 80.3319), "Kanpur Dehat": (26.4300, 79.9900),
            "Farrukhabad": (27.3900, 79.5800), "Kannauj": (27.0530, 79.9190),
            "Auraiya": (26.4650, 79.5100), "Etawah": (26.7850, 79.0150),
            "Fatehpur": (25.9300, 80.8130),
        },
        "Purvanchal": {
            "Varanasi": (25.3176, 82.9739), "Gorakhpur": (26.7606, 83.3732),
            "Azamgarh": (26.0685, 83.1836), "Ballia": (25.7565, 84.1487),
            "Jaunpur": (25.7479, 82.6825), "Deoria": (26.5020, 83.7790),
            "Kushinagar": (26.7400, 83.8900), "Maharajganj": (27.1300, 83.5600),
            "Basti": (26.8000, 82.7400), "Sant Kabir Nagar": (26.7700, 83.0700),
            "Siddharthnagar": (27.2500, 83.0900), "Mau": (25.9417, 83.5611),
            "Ghazipur": (25.5800, 83.5700), "Chandauli": (25.2700, 83.2700),
            "Mirzapur": (25.1460, 82.5690), "Sonbhadra": (24.6900, 83.0700),
            "Bhadohi": (25.3950, 82.5700), "Prayagraj": (25.4358, 81.8463),
            "Kaushambi": (25.5300, 81.3800),
        },
        "Bundelkhand UP": {
            "Jhansi": (25.4484, 78.5685), "Lalitpur": (24.6879, 78.4111),
            "Chitrakoot": (25.2000, 80.8333), "Banda": (25.4762, 80.3357),
            "Hamirpur (UP)": (25.9550, 80.1500), "Jalaun": (25.9900, 79.4500),
            "Mahoba": (25.2900, 79.8700),
        },
    },
    "Uttarakhand": {
        "Garhwal": {
            "Chamoli": (30.4064, 79.3200), "Dehradun": (30.3165, 78.0322),
            "Haridwar": (29.9457, 78.1642), "Pauri": (30.1462, 78.7803),
            "Rudraprayag": (30.2846, 78.9822), "Tehri": (30.3820, 78.4805),
            "Uttarkashi": (30.7268, 78.4354),
        },
        "Kumaon": {
            "Nainital": (29.3919, 79.4542), "Haldwani": (29.2183, 79.5130),
            "Almora": (29.5892, 79.6467), "Udham Singh Nagar": (28.9750, 79.4000),
            "Pithoragarh": (29.5828, 80.2181), "Bageshwar": (29.8339, 79.7714),
            "Champawat": (29.3358, 80.0937),
        },
    },
    "West Bengal": {
        "North Bengal": {
            "Darjeeling": (27.0410, 88.2663), "Siliguri": (26.7271, 88.3953),
            "Jalpaiguri": (26.5432, 88.7286), "Cooch Behar": (26.3527, 89.4483),
            "Alipurduar": (26.4864, 89.5273), "Kalimpong": (27.0600, 88.4700),
        },
        "Malda-Murshidabad": {
            "Malda": (25.0079, 88.1417), "Murshidabad": (24.1050, 88.2510),
            "Uttar Dinajpur": (25.6167, 88.1167), "Dakshin Dinajpur": (25.2167, 88.7667),
        },
        "Kolkata Metro": {
            "Kolkata": (22.5726, 88.3639), "Howrah": (22.5958, 88.2636),
            "North 24 Parganas": (22.7167, 88.4833), "South 24 Parganas": (22.3600, 88.4300),
            "Hooghly": (22.9000, 88.4000), "Nadia": (23.4000, 88.5000),
        },
        "Rarh Region": {
            "Bankura": (23.2324, 87.0708), "Purulia": (23.3320, 86.3616),
            "Bardhaman": (23.2324, 87.8615), "Asansol": (23.6739, 86.9524),
            "Birbhum": (23.9100, 87.5300), "Medinipur": (22.4256, 87.3200),
            "Jhargram": (22.4500, 86.9833),
        },
        "Coastal South Bengal": {
            "Tamluk": (22.3000, 87.9200),
        },
    },
}

DEFAULT_CITY = "Tenali"
DEFAULT_ZONE = "Coastal Andhra"
DEFAULT_STATE = "Andhra Pradesh"


# ---------------------------------------------------------------------------
# Derived structures (backward compatible)
# ---------------------------------------------------------------------------
import logging
import re

_log = logging.getLogger(__name__)


def _build_index():
    index = []
    for state, zones in GEO.items():
        for zone, cities in zones.items():
            for city, (lat, lng) in cities.items():
                index.append((city, state, zone, lat, lng))
    return index


_CITY_INDEX = _build_index()          # district-level records only
_UNIT_INDEX = []                      # sub-district records (opt-in layer)
_CITY_STATE = {c: s for c, s, _, _, _ in _CITY_INDEX}
_CITY_ZONE = {c: z for c, _, z, _, _ in _CITY_INDEX}

ZONE_MAPPING = {
    zone: list(cities)
    for zones in GEO.values()
    for zone, cities in zones.items()
}

# ---------------------------------------------------------------------------
# Name normalisation: legacy / bare names -> current keys
# ---------------------------------------------------------------------------
# Old spellings that appeared in the previous ZONE_MAPPING / stored DB values.
LEGACY_ALIASES = {
    "Guwahati (Kamrup)": "Guwahati", "Papum Pare (Itanagar)": "Itanagar",
    "Tezpur (Sonitpur)": "Tezpur", "Silchar (Cachar)": "Silchar",
    "Karimganj": "Sribhumi", "Ara (Bhojpur)": "Ara",
    "Sasaram (Rohtas)": "Sasaram", "Mapusa (Bardez)": "Mapusa",
    "Margao (Salcete)": "Margao",
    "Mangalore (Dakshina Kannada)": "Mangalore",
    "Chhatrapati Sambhajinagar (Aurangabad)": "Chhatrapati Sambhajinagar",
    "Noida (Gautam Buddh Nagar)": "Noida",
    "Jamshedpur (East Singhbhum)": "Jamshedpur",
    "Shillong (East Khasi Hills)": "Shillong",
    "Jowai (West Jaintia Hills)": "Jowai",
    "Tura (West Garo Hills)": "Tura",
    "Bhubaneswar (Khordha)": "Bhubaneswar", "Khordha": "Bhubaneswar",
    "Nainital (Haldwani)": "Nainital",
    "Medinipur (Purba/Paschim)": "Medinipur",
    "Pauri Garhwal": "Pauri", "Tehri Garhwal": "Tehri",
    "Lahaul & Spiti": "Lahaul and Spiti",
    "Gomati": "Udaipur (TR)", "Unakoti": "Kailashahar",
    "Osmanabad": "Dharashiv", "Hoshangabad": "Narmadapuram",
    "Gurgaon": "Gurugram", "Mysuru": "Mysore", "Belagavi": "Belgaum",
    "Kalaburagi": "Gulbarga", "Ballari": "Bellary",
    "Shivamogga": "Shimoga", "Vijayapura": "Bijapur (KA)",
    "Medchal-Malkajgiri": "Medchal", "Rangareddy": "Rangareddy",
    "Yadadri Bhuvanagiri": "Bhongir", "Jayashankar Bhupalpally": "Bhupalpally",
    "Rajanna Sircilla": "Sircilla", "Jogulamba Gadwal": "Gadwal",
    "Komaram Bheem Asifabad": "Asifabad",
    "East Champaran": "Motihari", "West Champaran": "Bettiah",
    "Vaishali": "Hajipur", "Saran": "Chapra",
}

# Bare names that are ambiguous because several states share them.
_AMBIGUOUS = {}
for _key in _CITY_STATE:
    _m = re.match(r"^(.*?) \([A-Z]{2}\)$", _key)
    if _m:
        _AMBIGUOUS.setdefault(_m.group(1), []).append(_key)
_AMBIGUOUS.setdefault("Aurangabad", []).append("Chhatrapati Sambhajinagar")

_STATE_ABBR = {
    "ap": "Andhra Pradesh", "ar": "Arunachal Pradesh", "as": "Assam",
    "br": "Bihar", "cg": "Chhattisgarh", "ga": "Goa", "gj": "Gujarat",
    "hr": "Haryana", "hp": "Himachal Pradesh", "jh": "Jharkhand",
    "ka": "Karnataka", "kl": "Kerala", "mp": "Madhya Pradesh",
    "mh": "Maharashtra", "mn": "Manipur", "ml": "Meghalaya",
    "mz": "Mizoram", "nl": "Nagaland", "od": "Odisha", "or": "Odisha",
    "pb": "Punjab", "rj": "Rajasthan", "sk": "Sikkim", "tn": "Tamil Nadu",
    "ts": "Telangana", "tg": "Telangana", "tr": "Tripura",
    "up": "Uttar Pradesh", "uk": "Uttarakhand", "ut": "Uttarakhand",
    "wb": "West Bengal",
}
_STATE_LOWER = {s.lower(): s for s in GEO}


def _norm_state(state):
    if not state:
        return None
    k = state.strip().lower()
    return _STATE_LOWER.get(k) or _STATE_ABBR.get(k)


def resolve_city(name, state=None):
    """Map any stored / legacy / bare city name to its current key.
    Returns None if unknown or ambiguous (never silently guesses).
    Pass `state` (full name or abbreviation) to disambiguate names such as
    Hamirpur, Bilaspur, Bijapur, Udaipur, Balrampur, Pratapgarh, Aurangabad."""
    if not name:
        return None
    name = name.strip()
    if name in _CITY_STATE or name in _UNIT_NAMES:
        return name
    st = _norm_state(state)
    if name in LEGACY_ALIASES:
        name = LEGACY_ALIASES[name]
        if name in _CITY_STATE:
            return name
    cands = _AMBIGUOUS.get(name)
    if cands:
        if st:
            hit = [c for c in cands if _CITY_STATE.get(c) == st]
            if len(hit) == 1:
                return hit[0]
        _log.warning("Ambiguous city %r; pass state to disambiguate: %s",
                     name, cands)
        return None
    low = {c.lower(): c for c in _CITY_STATE}
    return low.get(name.lower())


class _CityCoords(dict):
    """dict that understands legacy/bare names in [] / get() / in."""

    def _r(self, key):
        return key if dict.__contains__(self, key) else (resolve_city(key) or key)

    def __getitem__(self, key):
        return dict.__getitem__(self, self._r(key))

    def get(self, key, default=None):
        return dict.get(self, self._r(key), default)

    def __contains__(self, key):
        return dict.__contains__(self, self._r(key))


CITY_COORDINATES = _CityCoords(
    {city: (lat, lng) for city, _, _, lat, lng in _CITY_INDEX})
CITY_COORDINATES["DEFAULT"] = CITY_COORDINATES[DEFAULT_CITY]

_UNIT_NAMES = set()


def get_zone_for_city(city, state=None):
    """Zone for any city name (legacy or current). None if unknown/ambiguous."""
    key = resolve_city(city, state)
    return _CITY_ZONE.get(key) if key else None


def get_state_for_city(city, state=None):
    key = resolve_city(city, state)
    return _CITY_STATE.get(key) if key else None


def get_coordinates(city, state=None, default=None):
    """Coordinates for a city, or `default` (None) -- no silent Tenali
    fallback unless you pass default=CITY_COORDINATES['DEFAULT']."""
    key = resolve_city(city, state)
    return dict.get(CITY_COORDINATES, key, default) if key else default


# ---------------------------------------------------------------------------
# Lookup
# ---------------------------------------------------------------------------
def get_nearest_location(lat: float, lng: float, level: str = "district") -> dict:
    """Nearest known centre to a GPS point.
    level="district" (default): district HQ records only -- results are NOT
    affected by load_subdistrict_units().
    level="unit": nearest sub-district unit, if any were loaded; the result
    also carries the parent district-level `city`."""
    pool = _UNIT_INDEX if (level == "unit" and _UNIT_INDEX) else _CITY_INDEX
    if not pool:
        return {"city": DEFAULT_CITY, "zone": DEFAULT_ZONE,
                "state": DEFAULT_STATE, "distance_km": None}
    city, state, zone, clat, clng = min(
        pool, key=lambda r: calculate_distance(lat, lng, r[3], r[4]))
    return {"city": city, "zone": zone, "state": state,
            "distance_km": calculate_distance(lat, lng, clat, clng)}


def get_nearest_city_and_zone(lat: float, lng: float):
    """Backward-compatible API: returns (city, zone), district level."""
    loc = get_nearest_location(lat, lng)
    return loc["city"], loc["zone"]


# ---------------------------------------------------------------------------
# Optional sub-district layer (mandal / taluk / tehsil / block)
# CSV columns: state,zone,unit,lat,lng
#   - zone must already exist under that state in GEO
#   - make `unit` unique, e.g. "Shamshabad (Rangareddy)"
# Idempotent: calling it repeatedly with the same file adds nothing twice.
# Units never change get_nearest_city_and_zone(); use level="unit" for them.
# Returns (added, skipped).
# ---------------------------------------------------------------------------
def load_subdistrict_units(csv_path: str):
    added = skipped = 0
    with open(csv_path, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            state, zone, unit = row["state"].strip(), row["zone"].strip(), row["unit"].strip()
            try:
                lat, lng = float(row["lat"]), float(row["lng"])
            except (TypeError, ValueError):
                skipped += 1
                continue
            if (zone not in GEO.get(state, {}) or unit in _CITY_STATE
                    or unit in _UNIT_NAMES or not (6.5 < lat < 37.5 and 68 < lng < 98)):
                skipped += 1
                continue
            _UNIT_NAMES.add(unit)
            _UNIT_INDEX.append((unit, state, zone, lat, lng))
            _CITY_STATE[unit] = state
            _CITY_ZONE[unit] = zone
            dict.__setitem__(CITY_COORDINATES, unit, (lat, lng))
            added += 1
    return added, skipped